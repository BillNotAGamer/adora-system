"""SePay webhook validation, database reconciliation and fulfillment enqueue."""

import hashlib
import hmac
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Request
from pydantic import Field, ValidationError, field_validator
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.models import AuditLog, ServiceBankTransfer, ServiceOrder, ServiceOrderJourney, User
from app.modules.demo_planning.schemas import DemoDTO
from app.modules.email.outbox import enqueue_outbox_message
from app.modules.service_commerce.controlled_payment import lock_customer, settlement_blocker
from app.modules.service_commerce.sepay_config import (
    REFERENCE,
    SPACED_REFERENCE,
    ReceivingAccount,
    account_fingerprint,
    bank_identifier,
)

logger = logging.getLogger(__name__)
VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")
MAX_BODY = 16_384
Disposition = Literal[
    "unmatched",
    "ambiguous",
    "underpaid",
    "overpaid",
    "late",
    "early",
    "additional",
    "cancelled",
    "review",
    "confirmed",
]


class SepayTransfer(DemoDTO):
    id: int = Field(gt=0, le=2**63 - 1)
    gateway: str = Field(min_length=2, max_length=64)
    transactionDate: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}$")
    accountNumber: str = Field(pattern=r"^[A-Za-z0-9]{4,34}$")
    subAccount: str | None = Field(default=None, max_length=100)
    code: str | None = Field(default=None, max_length=100)
    content: str = Field(max_length=4096)
    transferType: Literal["in"]
    description: str = Field(max_length=4096)
    transferAmount: int = Field(gt=0, le=10**12)
    accumulated: int = Field(ge=-(2**63), le=2**63 - 1)
    referenceCode: str = Field(max_length=160)

    @field_validator("transactionDate")
    @classmethod
    def valid_date(cls, value: str) -> str:
        datetime.fromisoformat(value)
        return value

    @property
    def temporal_evidence(self) -> datetime:
        return datetime.fromisoformat(self.transactionDate).replace(tzinfo=VIETNAM).astimezone(UTC)

    def match(self) -> tuple[str | None, Disposition]:
        matches = {
            candidate.group().replace(" ", "").upper()
            for candidate in SPACED_REFERENCE.finditer(self.content)
        }
        if len(matches) > 1:
            return None, "ambiguous"
        candidate = next(iter(matches), None)
        if (
            self.code
            and candidate != self.code.upper()
            and (candidate is not None or REFERENCE.fullmatch(self.code))
        ):
            return None, "ambiguous"
        return candidate, "unmatched"

    def fingerprint(self) -> str:
        # Provider-derived code and balance can change on replay. Bank evidence is the identity.
        material = {
            "gateway": self.gateway.casefold(),
            "account": self.accountNumber,
            "sub_account": self.subAccount or "",
            "timestamp": self.transactionDate,
            "amount": self.transferAmount,
            "bank_reference": self.referenceCode,
            "content": self.content,
        }
        return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()


def _unique_json_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


async def read_transfer(
    request: Request, settings: Settings, expected: ReceivingAccount
) -> SepayTransfer:
    headers = request.headers.getlist("authorization")
    key = settings.sepay_webhook_api_key.get_secret_value()
    if len(headers) != 1 or not hmac.compare_digest(
        headers[0].encode("utf-8"), f"Apikey {key}".encode()
    ):
        raise HTTPException(401, "SePay authentication required")
    if (
        request.headers.get("content-type", "").partition(";")[0].strip().lower()
        != "application/json"
    ):
        raise HTTPException(415, "SePay webhook requires JSON")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_BODY:
            raise HTTPException(413, "SePay payload exceeds size limit")
        raw.extend(chunk)
    try:
        payload = SepayTransfer.model_validate(
            json.loads(raw, object_pairs_hook=_unique_json_fields)
        )
        if payload.temporal_evidence > datetime.now(UTC) + timedelta(minutes=5):
            raise ValueError("Future bank transaction")
    except ValidationError as exc:
        fields = [
            f"{'.'.join(str(p) for p in err['loc'])}:{err['type']}" for err in exc.errors()[:10]
        ]
        logger.warning("Invalid SePay payload rejected: %s", ", ".join(fields))
        raise HTTPException(422, "Invalid SePay transaction") from None
    except (ValueError, RecursionError) as exc:
        logger.warning("Invalid SePay transaction rejected: %s", type(exc).__name__)
        raise HTTPException(422, "Invalid SePay transaction") from None
    if (
        bank_identifier(payload.gateway) != bank_identifier(expected.gateway)
        or payload.accountNumber != expected.number
        or (payload.subAccount or "") != ""
    ):
        logger.warning(
            "SePay receiving account rejected (gateway_match=%s, account_match=%s, has_sub=%s)",
            bank_identifier(payload.gateway) == bank_identifier(expected.gateway),
            payload.accountNumber == expected.number,
            bool(payload.subAccount),
        )
        raise HTTPException(422, "Transfer receiving account rejected")
    return payload


async def lock_order(db: AsyncSession, *, reference: str) -> ServiceOrder | None:
    return (
        await db.scalars(
            select(ServiceOrder)
            .where(ServiceOrder.payment_reference == reference)
            .with_for_update()
        )
    ).one_or_none()


def receiving_account_matches(order: ServiceOrder, transfer: ServiceBankTransfer) -> bool:
    terms = order.payment_terms
    return bool(
        terms
        and account_fingerprint(terms["gateway"], terms["number"])
        == transfer.receiving_account_sha256
    )


def classify(order: ServiceOrder, transfer: ServiceBankTransfer) -> Disposition:
    if order.status == "paid":
        return "additional"
    if order.status == "cancelled":
        return "cancelled"
    if transfer.bank_timestamp < order.created_at.replace(microsecond=0):
        return "early"
    if order.payment_expires_at is None or transfer.bank_timestamp >= order.payment_expires_at:
        return "late"
    assert order.charge_amount is not None
    if transfer.amount_vnd < order.charge_amount:
        return "underpaid"
    if transfer.amount_vnd > order.charge_amount:
        return "overpaid"
    return "confirmed" if order.status == "pending_payment" else "review"


async def confirm(
    db: AsyncSession, order: ServiceOrder, transfer: ServiceBankTransfer, settings: Settings
) -> None:
    transfer.disposition = "confirmed"
    await db.flush([transfer])
    order.status = "paid"
    order.received_amount = transfer.amount_vnd
    order.updated_at = datetime.now(UTC)
    customer = await db.get(User, order.user_id)
    assert customer is not None
    has_dossier = await db.get(ServiceOrderJourney, order.id) is not None
    documents = [{"kind": "sepay_receipt"}]
    if has_dossier:
        documents.append({"kind": "travel_dossier"})
    await enqueue_outbox_message(
        db,
        settings,
        logical_key=f"commerce:fulfillment:{order.id}",
        category="payment_fulfillment",
        recipient_email=customer.email,
        recipient_name=customer.display_name,
        template_variables={
            "order_id": str(order.id),
            "transaction_id": str(transfer.provider_id),
            "service_name": order.service_snapshot["name"],
            "amount_vnd": transfer.amount_vnd,
            "payment_mode": order.payment_mode,
            "paid_at_display": transfer.bank_timestamp.astimezone(VIETNAM).strftime(
                "%d/%m/%Y %H:%M (UTC+7)"
            ),
        },
        attachment_refs=documents,
        user_id=order.user_id,
        order_id=order.id,
    )


async def persist_transfer(db: AsyncSession, payload: SepayTransfer, settings: Settings) -> None:
    reference, initial = payload.match()
    fingerprint = payload.fingerprint()
    receiving = account_fingerprint(payload.gateway, payload.accountNumber)
    async with db.begin():
        await db.execute(text("SET LOCAL lock_timeout = '4s'"))
        await db.execute(text("SET LOCAL statement_timeout = '8s'"))
        inserted = await db.scalar(
            insert(ServiceBankTransfer)
            .values(
                provider_id=payload.id,
                amount_vnd=payload.transferAmount,
                bank_timestamp=payload.temporal_evidence,
                bank_reference=payload.referenceCode,
                receiving_account_sha256=receiving,
                payment_reference=reference,
                fingerprint=fingerprint,
                disposition=initial,
            )
            .on_conflict_do_nothing(index_elements=[ServiceBankTransfer.provider_id])
            .returning(ServiceBankTransfer.provider_id)
        )
        transfer = await db.get(ServiceBankTransfer, payload.id, with_for_update=True)
        assert transfer is not None
        if inserted is None:
            if transfer.fingerprint != fingerprint and transfer.last_conflict_sha256 != fingerprint:
                transfer.conflict_count += 1
                transfer.last_conflict_sha256 = fingerprint
                transfer.last_conflict_at = datetime.now(UTC)
                db.add(
                    AuditLog(
                        actor_user_id=None,
                        action="commerce.sepay.conflicting_duplicate",
                        entity_type="service_bank_transfer",
                        entity_id=transfer.order_id,
                        event_metadata={"provider_id": str(payload.id), "fingerprint": fingerprint},
                    )
                )
                if transfer.order_id:
                    order = await db.get(ServiceOrder, transfer.order_id, with_for_update=True)
                    if order and order.status == "pending_payment":
                        order.status = "manual_review"
                        order.updated_at = datetime.now(UTC)
            return

        if transfer.bank_reference:
            # A second provider ID carrying the same bank movement needs investigation.
            key = hashlib.sha256(f"{receiving}:{transfer.bank_reference}".encode()).digest()
            await db.execute(
                text("SELECT pg_advisory_xact_lock(:key)"),
                {"key": int.from_bytes(key[:8], byteorder="big", signed=True)},
            )
            duplicate = await db.scalar(
                select(ServiceBankTransfer.provider_id)
                .where(
                    ServiceBankTransfer.receiving_account_sha256 == receiving,
                    ServiceBankTransfer.bank_reference == transfer.bank_reference,
                    ServiceBankTransfer.provider_id != transfer.provider_id,
                )
                .limit(1)
            )
            if duplicate is not None:
                transfer.disposition = "ambiguous"
                return
        if reference is None:
            return
        # Same customer -> order lock order as checkout: two settlements cannot pass each other.
        owner = await db.scalar(
            select(ServiceOrder.user_id).where(ServiceOrder.payment_reference == reference)
        )
        if owner is None:
            return
        await lock_customer(db, owner)
        order = await lock_order(db, reference=reference)
        if order is None or not receiving_account_matches(order, transfer):
            return
        transfer.order_id = order.id
        disposition = classify(order, transfer)
        # Decide before assigning: an autoflushed "confirmed" can never be taken back.
        if disposition == "confirmed" and settlement_blocker(order):
            disposition = "review"
        transfer.disposition = disposition
        if transfer.disposition == "confirmed":
            await confirm(db, order, transfer, settings)
        elif order.status == "pending_payment":
            order.status = "manual_review"
            order.updated_at = datetime.now(UTC)
