"""Survey-driven discovery persistence and durable Gemini operational usage ledger.

Revision ID: 0011_survey_discovery_ai
Revises: 0010_cloud_media_assets
Create Date: 2026-12-06 23:00:00+07:00
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "0011_survey_discovery_ai"
down_revision: str | Sequence[str] | None = "0010_cloud_media_assets"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL_FILE = (
    Path(__file__).resolve().parents[4]
    / "infrastructure"
    / "db"
    / "sql"
    / "0011_survey_discovery_and_operational_ai.sql"
)


def upgrade() -> None:
    sql = SQL_FILE.read_text(encoding="utf-8")
    op.execute(sql)


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS adora.ai_operational_usage;
        DROP TABLE IF EXISTS adora.discovery_surveys;
        """
    )
