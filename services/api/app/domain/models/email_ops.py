"""ORM models for ADORA V2.1-01 transactional email outbox, OTP challenges, and live quota."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.models.base import SCHEMA_NAME, Base


class EmailOtpChallenge(Base):
    __tablename__ = "email_otp_challenges"
    __table_args__ = (
        CheckConstraint("purpose IN ('email_verification')", name="ck_email_otp_purpose"),
        CheckConstraint(
            "attempt_count >= 0 AND max_attempts >= 1 AND max_attempts <= 20",
            name="ck_email_otp_attempts",
        ),
        CheckConstraint("expires_at > created_at", name="ck_email_otp_expiry"),
        Index(
            "ix_email_otp_user_purpose_created",
            "user_id",
            "purpose",
            text("created_at DESC"),
        ),
        Index(
            "ix_email_otp_active_lookup",
            "email_normalized",
            "purpose",
            text("created_at DESC"),
            postgresql_where=text("consumed_at IS NULL AND superseded_at IS NULL"),
        ),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="CASCADE"),
        nullable=False,
    )
    purpose: Mapped[str] = mapped_column(String(40), nullable=False)
    email_normalized: Mapped[str] = mapped_column(String(254), nullable=False)
    code_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=5, server_default=text("5")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    requested_ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


class EmailOutboxMessage(Base):
    __tablename__ = "email_outbox_messages"
    __table_args__ = (
        CheckConstraint(
            "category IN ("
            "'account_verification_otp', 'welcome_verified', 'password_reset', "
            "'password_changed', 'order_confirmation', 'payment_fulfillment', 'order_cancellation'"
            ")",
            name="ck_email_outbox_category",
        ),
        CheckConstraint(
            "status IN ("
            "'pending', 'processing', 'provider_accepted', 'delivered', 'retry_scheduled', "
            "'failed', 'uncertain_delivery', 'expired', 'cancelled'"
            ")",
            name="ck_email_outbox_status",
        ),
        CheckConstraint(
            "attempt_count >= 0 AND max_attempts >= 1 AND max_attempts <= 10",
            name="ck_email_outbox_attempts",
        ),
        Index(
            "ix_email_outbox_claim",
            "status",
            text("next_attempt_at ASC"),
            text("created_at ASC"),
        ),
        Index(
            "ix_email_outbox_lease",
            "status",
            text("lease_expires_at ASC"),
            postgresql_where=text("status = 'processing'"),
        ),
        Index("ix_email_outbox_admin_list", text("created_at DESC"), "id"),
        Index("ix_email_outbox_cat_status", "category", "status", text("created_at DESC")),
        Index(
            "ix_email_outbox_user",
            "user_id",
            text("created_at DESC"),
            postgresql_where=text("user_id IS NOT NULL"),
        ),
        Index(
            "ix_email_outbox_order",
            "order_id",
            text("created_at DESC"),
            postgresql_where=text("order_id IS NOT NULL"),
        ),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    logical_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    template_code: Mapped[str] = mapped_column(String(64), nullable=False)
    template_version: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient_email_masked: Mapped[str] = mapped_column(String(254), nullable=False)
    recipient_email_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    subject: Mapped[str] = mapped_column(String(240), nullable=False)
    encrypted_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_key_id: Mapped[str] = mapped_column(
        String(32), nullable=False, default="v1", server_default=text("'v1'")
    )
    attachment_refs: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending", server_default=text("'pending'")
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    max_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3, server_default=text("3")
    )
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_owner: Mapped[str | None] = mapped_column(String(80), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    provider_name: Mapped[str | None] = mapped_column(String(32), nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(240), nullable=True)
    provider_status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    last_error_redacted: Mapped[str | None] = mapped_column(String(300), nullable=True)
    correlation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=False,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    order_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.service_orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    otp_challenge_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.email_otp_challenges.id", ondelete="SET NULL"),
        nullable=True,
    )
    action_token_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.auth_action_tokens.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class EmailOutboxEvent(Base):
    __tablename__ = "email_outbox_events"
    __table_args__ = (
        CheckConstraint(
            "status_after IN ("
            "'pending', 'processing', 'provider_accepted', 'delivered', 'retry_scheduled', "
            "'failed', 'uncertain_delivery', 'expired', 'cancelled'"
            ")",
            name="ck_email_outbox_event_status",
        ),
        Index("ix_email_outbox_events_message", "message_id", text("created_at ASC")),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    message_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.email_outbox_messages.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status_after: Mapped[str] = mapped_column(String(32), nullable=False)
    attempt_no: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    provider_name: Mapped[str | None] = mapped_column(String(32), nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(240), nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    detail_redacted: Mapped[str | None] = mapped_column(String(300), nullable=True)
    actor_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class EmailLiveQuotaLedger(Base):
    __tablename__ = "email_live_quota_ledger"
    __table_args__ = (
        CheckConstraint(
            "live_requests_used >= 0 AND max_requests >= 0",
            name="ck_email_live_quota_nonneg",
        ),
        CheckConstraint(
            "max_requests <= 8 AND live_requests_used <= max_requests",
            name="ck_email_live_quota_ceiling",
        ),
        CheckConstraint(
            "expires_at IS NULL OR authorized_at IS NULL OR expires_at > authorized_at",
            name="ck_email_live_quota_expiry",
        ),
        {"schema": SCHEMA_NAME},
    )

    scope_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    live_requests_used: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    max_requests: Mapped[int] = mapped_column(
        Integer, nullable=False, default=5, server_default=text("5")
    )
    live_enabled_since: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    campaign_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    authorized_recipient_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    authorized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_message_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.email_outbox_messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
