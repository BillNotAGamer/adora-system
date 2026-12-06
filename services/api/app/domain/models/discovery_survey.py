"""SQLAlchemy ORM mappings for ADORA V2.1-03 Discovery Surveys & Operational AI Usage."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.models.base import SCHEMA_NAME, Base


class DiscoverySurvey(Base):
    __tablename__ = "discovery_surveys"
    __table_args__ = (
        CheckConstraint(
            "(user_id IS NOT NULL AND guest_token_hash IS NULL) OR "
            "(user_id IS NULL AND guest_token_hash IS NOT NULL "
            "AND guest_token_hash ~ '^[a-f0-9]{64}$')",
            name="ck_discovery_survey_owner",
        ),
        CheckConstraint(
            "status IN ('in_progress', 'completed', 'destination_selected', "
            "'composed', 'archived')",
            name="ck_discovery_survey_status",
        ),
        CheckConstraint(
            "stage IN ('emotional', 'preferences', 'profile', "
            "'recommendations', 'activities', 'composed')",
            name="ck_discovery_survey_stage",
        ),
        CheckConstraint(
            "selected_destination_cluster IS NULL OR "
            "selected_destination_cluster IN ('hanoi', 'dalat', 'danang-hoian', 'discovery-only')",
            name="ck_discovery_survey_cluster",
        ),
        CheckConstraint(
            "jsonb_typeof(emotional_answers) = 'object' AND "
            "jsonb_typeof(destination_preferences) = 'object' AND "
            "jsonb_typeof(travel_profile) = 'object' AND "
            "jsonb_typeof(ai_interpreted_profile) = 'object' AND "
            "jsonb_typeof(recommendation_snapshot) = 'object' AND "
            "jsonb_typeof(commercial_selection) = 'object' AND "
            "jsonb_typeof(selected_activity_ids) = 'array'",
            name="ck_discovery_survey_jsonb_objects",
        ),
        CheckConstraint(
            "status <> 'composed' OR confirmed_selections_at IS NOT NULL",
            name="ck_discovery_survey_composed_confirmed",
        ),
        CheckConstraint("expires_at > created_at", name="ck_discovery_survey_expiry"),
        Index("ix_discovery_surveys_user_updated", "user_id", "updated_at"),
        Index("ix_discovery_surveys_status_updated", "status", "updated_at"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    guest_token_hash: Mapped[str | None] = mapped_column(Text, unique=True, nullable=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'in_progress'::text")
    )
    stage: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'emotional'::text")
    )
    emotional_answers: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    destination_preferences: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    travel_profile: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    ai_interpreted_profile: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    recommendation_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    selected_destination_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    selected_destination_cluster: Mapped[str | None] = mapped_column(Text, nullable=True)
    selected_activity_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    confirmed_selections_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    composed_conversation_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.atelier_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    saved_journey_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.itineraries.id", ondelete="SET NULL"),
        nullable=True,
    )
    commercial_selection: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AiOperationalUsage(Base):
    __tablename__ = "ai_operational_usage"
    __table_args__ = (
        CheckConstraint(
            "profile_mode IN ('operational', 'bounded_verification')",
            name="ck_ai_op_usage_profile_mode",
        ),
        CheckConstraint(
            "operation IN ('concierge_turn', 'survey_normalize')",
            name="ck_ai_op_usage_operation",
        ),
        CheckConstraint(
            "status IN ('reserved', 'completed', 'cancelled_measured', "
            "'failed_measured', 'failed_unknown', 'released_pre_transport')",
            name="ck_ai_op_usage_status",
        ),
        CheckConstraint(
            "reserved_input_tokens >= 0 AND reserved_output_tokens >= 0 AND "
            "reserved_cost_microusd >= 0 AND "
            "(actual_input_tokens IS NULL OR actual_input_tokens >= 0) AND "
            "(actual_output_tokens IS NULL OR actual_output_tokens >= 0) AND "
            "(actual_cost_microusd IS NULL OR actual_cost_microusd >= 0) AND "
            "(latency_ms IS NULL OR latency_ms >= 0)",
            name="ck_ai_op_usage_nonnegative",
        ),
        CheckConstraint(
            "usage_day_vn ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' AND "
            "usage_month_vn ~ '^[0-9]{4}-[0-9]{2}$'",
            name="ck_ai_op_usage_day_month",
        ),
        Index("ix_ai_op_usage_day_profile", "usage_day_vn", "profile_mode"),
        Index("ix_ai_op_usage_month_profile", "usage_month_vn", "profile_mode"),
        Index("ix_ai_op_usage_actor_created", "actor_key", "created_at"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    reservation_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    profile_mode: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'operational'::text")
    )
    actor_key: Mapped[str] = mapped_column(Text, nullable=False)
    operation: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'reserved'::text")
    )
    reserved_input_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    reserved_output_tokens: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    reserved_cost_microusd: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )
    actual_input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_cost_microusd: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    usage_day_vn: Mapped[str] = mapped_column(Text, nullable=False)
    usage_month_vn: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
