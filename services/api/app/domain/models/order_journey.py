"""Immutable selected reference plan, never a supplier reservation."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, LargeBinary, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.models.base import Base


class ServiceOrderJourney(Base):
    __tablename__ = "service_order_journeys"
    __table_args__ = (
        CheckConstraint("journey_revision>0", name="ck_order_journey_revision"),
        CheckConstraint("jsonb_typeof(snapshot)='object'", name="ck_order_journey_snapshot"),
        CheckConstraint("length(snapshot_sha256)=64", name="ck_order_journey_hash"),
        {"schema": "adora"},
    )
    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("adora.service_orders.id", ondelete="RESTRICT"), primary_key=True
    )
    journey_id: Mapped[UUID] = mapped_column(
        ForeignKey("adora.atelier_sessions.id", ondelete="RESTRICT")
    )
    journey_revision: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    snapshot_sha256: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    pdf_bytes: Mapped[bytes | None] = mapped_column(LargeBinary)
    pdf_sha256: Mapped[str | None] = mapped_column(Text)
    renderer_version: Mapped[str | None] = mapped_column(Text)
