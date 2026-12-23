"""Customer account lifecycle, action tokens, and session metadata; revision 0006."""

from pathlib import Path

from alembic import op

revision = "0006_customer_account_lifecycle"
down_revision = "0005_travel_pack"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql_path = (
        Path(__file__).resolve().parents[4]
        / "infrastructure/db/sql/0006_customer_account_lifecycle.sql"
    )
    op.execute(sql_path.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS adora.auth_action_tokens")
    op.execute(
        "ALTER TABLE adora.refresh_sessions "
        "DROP COLUMN IF EXISTS last_used_at, "
        "DROP COLUMN IF EXISTS client_label"
    )
    op.execute(
        "ALTER TABLE adora.users "
        "DROP CONSTRAINT IF EXISTS ck_users_travel_preferences, "
        "DROP CONSTRAINT IF EXISTS ck_users_preferred_language, "
        "DROP COLUMN IF EXISTS ai_consent_default, "
        "DROP COLUMN IF EXISTS travel_preferences, "
        "DROP COLUMN IF EXISTS preferred_language, "
        "DROP COLUMN IF EXISTS tokens_valid_after"
    )
