"""Truthful payment state of an order, derived from bank evidence and staff audit records.

`service_orders.received_amount` stays zero until a transfer matches exactly (a database rule), so
money that arrived but could not be matched is only visible through the transfer ledger. Staff
decisions on such transfers live in the append-only audit log; nothing here writes to an order.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import AuditLog, ServiceBankTransfer, ServiceOrder

RESOLVED_ACTION = "admin.payments.sepay.resolved"
TRANSFER_ENTITY = "service_bank_transfer"

PaymentState = Literal[
    "pending",
    "expired",
    "manual_review",
    "paid",
    "cancelled",
    "refunded",
    "closed",
    "simulated",
]
Resolution = Literal["refunded", "closed"]


@dataclass(frozen=True)
class TransferResolution:
    resolution: Resolution
    evidence_reference: str
    recorded_at: datetime


@dataclass
class OrderTransfers:
    """Every ledger row that names an order, with the staff decision on each if there is one."""

    transfers: list[ServiceBankTransfer] = field(default_factory=list)
    resolutions: dict[int, TransferResolution] = field(default_factory=dict)

    @property
    def transferred_vnd(self) -> int:
        """Money the bank reported. The same bank movement sent under two IDs counts once."""
        return sum(
            {
                row.bank_reference or row.provider_id: row.amount_vnd for row in self.transfers
            }.values()
        )

    @property
    def refunded_vnd(self) -> int:
        return sum(
            row.amount_vnd
            for row in self.transfers
            if (found := self.resolutions.get(row.provider_id)) and found.resolution == "refunded"
        )

    @property
    def unresolved(self) -> list[ServiceBankTransfer]:
        return [
            row
            for row in self.transfers
            if row.disposition != "confirmed" and row.provider_id not in self.resolutions
        ]

    @property
    def review_reason(self) -> str | None:
        return self.unresolved[0].disposition if self.unresolved else None


def payment_state(
    order: ServiceOrder, evidence: OrderTransfers, *, now: datetime | None = None
) -> PaymentState:
    if order.payment_mode == "simulated":
        return "simulated"
    if order.status == "cancelled":
        return "cancelled"
    if order.status == "paid":
        confirmed = [row for row in evidence.transfers if row.disposition == "confirmed"]
        refunded = [
            row
            for row in confirmed
            if (found := evidence.resolutions.get(row.provider_id))
            and found.resolution == "refunded"
        ]
        return "refunded" if refunded else "paid"
    if evidence.unresolved:
        return "manual_review"
    if evidence.transfers:
        return "refunded" if evidence.refunded_vnd else "closed"
    if order.status == "manual_review":
        return "manual_review"
    expires = order.payment_expires_at
    return "expired" if expires is None or expires <= (now or datetime.now(UTC)) else "pending"


async def transfer_resolutions(
    db: AsyncSession, provider_ids: Iterable[int]
) -> dict[int, TransferResolution]:
    wanted = {str(value) for value in provider_ids}
    if not wanted:
        return {}
    provider = AuditLog.event_metadata["details"]["provider_id"].astext
    rows = await db.scalars(
        select(AuditLog)
        .where(
            AuditLog.action == RESOLVED_ACTION,
            AuditLog.entity_type == TRANSFER_ENTITY,
            provider.in_(wanted),
        )
        .order_by(AuditLog.occurred_at)
    )
    found: dict[int, TransferResolution] = {}
    for row in rows:
        details = row.event_metadata["details"]
        found.setdefault(
            int(details["provider_id"]),
            TransferResolution(
                resolution=cast(Resolution, details["resolution"]),
                evidence_reference=str(details["evidence_reference"]),
                recorded_at=row.occurred_at,
            ),
        )
    return found


async def transfers_by_order(
    db: AsyncSession, orders: Sequence[ServiceOrder]
) -> dict[UUID, OrderTransfers]:
    """Transfers linked to each order, plus any unlinked one that carries its reference."""
    real = [order for order in orders if order.payment_mode != "simulated"]
    result = {order.id: OrderTransfers() for order in orders}
    if not real:
        return result
    references = {order.payment_reference: order.id for order in real if order.payment_reference}
    rows = (
        await db.scalars(
            select(ServiceBankTransfer)
            .where(
                or_(
                    ServiceBankTransfer.order_id.in_([order.id for order in real]),
                    ServiceBankTransfer.payment_reference.in_(references),
                )
            )
            .order_by(
                ServiceBankTransfer.bank_timestamp.desc(), ServiceBankTransfer.provider_id.desc()
            )
        )
    ).all()
    resolutions = await transfer_resolutions(db, [row.provider_id for row in rows])
    for row in rows:
        owner = row.order_id or references.get(row.payment_reference or "")
        if owner not in result:
            continue
        evidence = result[owner]
        evidence.transfers.append(row)
        if row.provider_id in resolutions:
            evidence.resolutions[row.provider_id] = resolutions[row.provider_id]
    return result


async def order_transfers(db: AsyncSession, order: ServiceOrder) -> OrderTransfers:
    return (await transfers_by_order(db, [order]))[order.id]
