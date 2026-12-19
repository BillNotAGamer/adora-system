"""Operations Studio access to authenticated incoming bank evidence."""

import asyncio
import hmac
from datetime import datetime
from typing import Annotated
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
from app.modules.service_commerce.paid_documents import archive_status
from app.modules.service_commerce.schemas import VietQR_MODES
from app.modules.service_commerce.sepay import Disposition, confirm, receiving_account_matches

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


def view(row: ServiceBankTransfer) -> BankTransferView:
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
    rows = await db.scalars(
        query.order_by(
            ServiceBankTransfer.bank_timestamp.desc(), ServiceBankTransfer.provider_id.desc()
        ).limit(limit)
    )
    return [view(row) for row in rows]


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
        before = {"disposition": transfer.disposition, "order_status": order.status}
        transfer.order_id = order.id
        await confirm(db, order, transfer, get_settings())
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
