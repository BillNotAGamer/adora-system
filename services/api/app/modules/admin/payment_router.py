"""Operations Studio access to authenticated incoming bank evidence."""

import asyncio
import hmac
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from app.core.config import get_settings
from app.domain.models import ServiceBankTransfer, ServiceOrder, ServiceOrderJourney
from app.modules.admin.dependencies import (
    AdminPrincipal,
    record_admin_audit,
    require_admin_permission,
)
from app.modules.demo_planning.journeys import Session
from app.modules.service_commerce.controlled_payment import lock_customer, settlement_blocker
from app.modules.service_commerce.order_state import (
    RESOLVED_ACTION,
    TRANSFER_ENTITY,
    TransferResolution,
    payment_state,
    transfer_resolutions,
    transfers_by_order,
)
from app.modules.service_commerce.paid_documents import archive_status
from app.modules.service_commerce.schemas import VietQR_MODES
from app.modules.service_commerce.sepay import Disposition, confirm, receiving_account_matches
from app.modules.service_commerce.sepay_history import HistoryUnavailable, incoming_history

router = APIRouter(prefix="/admin/payments", tags=["admin-operations"])
Reader = Annotated[AdminPrincipal, Depends(require_admin_permission("payments.read"))]
Reconciler = Annotated[
    AdminPrincipal, Depends(require_admin_permission("payments.read", "payments.reconcile"))
]


class BankTransferView(BaseModel):
    provider_id: str
    order_id: UUID | None
    amount_vnd: int
    bank_timestamp: datetime
    payment_reference: str | None
    disposition: str
    conflict_count: int
    bank_reference: str | None
    receipt_generated: bool
    resolution: Literal["refunded", "closed"] | None = None
    resolution_reference: str | None = None
    resolved_at: datetime | None = None


class ReconcileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    order_id: UUID
    bank_reference: str = Field(min_length=1, max_length=160)
    reason: str = Field(min_length=12, max_length=300)

    @field_validator("reason")
    @classmethod
    def valid_reason(cls, value: str) -> str:
        if not value.isprintable():
            raise ValueError("Reason must be printable")
        return value


class ResolveRequest(BaseModel):
    """Record what already happened at the bank. This never moves money."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    resolution: Literal["refunded", "closed"]
    evidence_reference: str = Field(min_length=4, max_length=160, pattern=r"^[ -~]+$")
    amount_vnd: int = Field(gt=0, le=10**12)
    reason: str = Field(min_length=12, max_length=300)

    @field_validator("reason")
    @classmethod
    def valid_reason(cls, value: str) -> str:
        if not value.isprintable():
            raise ValueError("Reason must be printable")
        return value


class WaitingOrder(BaseModel):
    """An unpaid order staff can look up by reference in the bank statement."""

    order_id: UUID
    payment_reference: str | None
    charge_amount: int | None
    created_at: datetime
    expires_at: datetime | None
    expired: bool


class PaymentSummary(BaseModel):
    commercial_orders: int
    paid_orders: int
    received_vnd: int
    refunded_vnd: int
    unresolved_transfers: int
    unresolved_vnd: int
    anomalies: list[str]
    last_transfer_at: datetime | None
    waiting_orders: list[WaitingOrder]
    history_configured: bool


class MissingTransfer(BaseModel):
    transaction_date: str
    amount_vnd: int
    bank_reference: str | None
    content: str
    webhook_delivered: bool


class HistoryCheck(BaseModel):
    status: Literal["checked", "not_configured", "unavailable"]
    from_time: datetime
    to_time: datetime
    checked: int = 0
    complete: bool = False
    missing: list[MissingTransfer] = []


def view(
    row: ServiceBankTransfer, resolution: TransferResolution | None = None
) -> BankTransferView:
    return BankTransferView(
        provider_id=str(row.provider_id),
        order_id=row.order_id,
        amount_vnd=row.amount_vnd,
        bank_timestamp=row.bank_timestamp,
        payment_reference=row.payment_reference,
        disposition=row.disposition,
        conflict_count=row.conflict_count,
        bank_reference=row.bank_reference,
        receipt_generated=row.receipt_sha256 is not None,
        resolution=resolution.resolution if resolution else None,
        resolution_reference=resolution.evidence_reference if resolution else None,
        resolved_at=resolution.recorded_at if resolution else None,
    )


@router.get("/sepay")
async def list_transfers(
    _admin: Reader,
    db: Session,
    disposition: Disposition | None = None,
    conflicts: bool = False,
    before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[BankTransferView]:
    query = select(ServiceBankTransfer)
    if disposition:
        query = query.where(ServiceBankTransfer.disposition == disposition)
    if conflicts:
        query = query.where(ServiceBankTransfer.conflict_count > 0)
    if before:
        if before.tzinfo is None:
            raise HTTPException(422, "Offset required for pagination timestamp")
        query = query.where(ServiceBankTransfer.bank_timestamp < before)
    rows = (
        await db.scalars(
            query.order_by(
                ServiceBankTransfer.bank_timestamp.desc(), ServiceBankTransfer.provider_id.desc()
            ).limit(limit)
        )
    ).all()
    resolutions = await transfer_resolutions(db, [row.provider_id for row in rows])
    return [view(row, resolutions.get(row.provider_id)) for row in rows]


@router.get("/sepay/summary")
async def summary(_admin: Reader, db: Session) -> PaymentSummary:
    """Real money only. Simulated orders are reported by the separate simulation ledger."""
    now = datetime.now(UTC)
    orders = (
        await db.scalars(
            select(ServiceOrder)
            .where(ServiceOrder.payment_mode.in_(VietQR_MODES))
            .order_by(ServiceOrder.created_at.desc())
        )
    ).all()
    evidence = await transfers_by_order(db, orders)
    transfers = (await db.scalars(select(ServiceBankTransfer))).all()
    resolutions = await transfer_resolutions(db, [row.provider_id for row in transfers])
    anomalies = []
    waiting = []
    for order in orders:
        linked = evidence[order.id]
        confirmed = [row for row in linked.transfers if row.disposition == "confirmed"]
        if order.status == "paid" and (
            len(confirmed) != 1 or confirmed[0].amount_vnd != order.received_amount
        ):
            anomalies.append(f"paid_without_matching_transfer:{order.id}")
        elif order.status != "paid" and confirmed:
            anomalies.append(f"confirmed_transfer_on_unpaid_order:{order.id}")
        state = payment_state(order, linked, now=now)
        if state in {"pending", "expired"}:
            waiting.append(
                WaitingOrder(
                    order_id=order.id,
                    payment_reference=order.payment_reference,
                    charge_amount=order.charge_amount,
                    created_at=order.created_at,
                    expires_at=order.payment_expires_at,
                    expired=state == "expired",
                )
            )
    open_transfers = [
        row
        for row in transfers
        if row.disposition != "confirmed" and row.provider_id not in resolutions
    ]
    paid = [order for order in orders if order.status == "paid"]
    return PaymentSummary(
        commercial_orders=sum(order.payment_mode == "sepay_commercial" for order in orders),
        paid_orders=len(paid),
        received_vnd=sum(order.received_amount or 0 for order in paid),
        refunded_vnd=sum(
            row.amount_vnd
            for row in transfers
            if (found := resolutions.get(row.provider_id)) and found.resolution == "refunded"
        ),
        unresolved_transfers=len(open_transfers),
        unresolved_vnd=sum(row.amount_vnd for row in open_transfers),
        anomalies=anomalies,
        last_transfer_at=max((row.bank_timestamp for row in transfers), default=None),
        waiting_orders=waiting[:50],
        history_configured=bool(get_settings().sepay_api_token.get_secret_value()),
    )


@router.post("/sepay/history-check")
async def history_check(
    admin: Reconciler, db: Session, hours: int = Query(default=72, ge=1, le=720)
) -> HistoryCheck:
    """Ask SePay for its own history and list incoming transfers our ledger never received."""
    end = datetime.now(UTC)
    result = HistoryCheck(status="checked", from_time=end - timedelta(hours=hours), to_time=end)
    settings = get_settings()
    if not settings.sepay_api_token.get_secret_value():
        return result.model_copy(update={"status": "not_configured"})
    await db.rollback()
    try:
        rows, complete = await incoming_history(settings, result.from_time, end)
    except HistoryUnavailable:
        return result.model_copy(update={"status": "unavailable"})
    async with db.begin():
        references = {row.reference_number for row in rows if row.reference_number}
        known = set(
            (
                await db.execute(
                    select(
                        ServiceBankTransfer.bank_reference, ServiceBankTransfer.amount_vnd
                    ).where(ServiceBankTransfer.bank_reference.in_(references))
                )
            )
            .tuples()
            .all()
        )
        missing = [
            MissingTransfer(
                transaction_date=row.transaction_date,
                amount_vnd=row.amount_in,
                bank_reference=row.reference_number,
                content=(row.transaction_content or "")[:200],
                webhook_delivered=row.webhook_success == 1,
            )
            for row in rows
            if (row.reference_number, row.amount_in) not in known
        ]
        record_admin_audit(
            db,
            admin,
            action="admin.payments.sepay.history_checked",
            entity_type=TRANSFER_ENTITY,
            extra={"hours": hours, "checked": len(rows), "missing": len(missing)},
        )
    return result.model_copy(
        update={"checked": len(rows), "complete": complete, "missing": missing}
    )


@router.get("/sepay/{provider_id}/documents")
async def documents(provider_id: int, _admin: Reader, db: Session) -> dict[str, str]:
    if not 0 < provider_id < 2**63:
        raise HTTPException(404, "SePay transaction unavailable")
    transfer = await db.get(ServiceBankTransfer, provider_id)
    if transfer is None or transfer.order_id is None or transfer.disposition != "confirmed":
        raise HTTPException(404, "Paid order unavailable")
    order_id, receipt_hash = transfer.order_id, transfer.receipt_sha256
    dossier_hash = await db.scalar(
        select(ServiceOrderJourney.pdf_sha256).where(ServiceOrderJourney.order_id == order_id)
    )
    await db.rollback()
    receipt, dossier = await asyncio.gather(
        archive_status(order_id, "vietqr-receipt", receipt_hash),
        archive_status(order_id, "travel-pack", dossier_hash),
    )
    return {"receipt": receipt, "dossier": dossier}


@router.post("/sepay/{provider_id}/reconcile")
async def reconcile(
    provider_id: int, body: ReconcileRequest, admin: Reconciler, db: Session
) -> BankTransferView:
    if not 0 < provider_id < 2**63:
        raise HTTPException(404, "SePay transaction unavailable")
    async with db.begin():
        transfer = await db.get(ServiceBankTransfer, provider_id, with_for_update=True)
        if transfer is None:
            raise HTTPException(404, "SePay transaction unavailable")
        customer = await db.scalar(
            select(ServiceOrder.user_id).where(ServiceOrder.id == body.order_id)
        )
        if customer is None:
            raise HTTPException(404, "VietQR order unavailable")
        await lock_customer(db, customer)
        order = await db.get(ServiceOrder, body.order_id, with_for_update=True)
        if order is None or order.payment_mode not in VietQR_MODES:
            raise HTTPException(404, "VietQR order unavailable")
        if not transfer.bank_reference or not hmac.compare_digest(
            transfer.bank_reference.encode(), body.bank_reference.encode()
        ):
            raise HTTPException(409, "Verified bank reference required")
        if transfer.disposition == "confirmed" and transfer.order_id == order.id:
            return view(transfer)
        if (
            transfer.disposition not in {"unmatched", "late", "review"}
            or transfer.conflict_count
            or (transfer.order_id is not None and transfer.order_id != order.id)
            or (
                transfer.payment_reference is not None
                and transfer.payment_reference != order.payment_reference
            )
            or order.status not in {"pending_payment", "manual_review"}
            or transfer.amount_vnd != order.charge_amount
            or transfer.bank_timestamp < order.created_at.replace(microsecond=0)
            or not receiving_account_matches(order, transfer)
        ):
            raise HTTPException(409, "Bank evidence is ineligible for manual confirmation")
        if await transfer_resolutions(db, [provider_id]):
            raise HTTPException(409, "Transfer already refunded or closed")
        settings = get_settings()
        if order.payment_mode == "sepay_commercial" and (
            settings.controlled_payment_customer_id is None
        ):
            raise HTTPException(409, "Controlled payment customer is not configured")
        blocker = await settlement_blocker(
            db, order, authorized_customer=settings.controlled_payment_customer_id
        )
        if blocker is not None:
            raise HTTPException(409, f"Controlled payment policy: {blocker}")
        before = {"disposition": transfer.disposition, "order_status": order.status}
        transfer.order_id = order.id
        await confirm(db, order, transfer, settings)
        record_admin_audit(
            db,
            admin,
            action="admin.payments.sepay.reconciled",
            entity_type="service_order",
            entity_id=order.id,
            reason=body.reason,
            before=before,
            after={"disposition": transfer.disposition, "order_status": order.status},
            extra={"provider_id": str(provider_id), "amount_vnd": transfer.amount_vnd},
        )
        return view(transfer)


@router.post("/sepay/{provider_id}/resolve")
async def resolve(
    provider_id: int, body: ResolveRequest, admin: Reconciler, db: Session
) -> BankTransferView:
    """Append the outcome of a refund or investigation, backed by a bank document reference."""
    if not 0 < provider_id < 2**63:
        raise HTTPException(404, "SePay transaction unavailable")
    async with db.begin():
        transfer = await db.get(ServiceBankTransfer, provider_id, with_for_update=True)
        if transfer is None:
            raise HTTPException(404, "SePay transaction unavailable")
        if body.amount_vnd != transfer.amount_vnd:
            raise HTTPException(409, "Amount must equal the transfer the bank reported")
        if body.resolution == "closed" and transfer.disposition == "confirmed":
            raise HTTPException(409, "A confirmed payment can only be refunded")
        if (
            body.resolution == "refunded"
            and transfer.bank_reference
            and hmac.compare_digest(
                transfer.bank_reference.encode(), body.evidence_reference.encode()
            )
        ):
            # The incoming transfer is not proof that money went back out.
            raise HTTPException(409, "Outgoing refund reference required")
        existing = (await transfer_resolutions(db, [provider_id])).get(provider_id)
        if existing is not None:
            if (existing.resolution, existing.evidence_reference) != (
                body.resolution,
                body.evidence_reference,
            ):
                raise HTTPException(409, "Transfer already has a recorded outcome")
            return view(transfer, existing)
        record_admin_audit(
            db,
            admin,
            action=RESOLVED_ACTION,
            entity_type=TRANSFER_ENTITY,
            entity_id=transfer.order_id,
            reason=body.reason,
            before={"disposition": transfer.disposition},
            after={"resolution": body.resolution},
            extra={
                "provider_id": str(provider_id),
                "resolution": body.resolution,
                "evidence_reference": body.evidence_reference,
                "amount_vnd": transfer.amount_vnd,
            },
        )
        await db.flush()
        recorded = (await transfer_resolutions(db, [provider_id]))[provider_id]
        return view(transfer, recorded)
