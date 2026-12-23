"""Additive provenance, deterministic pricing and Atelier persistence.

Revision ID: 0002_atelier
Revises: 0001_adora
"""
from pathlib import Path

from alembic import op

revision = "0002_atelier"
down_revision = "0001_adora"
branch_labels = None
depends_on = None


def upgrade():
    artifact = Path(__file__).resolve().parents[4] / "infrastructure/db/sql/0002_atelier_and_provenance.sql"
    # Versioned SQL, not live ORM imports. One execution preserves PL/pgSQL blocks.
    op.execute(artifact.read_text(encoding="utf-8"))


def downgrade():
    op.execute("ALTER TABLE adora.ai_generation_logs DROP CONSTRAINT fk_ai_session_owner, "
               "DROP CONSTRAINT ck_ai_usage, DROP COLUMN session_id, DROP COLUMN prompt_version, "
               "DROP COLUMN input_tokens, DROP COLUMN output_tokens, "
               "DROP COLUMN estimated_cost_usd_micros")
    for name in ("itinerary_revisions", "atelier_messages", "place_provenance",
                 "pricing_profiles", "atelier_sessions", "data_sources"):
        op.drop_table(name, schema="adora")
    op.execute("DROP FUNCTION adora.reject_versioned_mutation()")
    for name in ("license_code", "attribution_text", "source_url", "alt_text_vi"):
        op.drop_column("place_media", name, schema="adora")
    for name in ("uq_itinerary_owner", "ck_itinerary_travelers", "ck_itinerary_tier",
                 "ck_itinerary_pace", "ck_itinerary_revision"):
        op.execute(f"ALTER TABLE adora.itineraries DROP CONSTRAINT {name}")
    for name in ("traveler_count", "budget_tier", "pace", "current_revision_no"):
        op.drop_column("itineraries", name, schema="adora")
