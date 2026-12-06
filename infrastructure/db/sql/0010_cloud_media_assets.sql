-- ADORA V2.1-02: Cloud Media & Content Infrastructure (Cloudflare R2 + Governed Variants & History)
-- Strictly additive migration extending cms_media_assets and adding cms_media_variants + cms_media_revisions.
-- Preserves all historical migrations, local filesystem media rows, and V2.0/V2.1-01 tables.

ALTER TABLE adora.cms_media_assets
    DROP CONSTRAINT IF EXISTS ck_cms_media_bytes,
    DROP CONSTRAINT IF EXISTS ck_cms_media_status;

ALTER TABLE adora.cms_media_assets
    ADD COLUMN IF NOT EXISTS storage_provider TEXT NOT NULL DEFAULT 'local',
    ADD COLUMN IF NOT EXISTS storage_bucket TEXT,
    ADD COLUMN IF NOT EXISTS storage_key TEXT,
    ADD COLUMN IF NOT EXISTS entity_type TEXT NOT NULL DEFAULT 'destination',
    ADD COLUMN IF NOT EXISTS entity_id TEXT,
    ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'gallery',
    ADD COLUMN IF NOT EXISTS is_representative BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS source_reference TEXT,
    ADD COLUMN IF NOT EXISTS width INTEGER,
    ADD COLUMN IF NOT EXISTS height INTEGER,
    ADD COLUMN IF NOT EXISTS processing_status TEXT NOT NULL DEFAULT 'ready',
    ADD COLUMN IF NOT EXISTS processing_error TEXT,
    ADD COLUMN IF NOT EXISTS version_no INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS revision_no INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS replaced_by_asset_id UUID REFERENCES adora.cms_media_assets(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS published_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS withdrawn_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS withdrawn_by UUID REFERENCES adora.users(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS withdrawal_reason TEXT,
    ADD COLUMN IF NOT EXISTS campaign_id TEXT;

-- Backfill safe entity_id and storage_key for any existing local rows
UPDATE adora.cms_media_assets
SET entity_id = COALESCE(entity_id, target_entry_id, target_slug),
    storage_key = COALESCE(storage_key, storage_rel_path)
WHERE entity_id IS NULL OR storage_key IS NULL;

ALTER TABLE adora.cms_media_assets
    ADD CONSTRAINT ck_cms_media_bytes CHECK (byte_size > 0 AND byte_size <= 15728640),
    ADD CONSTRAINT ck_cms_media_status CHECK (
        status IN ('draft', 'in_review', 'approved', 'published', 'withdrawn', 'rejected', 'archived')
    ),
    ADD CONSTRAINT ck_cms_media_storage_provider CHECK (storage_provider IN ('local', 'r2')),
    ADD CONSTRAINT ck_cms_media_entity_type CHECK (
        entity_type IN (
            'destination',
            'activity',
            'transport_flight',
            'transport_coach',
            'transport_local',
            'accommodation_area'
        )
    ),
    ADD CONSTRAINT ck_cms_media_category CHECK (
        category IN ('hero', 'gallery', 'activity', 'transport', 'accommodation', 'editorial')
    ),
    ADD CONSTRAINT ck_cms_media_dimensions CHECK (
        (width IS NULL OR width > 0) AND (height IS NULL OR height > 0)
    ),
    ADD CONSTRAINT ck_cms_media_processing_status CHECK (
        processing_status IN ('pending', 'processing', 'ready', 'failed', 'replaced', 'withdrawn')
    ),
    ADD CONSTRAINT ck_cms_media_version_rev CHECK (version_no > 0 AND revision_no > 0);

CREATE INDEX IF NOT EXISTS ix_cms_media_entity_pub
    ON adora.cms_media_assets (entity_type, entity_id, status, is_representative, display_order);

CREATE INDEX IF NOT EXISTS ix_cms_media_provider_status
    ON adora.cms_media_assets (storage_provider, status, created_at);

CREATE TABLE IF NOT EXISTS adora.cms_media_variants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_id UUID NOT NULL REFERENCES adora.cms_media_assets(id) ON DELETE CASCADE,
    version_no INTEGER NOT NULL DEFAULT 1,
    variant_kind TEXT NOT NULL,
    storage_provider TEXT NOT NULL DEFAULT 'local',
    storage_bucket TEXT,
    storage_key TEXT NOT NULL UNIQUE,
    mime_type TEXT NOT NULL,
    byte_size INTEGER NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_cms_media_variant_asset_ver_kind UNIQUE (asset_id, version_no, variant_kind),
    CONSTRAINT ck_cms_media_variant_version CHECK (version_no > 0),
    CONSTRAINT ck_cms_media_variant_kind CHECK (variant_kind IN ('thumbnail', 'card', 'hero')),
    CONSTRAINT ck_cms_media_variant_provider CHECK (storage_provider IN ('local', 'r2')),
    CONSTRAINT ck_cms_media_variant_mime CHECK (mime_type IN ('image/webp', 'image/jpeg', 'image/png')),
    CONSTRAINT ck_cms_media_variant_bytes CHECK (byte_size > 0 AND byte_size <= 15728640),
    CONSTRAINT ck_cms_media_variant_dims CHECK (width > 0 AND height > 0),
    CONSTRAINT ck_cms_media_variant_sha CHECK (length(sha256) = 64)
);

CREATE INDEX IF NOT EXISTS ix_cms_media_variants_asset_active
    ON adora.cms_media_variants (asset_id, is_active, variant_kind);

CREATE TABLE IF NOT EXISTS adora.cms_media_revisions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_id UUID NOT NULL REFERENCES adora.cms_media_assets(id) ON DELETE CASCADE,
    version_no INTEGER NOT NULL DEFAULT 1,
    operation_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    storage_provider TEXT NOT NULL DEFAULT 'local',
    storage_bucket TEXT,
    original_storage_key TEXT NOT NULL,
    original_sha256 TEXT NOT NULL,
    original_byte_size INTEGER NOT NULL,
    variant_manifest JSONB NOT NULL DEFAULT '[]'::jsonb,
    actor_id UUID REFERENCES adora.users(id) ON DELETE SET NULL,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_cms_media_rev_version CHECK (version_no > 0),
    CONSTRAINT ck_cms_media_rev_event CHECK (
        event_type IN (
            'uploaded',
            'replaced',
            'metadata_updated',
            'submitted',
            'approved',
            'published',
            'withdrawn',
            'rejected',
            'archived',
            'cleanup_orphan'
        )
    ),
    CONSTRAINT ck_cms_media_rev_provider CHECK (storage_provider IN ('local', 'r2')),
    CONSTRAINT ck_cms_media_rev_sha CHECK (length(original_sha256) = 64),
    CONSTRAINT ck_cms_media_rev_bytes CHECK (original_byte_size > 0 AND original_byte_size <= 15728640),
    CONSTRAINT ck_cms_media_rev_manifest CHECK (jsonb_typeof(variant_manifest) = 'array')
);

CREATE INDEX IF NOT EXISTS ix_cms_media_revisions_asset_ver
    ON adora.cms_media_revisions (asset_id, version_no, created_at);
