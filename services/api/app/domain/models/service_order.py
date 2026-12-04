"""ADORA-owned demo service orders; not supplier bookings or payment evidence."""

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
            "status IN ('pending_payment','cancelled','paid_demo')", name="ck_service_order_status"
        ),
        CheckConstraint("journey_revision > 0", name="ck_service_order_revision"),
        CheckConstraint(
            "jsonb_typeof(service_snapshot) = 'object'", name="ck_service_order_snapshot"
        ),
        Index("ix_service_order_owner_created", "user_id", "created_at"),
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
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
