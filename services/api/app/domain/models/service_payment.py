"""Service-order synthetic payment evidence, separate from booking payments."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.models.base import Base


class ServicePaymentAttempt(Base):
    __tablename__ = "service_payment_attempts"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_service_payment_key"),
        CheckConstraint("mode='isolated-demo-payment-v1'", name="ck_service_sim_mode"),
        CheckConstraint("amount_vnd BETWEEN 1 AND 1000000000000", name="ck_service_sim_amount"),
        CheckConstraint("currency='VND'", name="ck_service_sim_currency"),
        CheckConstraint(
            "outcome IN ('success','declined','cancelled','timeout')", name="ck_service_sim_outcome"
        ),
        CheckConstraint(
            "status IN ('pending','succeeded_demo','declined','cancelled','timeout','expired')",
            name="ck_service_sim_status",
        ),
        Index(
            "uq_service_payment_pending",
            "order_id",
            unique=True,
            postgresql_where=text("status='pending'"),
        ),
        Index(
            "uq_service_payment_success",
            "order_id",
            unique=True,
            postgresql_where=text("status='succeeded_demo'"),
        ),
        {"schema": "adora"},
    )
    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("adora.service_orders.id", ondelete="RESTRICT")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("adora.users.id", ondelete="RESTRICT"))
    mode: Mapped[str] = mapped_column(Text)
    amount_vnd: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=text("'pending'"))
    idempotency_key: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ServicePaymentEvent(Base):
    __tablename__ = "service_payment_events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('succeeded_demo','declined','cancelled','timeout','expired')",
            name="ck_service_event_status",
        ),
        CheckConstraint("mode='isolated-demo-payment-v1'", name="ck_service_event_mode"),
        CheckConstraint("length(fingerprint)=64", name="ck_service_event_fingerprint"),
        CheckConstraint("jsonb_typeof(snapshot)='object'", name="ck_service_event_snapshot"),
        {"schema": "adora"},
    )
    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    attempt_id: Mapped[UUID] = mapped_column(
        ForeignKey("adora.service_payment_attempts.id", ondelete="RESTRICT"), unique=True
    )
    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("adora.service_orders.id", ondelete="RESTRICT")
    )
    status: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(Text, unique=True)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
