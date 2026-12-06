"""Cloud media storage, optimized variants, and versioned asset governance.

Revision ID: 0010_cloud_media_assets
Revises: 0009_email_live_campaign_quota
Create Date: 2026-12-06 17:00:00+07:00
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0010_cloud_media_assets"
down_revision: str | Sequence[str] | None = "0009_email_live_campaign_quota"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL_FILE = (
    Path(__file__).resolve().parents[4]
    / "infrastructure"
    / "db"
    / "sql"
    / "0010_cloud_media_assets.sql"
)


def upgrade() -> None:
    sql = SQL_FILE.read_text(encoding="utf-8")
    op.execute(sql)


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS adora.cms_media_revisions;
        DROP TABLE IF EXISTS adora.cms_media_variants;
        DROP INDEX IF EXISTS adora.ix_cms_media_provider_status;
        DROP INDEX IF EXISTS adora.ix_cms_media_entity_pub;
        ALTER TABLE adora.cms_media_assets
            DROP CONSTRAINT IF EXISTS ck_cms_media_version_rev,
            DROP CONSTRAINT IF EXISTS ck_cms_media_processing_status,
            DROP CONSTRAINT IF EXISTS ck_cms_media_dimensions,
            DROP CONSTRAINT IF EXISTS ck_cms_media_category,
            DROP CONSTRAINT IF EXISTS ck_cms_media_entity_type,
            DROP CONSTRAINT IF EXISTS ck_cms_media_storage_provider,
            DROP CONSTRAINT IF EXISTS ck_cms_media_status,
            DROP CONSTRAINT IF EXISTS ck_cms_media_bytes,
            DROP COLUMN IF EXISTS campaign_id,
            DROP COLUMN IF EXISTS withdrawal_reason,
            DROP COLUMN IF EXISTS withdrawn_by,
            DROP COLUMN IF EXISTS withdrawn_at,
            DROP COLUMN IF EXISTS published_at,
            DROP COLUMN IF EXISTS replaced_by_asset_id,
            DROP COLUMN IF EXISTS revision_no,
            DROP COLUMN IF EXISTS version_no,
            DROP COLUMN IF EXISTS processing_error,
            DROP COLUMN IF EXISTS processing_status,
            DROP COLUMN IF EXISTS height,
            DROP COLUMN IF EXISTS width,
            DROP COLUMN IF EXISTS source_reference,
            DROP COLUMN IF EXISTS is_representative,
            DROP COLUMN IF EXISTS category,
            DROP COLUMN IF EXISTS entity_id,
            DROP COLUMN IF EXISTS entity_type,
            DROP COLUMN IF EXISTS storage_key,
            DROP COLUMN IF EXISTS storage_bucket,
            DROP COLUMN IF EXISTS storage_provider;
        ALTER TABLE adora.cms_media_assets
            ADD CONSTRAINT ck_cms_media_bytes CHECK (byte_size > 0 AND byte_size <= 5242880),
            ADD CONSTRAINT ck_cms_media_status CHECK (
                status IN ('draft', 'in_review', 'approved', 'published', 'rejected', 'archived')
            );
        """
    )
