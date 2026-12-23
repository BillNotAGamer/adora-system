"""ADORA service orders and their agreed financial terms."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.models.base import Base


class ServiceOrder(Base):
    __tablename__ = "service_orders"
    __table_args__ = (
        ForeignKeyConstraint(
            ["journey_id", "user_id"],
            ["adora.atelier_sessions.id", "adora.atelier_sessions.user_id"],
            name="fk_service_order_journey_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("user_id", "idempotency_key", name="uq_service_order_idempotency"),
        UniqueConstraint("user_id", "quote_id", name="uq_service_order_quote"),
        CheckConstraint("amount_vnd BETWEEN 1 AND 1000000000000", name="ck_service_order_amount"),
        CheckConstraint("currency = 'VND'", name="ck_service_order_currency"),
        CheckConstraint(
            "status IN ('pending_payment','cancelled','paid_demo','paid','manual_review')",
            name="ck_service_order_status",
        ),
        CheckConstraint(
            "(payment_mode = 'simulated' AND grand_total IS NULL AND charge_amount IS NULL "
            "AND received_amount IS NULL AND payment_reference IS NULL AND payment_terms IS NULL "
            "AND payment_expires_at IS NULL AND pricing_snapshot IS NULL "
            "AND status IN ('pending_payment','cancelled','paid_demo')) OR "
            "(payment_mode IN ('sepay_demo', 'sepay_commercial') "
            "AND grand_total IS NOT NULL AND grand_total = amount_vnd "
            "AND charge_amount IS NOT NULL "
            "AND ((payment_mode = 'sepay_demo' AND charge_amount = 2000) "
            "OR (payment_mode = 'sepay_commercial' AND charge_amount = grand_total)) "
            "AND received_amount IS NOT NULL AND received_amount BETWEEN 0 AND charge_amount "
            "AND payment_reference IS NOT NULL AND payment_reference ~ '^ADORA[A-Z0-9]{16}$' "
            "AND payment_terms IS NOT NULL AND payment_expires_at IS NOT NULL "
            "AND pricing_snapshot IS NOT NULL AND status <> 'paid_demo' "
            "AND ((status = 'paid' AND received_amount = charge_amount) "
            "OR (status <> 'paid' AND received_amount = 0)))",
            name="ck_service_order_payment_terms",
        ),
        CheckConstraint("journey_revision > 0", name="ck_service_order_revision"),
        CheckConstraint(
            "jsonb_typeof(service_snapshot) = 'object'", name="ck_service_order_snapshot"
        ),
        Index("ix_service_order_owner_created", "user_id", "created_at"),
        Index(
            "uq_service_order_commercial_journey_revision",
            "user_id",
            "journey_id",
            "journey_revision",
            unique=True,
            postgresql_where=text("payment_mode = 'sepay_commercial'"),
        ),
        {"schema": "adora"},
    )
    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("adora.users.id", ondelete="RESTRICT"))
    journey_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True))
    journey_revision: Mapped[int] = mapped_column(Integer)
    service_sku: Mapped[str] = mapped_column(Text)
    service_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    amount_vnd: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(Text)
    price_version: Mapped[str] = mapped_column(Text)
    configuration_sha256: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=text("'pending_payment'"))
    quote_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True))
    idempotency_key: Mapped[str] = mapped_column(Text)
    request_hash: Mapped[str] = mapped_column(Text)
    payment_mode: Mapped[str] = mapped_column(Text, server_default=text("'simulated'"))
    grand_total: Mapped[int | None] = mapped_column(BigInteger)
    charge_amount: Mapped[int | None] = mapped_column(BigInteger)
    received_amount: Mapped[int | None] = mapped_column(BigInteger)
    payment_reference: Mapped[str | None] = mapped_column(Text, unique=True)
    payment_terms: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    payment_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pricing_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
