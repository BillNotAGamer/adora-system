"""Additive PE-01 provenance, pricing and conversation persistence mappings."""

from __future__ import annotations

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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.models.base import Base

TIERS = (
    "'verified_fact','source_backed_stale_risk','curated_editorial',"
    "'illustrative_estimate','simulated_operation','unverified_unknown'"
)


class Record:
    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class DataSource(Record, Base):
    __tablename__ = "data_sources"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('official','open_data','partner','editorial','test_only')",
            name="ck_data_sources_type",
        ),
        {"schema": "adora"},
    )
    source_type: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    base_url: Mapped[str | None] = mapped_column(Text)
    license_code: Mapped[str | None] = mapped_column(Text)
    attribution_text: Mapped[str | None] = mapped_column(Text)


class PlaceProvenance(Record, Base):
    __tablename__ = "place_provenance"
    __table_args__ = (
        UniqueConstraint(
            "place_id", "source_id", "source_external_id", name="uq_place_provenance_source"
        ),
        CheckConstraint(f"authenticity_tier IN ({TIERS})", name="ck_place_provenance_tier"),
        CheckConstraint("confidence_grade IN ('A','B','C')", name="ck_provenance_confidence"),
        CheckConstraint("refresh_after_days > 0", name="ck_provenance_refresh"),
        CheckConstraint(
            "commercial_status IN ('reference_only','editorial_estimate','live_partner_future')",
            name="ck_provenance_commercial",
        ),
        Index("ix_place_provenance_place", "place_id"),
        {"schema": "adora"},
    )
    place_id: Mapped[UUID] = mapped_column(ForeignKey("adora.places.id", ondelete="RESTRICT"))
    source_id: Mapped[UUID] = mapped_column(
        ForeignKey("adora.data_sources.id", ondelete="RESTRICT")
    )
    source_external_id: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    authenticity_tier: Mapped[str] = mapped_column(Text)
    confidence_grade: Mapped[str | None] = mapped_column(Text)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refresh_after_days: Mapped[int] = mapped_column(Integer)
    commercial_status: Mapped[str] = mapped_column(Text, server_default=text("'reference_only'"))
    source: Mapped[DataSource] = relationship()


class PricingProfile(Record, Base):
    __tablename__ = "pricing_profiles"
    __table_args__ = (
        UniqueConstraint("destination_id", "budget_tier", "version", name="uq_pricing_version"),
        CheckConstraint("budget_tier IN ('lean','balanced','curated')", name="ck_pricing_tier"),
        CheckConstraint("version > 0", name="ck_pricing_version"),
        CheckConstraint(
            "authenticity_tier IN ('illustrative_estimate','simulated_operation')",
            name="ck_pricing_authenticity",
        ),
        CheckConstraint("buffer_bps BETWEEN 0 AND 10000", name="ck_pricing_buffer"),
        CheckConstraint(
            "room_capacity BETWEEN 1 AND 12 AND vehicle_capacity BETWEEN 1 AND 12",
            name="ck_pricing_capacity",
        ),
        CheckConstraint(
            "nightly_room_vnd BETWEEN 0 AND 1000000000000000 AND "
            "daily_vehicle_vnd BETWEEN 0 AND 1000000000000000 AND "
            "daily_food_per_person_vnd BETWEEN 0 AND 1000000000000000 AND "
            "daily_activity_per_person_vnd BETWEEN 0 AND 1000000000000000",
            name="ck_pricing_money",
        ),
        Index("ix_pricing_destination", "destination_id", "effective_from"),
        {"schema": "adora"},
    )
    destination_id: Mapped[UUID] = mapped_column(
        ForeignKey("adora.destinations.id", ondelete="RESTRICT")
    )
    budget_tier: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer)
    nightly_room_vnd: Mapped[int | None] = mapped_column(BigInteger)
    daily_vehicle_vnd: Mapped[int | None] = mapped_column(BigInteger)
    daily_food_per_person_vnd: Mapped[int | None] = mapped_column(BigInteger)
    daily_activity_per_person_vnd: Mapped[int | None] = mapped_column(BigInteger)
    room_capacity: Mapped[int] = mapped_column(Integer, server_default=text("2"))
    vehicle_capacity: Mapped[int] = mapped_column(Integer, server_default=text("4"))
    buffer_bps: Mapped[int] = mapped_column(Integer, server_default=text("800"))
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    provenance: Mapped[str] = mapped_column(Text)
    authenticity_tier: Mapped[str] = mapped_column(
        Text, server_default=text("'illustrative_estimate'")
    )
    disclaimer_vi: Mapped[str] = mapped_column(Text)


class AtelierSession(Record, Base):
    __tablename__ = "atelier_sessions"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_atelier_session_owner"),
        ForeignKeyConstraint(
            ["active_itinerary_id", "user_id"],
            ["adora.itineraries.id", "adora.itineraries.user_id"],
            name="fk_atelier_active_owner",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(user_id IS NOT NULL AND guest_token_hash IS NULL) OR "
            "(user_id IS NULL AND guest_token_hash IS NOT NULL "
            "AND guest_token_hash ~ '^[a-f0-9]{64}$')",
            name="ck_atelier_owner",
        ),
        CheckConstraint(
            "active_itinerary_id IS NULL OR user_id IS NOT NULL",
            name="ck_atelier_active_authenticated",
        ),
        CheckConstraint(
            "phase IN ('invitation','discovery','interpretation','reveal','refinement')",
            name="ck_atelier_phase",
        ),
        CheckConstraint("jsonb_typeof(preferences) = 'object'", name="ck_atelier_preferences"),
        CheckConstraint("expires_at > created_at", name="ck_atelier_expiry"),
        Index("ix_atelier_owner_updated", "user_id", "updated_at"),
        {"schema": "adora"},
    )
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("adora.users.id", ondelete="RESTRICT"))
    guest_token_hash: Mapped[str | None] = mapped_column(Text, unique=True)
    destination_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("adora.destinations.id", ondelete="RESTRICT")
    )
    active_itinerary_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    phase: Mapped[str] = mapped_column(Text, server_default=text("'invitation'"))
    preferences: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    messages: Mapped[list[AtelierMessage]] = relationship(back_populates="session")


class AtelierMessage(Record, Base):
    __tablename__ = "atelier_messages"
    __table_args__ = (
        UniqueConstraint("session_id", "seq_no", name="uq_atelier_message_seq"),
        UniqueConstraint("session_id", "request_key", name="uq_atelier_message_request"),
        CheckConstraint("seq_no >= 1", name="ck_atelier_seq"),
        CheckConstraint("role IN ('user','assistant','system')", name="ck_atelier_message_role"),
        CheckConstraint("length(content) BETWEEN 1 AND 10000", name="ck_atelier_message_length"),
        CheckConstraint(
            "provenance IN ('user_input','deterministic','model_suggestion','fallback')",
            name="ck_atelier_message_provenance",
        ),
        {"schema": "adora"},
    )
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("adora.atelier_sessions.id", ondelete="CASCADE")
    )
    seq_no: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    provenance: Mapped[str] = mapped_column(Text)
    request_key: Mapped[str | None] = mapped_column(Text)
    session: Mapped[AtelierSession] = relationship(back_populates="messages")


class ItineraryRevision(Record, Base):
    __tablename__ = "itinerary_revisions"
    __table_args__ = (
        UniqueConstraint("session_id", "revision_no", name="uq_atelier_revision"),
        ForeignKeyConstraint(
            ["session_id", "owner_user_id"],
            ["adora.atelier_sessions.id", "adora.atelier_sessions.user_id"],
            name="fk_revision_session_owner",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["itinerary_id", "owner_user_id"],
            ["adora.itineraries.id", "adora.itineraries.user_id"],
            name="fk_revision_itinerary_owner",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(itinerary_id IS NULL AND owner_user_id IS NULL) OR "
            "(itinerary_id IS NOT NULL AND owner_user_id IS NOT NULL)",
            name="ck_revision_binding",
        ),
        CheckConstraint("revision_no > 0", name="ck_revision_number"),
        CheckConstraint(
            "trigger_kind IN ('initial','refinement','reprice','manual')",
            name="ck_revision_trigger",
        ),
        CheckConstraint("jsonb_typeof(snapshot) = 'object'", name="ck_revision_snapshot"),
        Index("ix_revision_itinerary", "itinerary_id", "revision_no"),
        {"schema": "adora"},
    )
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("adora.atelier_sessions.id", ondelete="RESTRICT")
    )
    itinerary_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    owner_user_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    revision_no: Mapped[int] = mapped_column(Integer)
    trigger_kind: Mapped[str] = mapped_column(Text)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
