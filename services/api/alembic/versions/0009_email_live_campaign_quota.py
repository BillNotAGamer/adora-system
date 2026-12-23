"""Email live campaign governance and 8-request hard quota ceiling.

Revision ID: 0009_email_live_campaign_quota
Revises: 0008_transactional_email
Create Date: 2026-12-06 04:05:00+07:00
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0009_email_live_campaign_quota"
down_revision: str | Sequence[str] | None = "0008_transactional_email"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL_FILE = (
    Path(__file__).resolve().parents[4]
    / "infrastructure"
    / "db"
    / "sql"
    / "0009_email_live_campaign_quota.sql"
)


def upgrade() -> None:
    sql = SQL_FILE.read_text(encoding="utf-8")
    op.execute(sql)


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE adora.email_live_quota_ledger
            DROP CONSTRAINT IF EXISTS ck_email_live_quota_expiry,
            DROP CONSTRAINT IF EXISTS ck_email_live_quota_ceiling,
            DROP COLUMN IF EXISTS closed_at,
            DROP COLUMN IF EXISTS expires_at,
            DROP COLUMN IF EXISTS authorized_at,
            DROP COLUMN IF EXISTS authorized_recipient_hash,
            DROP COLUMN IF EXISTS campaign_id;
        """
    )
