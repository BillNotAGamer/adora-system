"""SQLAlchemy ORM mappings for ADORA V2-04 Administration & Operations Platform."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.models.base import SCHEMA_NAME, Base


class AdminRole(Base):
    __tablename__ = "admin_roles"
    __table_args__ = (
        CheckConstraint("code ~ '^[a-z][a-z0-9_]{2,40}$'", name="ck_admin_roles_code"),
        CheckConstraint("jsonb_typeof(permissions) = 'array'", name="ck_admin_roles_permissions"),
        {"schema": SCHEMA_NAME},
    )

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    permissions: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class StaffRoleAssignment(Base):
    __tablename__ = "staff_role_assignments"
    __table_args__ = (
        CheckConstraint("length(btrim(reason)) BETWEEN 1 AND 300", name="ck_staff_role_reason"),
        Index(
            "uq_staff_active_role",
            "user_id",
            "role_code",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index(
            "ix_staff_role_user_active",
            "user_id",
            postgresql_where=text("revoked_at IS NULL"),
        ),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="CASCADE"),
        nullable=False,
    )
    role_code: Mapped[str] = mapped_column(
        Text, ForeignKey(f"{SCHEMA_NAME}.admin_roles.code", ondelete="RESTRICT"), nullable=False
    )
    assigned_by: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL")
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'bootstrap'::text")
    )


class CmsCatalogPublication(Base):
    __tablename__ = "cms_catalog_publications"
    __table_args__ = (
        CheckConstraint("version_no > 0", name="ck_cms_pub_version"),
        CheckConstraint("status IN ('published', 'superseded')", name="ck_cms_pub_status"),
        CheckConstraint("length(snapshot_sha256) = 64", name="ck_cms_pub_hash"),
        CheckConstraint("jsonb_typeof(snapshot_payload) = 'object'", name="ck_cms_pub_payload"),
        Index(
            "uq_cms_single_published",
            "status",
            unique=True,
            postgresql_where=text("status = 'published'"),
        ),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'published'::text")
    )
    published_by: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    rollback_from_version: Mapped[int | None] = mapped_column(Integer)
    change_summary: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    entry_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    snapshot_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class CmsEditorialEntry(Base):
    __tablename__ = "cms_editorial_entries"
    __table_args__ = (
        UniqueConstraint("source_entry_id", "revision_no", name="uq_cms_editorial_source_rev"),
        CheckConstraint(
            "entity_scope IN ('discovery_entry', 'pilot_cluster', 'poi')",
            name="ck_cms_editorial_scope",
        ),
        CheckConstraint("revision_no > 0", name="ck_cms_editorial_rev"),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'published', "
            "'rejected', 'archived', 'superseded')",
            name="ck_cms_editorial_status",
        ),
        CheckConstraint(
            "reference_kind IN ('attraction', 'settlement', 'cluster')",
            name="ck_cms_editorial_ref_kind",
        ),
        CheckConstraint("jsonb_typeof(intent_tags) = 'array'", name="ck_cms_editorial_intents"),
        CheckConstraint(
            "jsonb_typeof(source_provenance) = 'object'", name="ck_cms_editorial_provenance"
        ),
        CheckConstraint("editorial_weight BETWEEN -100 AND 100", name="ck_cms_editorial_weight"),
        Index("ix_cms_editorial_status_updated", "status", "updated_at"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    source_entry_id: Mapped[str] = mapped_column(Text, nullable=False)
    entity_scope: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'discovery_entry'::text")
    )
    revision_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'::text"))
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    editorial_summary: Mapped[str] = mapped_column(Text, nullable=False)
    tagline: Mapped[str | None] = mapped_column(Text)
    story: Mapped[str | None] = mapped_column(Text)
    exploration_style: Mapped[str | None] = mapped_column(Text)
    intent_tags: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    editorial_weight: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    planning_eligible_override: Mapped[bool | None] = mapped_column(Boolean)
    province_code: Mapped[str | None] = mapped_column(Text)
    reference_kind: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'attraction'::text")
    )
    source_provenance: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    author_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL")
    )
    review_notes: Mapped[str | None] = mapped_column(Text)
    publication_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.cms_catalog_publications.id", ondelete="SET NULL"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class CmsMediaAsset(Base):
    __tablename__ = "cms_media_assets"
    __table_args__ = (
        CheckConstraint(
            "mime_type IN ('image/webp', 'image/jpeg', 'image/png')", name="ck_cms_media_mime"
        ),
        CheckConstraint("byte_size > 0 AND byte_size <= 15728640", name="ck_cms_media_bytes"),
        CheckConstraint("length(sha256) = 64", name="ck_cms_media_sha"),
        CheckConstraint(
            "allowed_scope IN ('internal_only', 'customer_presentation', 'restricted')",
            name="ck_cms_media_scope",
        ),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'published', "
            "'withdrawn', 'rejected', 'archived')",
            name="ck_cms_media_status",
        ),
        CheckConstraint(
            "storage_provider IN ('local', 'r2')", name="ck_cms_media_storage_provider"
        ),
        CheckConstraint(
            "entity_type IN ('destination', 'activity', 'transport_flight', "
            "'transport_coach', 'transport_local', 'accommodation_area')",
            name="ck_cms_media_entity_type",
        ),
        CheckConstraint(
            "category IN ('hero', 'gallery', 'activity', 'transport', "
            "'accommodation', 'editorial')",
            name="ck_cms_media_category",
        ),
        CheckConstraint(
            "(width IS NULL OR width > 0) AND (height IS NULL OR height > 0)",
            name="ck_cms_media_dimensions",
        ),
        CheckConstraint(
            "processing_status IN ('pending', 'processing', 'ready', "
            "'failed', 'replaced', 'withdrawn')",
            name="ck_cms_media_processing_status",
        ),
        CheckConstraint("version_no > 0 AND revision_no > 0", name="ck_cms_media_version_rev"),
        Index("ix_cms_media_slug_status", "target_slug", "status", "display_order"),
        Index(
            "ix_cms_media_entity_pub",
            "entity_type",
            "entity_id",
            "status",
            "is_representative",
            "display_order",
        ),
        Index("ix_cms_media_provider_status", "storage_provider", "status", "created_at"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    target_slug: Mapped[str] = mapped_column(Text, nullable=False)
    target_entry_id: Mapped[str | None] = mapped_column(Text)
    storage_rel_path: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    storage_provider: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'local'::text")
    )
    storage_bucket: Mapped[str | None] = mapped_column(Text)
    storage_key: Mapped[str | None] = mapped_column(Text)
    entity_type: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'destination'::text")
    )
    entity_id: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'gallery'::text")
    )
    is_representative: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    source_reference: Mapped[str | None] = mapped_column(Text)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    processing_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'ready'::text")
    )
    processing_error: Mapped[str | None] = mapped_column(Text)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    revision_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    replaced_by_asset_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.cms_media_assets.id", ondelete="SET NULL"),
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_by: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL")
    )
    withdrawal_reason: Mapped[str | None] = mapped_column(Text)
    campaign_id: Mapped[str | None] = mapped_column(Text)
    mime_type: Mapped[str] = mapped_column(Text, nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    alt_text: Mapped[str] = mapped_column(Text, nullable=False)
    caption: Mapped[str] = mapped_column(Text, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    source_creator: Mapped[str] = mapped_column(Text, nullable=False)
    rights_holder: Mapped[str | None] = mapped_column(Text)
    license_code: Mapped[str] = mapped_column(Text, nullable=False)
    attribution_text: Mapped[str] = mapped_column(Text, nullable=False)
    allowed_scope: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'internal_only'::text")
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'::text"))
    uploaded_by: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewed_by: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL")
    )
    review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class CmsMediaVariant(Base):
    __tablename__ = "cms_media_variants"
    __table_args__ = (
        UniqueConstraint(
            "asset_id", "version_no", "variant_kind", name="uq_cms_media_variant_asset_ver_kind"
        ),
        CheckConstraint("version_no > 0", name="ck_cms_media_variant_version"),
        CheckConstraint(
            "variant_kind IN ('thumbnail', 'card', 'hero')", name="ck_cms_media_variant_kind"
        ),
        CheckConstraint(
            "storage_provider IN ('local', 'r2')", name="ck_cms_media_variant_provider"
        ),
        CheckConstraint(
            "mime_type IN ('image/webp', 'image/jpeg', 'image/png')",
            name="ck_cms_media_variant_mime",
        ),
        CheckConstraint(
            "byte_size > 0 AND byte_size <= 15728640", name="ck_cms_media_variant_bytes"
        ),
        CheckConstraint("width > 0 AND height > 0", name="ck_cms_media_variant_dims"),
        CheckConstraint("length(sha256) = 64", name="ck_cms_media_variant_sha"),
        Index("ix_cms_media_variants_asset_active", "asset_id", "is_active", "variant_kind"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    asset_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.cms_media_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    variant_kind: Mapped[str] = mapped_column(Text, nullable=False)
    storage_provider: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'local'::text")
    )
    storage_bucket: Mapped[str | None] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    mime_type: Mapped[str] = mapped_column(Text, nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class CmsMediaRevision(Base):
    __tablename__ = "cms_media_revisions"
    __table_args__ = (
        CheckConstraint("version_no > 0", name="ck_cms_media_rev_version"),
        CheckConstraint(
            "event_type IN ('uploaded', 'replaced', 'metadata_updated', 'submitted', "
            "'approved', 'published', 'withdrawn', 'rejected', 'archived', 'cleanup_orphan')",
            name="ck_cms_media_rev_event",
        ),
        CheckConstraint("storage_provider IN ('local', 'r2')", name="ck_cms_media_rev_provider"),
        CheckConstraint("length(original_sha256) = 64", name="ck_cms_media_rev_sha"),
        CheckConstraint(
            "original_byte_size > 0 AND original_byte_size <= 15728640",
            name="ck_cms_media_rev_bytes",
        ),
        CheckConstraint(
            "jsonb_typeof(variant_manifest) = 'array'", name="ck_cms_media_rev_manifest"
        ),
        Index("ix_cms_media_revisions_asset_ver", "asset_id", "version_no", "created_at"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    asset_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.cms_media_assets.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    operation_id: Mapped[str] = mapped_column(Text, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    storage_provider: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'local'::text")
    )
    storage_bucket: Mapped[str | None] = mapped_column(Text)
    original_storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    original_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    original_byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    variant_manifest: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    actor_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL")
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class CmsSourceGovernance(Base):
    __tablename__ = "cms_source_governance"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('verified', 'under_review', 'restricted', 'unknown')",
            name="ck_cms_source_verif",
        ),
        CheckConstraint("jsonb_typeof(field_provenance) = 'object'", name="ck_cms_source_prov"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    source_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    source_name: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)
    snapshot_version: Mapped[str] = mapped_column(Text, nullable=False)
    license_code: Mapped[str] = mapped_column(Text, nullable=False)
    attribution_text: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'under_review'::text")
    )
    allow_internal_processing: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    allow_customer_presentation: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    allow_public_redistribution: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    allow_external_ai_transmission: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    field_provenance: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    review_notes: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class CmsTransportTemplate(Base):
    __tablename__ = "cms_transport_templates"
    __table_args__ = (
        UniqueConstraint("template_key", "revision_no", name="uq_cms_transport_key_rev"),
        CheckConstraint("revision_no > 0", name="ck_cms_transport_rev"),
        CheckConstraint("origin_code IN ('SGN', 'HAN', 'DAD')", name="ck_cms_transport_origin"),
        CheckConstraint(
            "destination_cluster IN ('hanoi', 'dalat', 'danang-hoian')",
            name="ck_cms_transport_cluster",
        ),
        CheckConstraint("mode IN ('flight', 'coach', 'local')", name="ck_cms_transport_mode"),
        CheckConstraint(
            "estimated_minutes > 0 AND door_to_door_minutes >= estimated_minutes "
            "AND transfer_minutes >= 0",
            name="ck_cms_transport_minutes",
        ),
        CheckConstraint(
            "illustrative_fare_vnd >= 0 AND illustrative_fare_vnd <= 100000000",
            name="ck_cms_transport_fare",
        ),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'published', 'rejected', 'archived')",
            name="ck_cms_transport_status",
        ),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    template_key: Mapped[str] = mapped_column(Text, nullable=False)
    revision_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    origin_code: Mapped[str] = mapped_column(Text, nullable=False)
    destination_cluster: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str] = mapped_column(Text, nullable=False)
    carrier_name: Mapped[str] = mapped_column(Text, nullable=False)
    hub_origin: Mapped[str] = mapped_column(Text, nullable=False)
    hub_destination: Mapped[str] = mapped_column(Text, nullable=False)
    city_pickup_note: Mapped[str | None] = mapped_column(Text)
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    door_to_door_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    illustrative_fare_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    transfer_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("30")
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'::text"))
    author_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL")
    )
    review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class CmsAccommodationArea(Base):
    __tablename__ = "cms_accommodation_areas"
    __table_args__ = (
        UniqueConstraint("area_key", "revision_no", name="uq_cms_accom_key_rev"),
        CheckConstraint("revision_no > 0", name="ck_cms_accom_rev"),
        CheckConstraint(
            "destination_cluster IN ('hanoi', 'dalat', 'danang-hoian')",
            name="ck_cms_accom_cluster",
        ),
        CheckConstraint("jsonb_typeof(suitable_intents) = 'array'", name="ck_cms_accom_intents"),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'published', 'rejected', 'archived')",
            name="ck_cms_accom_status",
        ),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    area_key: Mapped[str] = mapped_column(Text, nullable=False)
    revision_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    destination_cluster: Mapped[str] = mapped_column(Text, nullable=False)
    area_name: Mapped[str] = mapped_column(Text, nullable=False)
    editorial_rationale: Mapped[str] = mapped_column(Text, nullable=False)
    suitable_intents: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    mobility_assumptions: Mapped[str] = mapped_column(Text, nullable=False)
    geographic_reference: Mapped[str] = mapped_column(Text, nullable=False)
    provenance_note: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'::text"))
    author_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL")
    )
    review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AdminAiConfig(Base):
    __tablename__ = "admin_ai_configs"
    __table_args__ = (
        CheckConstraint("version_no > 0", name="ck_ai_cfg_ver"),
        CheckConstraint("status IN ('draft', 'active', 'archived')", name="ck_ai_cfg_status"),
        CheckConstraint(
            "max_calls_cap BETWEEN 1 AND 40 AND max_input_tokens_cap BETWEEN 256 AND 4000 "
            "AND max_output_tokens_cap BETWEEN 128 AND 1024",
            name="ck_ai_cfg_caps",
        ),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'::text"))
    prompt_label: Mapped[str] = mapped_column(Text, nullable=False)
    system_prompt_notes: Mapped[str] = mapped_column(Text, nullable=False)
    force_fallback_only: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    max_calls_cap: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("40"))
    max_input_tokens_cap: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("4000")
    )
    max_output_tokens_cap: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1024")
    )
    author_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    activated_by: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL")
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AdminAiTelemetry(Base):
    __tablename__ = "admin_ai_telemetry"
    __table_args__ = (
        CheckConstraint("mode IN ('live-ai', 'fallback', 'offline')", name="ck_ai_tel_mode"),
        CheckConstraint(
            "latency_ms >= 0 AND input_tokens >= 0 AND output_tokens >= 0 "
            "AND estimated_cost_microusd >= 0",
            name="ck_ai_tel_nonneg",
        ),
        Index("ix_ai_telemetry_occurred", "occurred_at"),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    event_kind: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str] = mapped_column(Text, nullable=False)
    provider_status: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(Text, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    estimated_cost_microusd: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    fallback_reason: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AdminServiceCatalogVersion(Base):
    __tablename__ = "admin_service_catalog_versions"
    __table_args__ = (
        UniqueConstraint("sku", "version_no", name="uq_admin_service_sku_ver"),
        CheckConstraint("version_no > 0", name="ck_admin_service_ver"),
        CheckConstraint("amount_vnd BETWEEN 1000 AND 1000000000", name="ck_admin_service_amount"),
        CheckConstraint("currency = 'VND'", name="ck_admin_service_currency"),
        CheckConstraint("demo_only = TRUE", name="ck_admin_service_demo"),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'published', 'rejected', 'archived')",
            name="ck_admin_service_status",
        ),
        {"schema": SCHEMA_NAME},
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    sku: Mapped[str] = mapped_column(Text, nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'VND'::text"))
    exclusions: Mapped[str] = mapped_column(Text, nullable=False)
    available: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    demo_only: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'::text"))
    effective_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    author_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewer_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL")
    )
    review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AdminSystemSetting(Base):
    __tablename__ = "admin_system_settings"
    __table_args__ = (
        CheckConstraint(
            "category IN ('editable', 'readonly_deployment', "
            "'sensitive_external', 'security_critical')",
            name="ck_sys_setting_cat",
        ),
        CheckConstraint("jsonb_typeof(value_json) = 'object'", name="ck_sys_setting_val"),
        {"schema": SCHEMA_NAME},
    )

    setting_key: Mapped[str] = mapped_column(Text, primary_key=True)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    value_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    updated_by: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey(f"{SCHEMA_NAME}.users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
