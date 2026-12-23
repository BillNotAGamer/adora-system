"""Administration & Operations Platform schema; revision 0007_admin_operations."""

from pathlib import Path

from alembic import op

revision = "0007_admin_operations"
down_revision = "0006_customer_account_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql_path = (
        Path(__file__).resolve().parents[4]
        / "infrastructure/db/sql/0007_admin_operations_platform.sql"
    )
    op.execute(sql_path.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS adora.admin_system_settings")
    op.execute("DROP TABLE IF EXISTS adora.admin_service_catalog_versions")
    op.execute("DROP TABLE IF EXISTS adora.admin_ai_telemetry")
    op.execute("DROP TABLE IF EXISTS adora.admin_ai_configs")
    op.execute("DROP TABLE IF EXISTS adora.cms_accommodation_areas")
    op.execute("DROP TABLE IF EXISTS adora.cms_transport_templates")
    op.execute("DROP TABLE IF EXISTS adora.cms_source_governance")
    op.execute("DROP TABLE IF EXISTS adora.cms_media_assets")
    op.execute("DROP TABLE IF EXISTS adora.cms_editorial_entries")
    op.execute("DROP TABLE IF EXISTS adora.cms_catalog_publications")
    op.execute("DROP TABLE IF EXISTS adora.staff_role_assignments")
    op.execute("DROP TABLE IF EXISTS adora.admin_roles")
    op.execute(
        "ALTER TABLE adora.refresh_sessions "
        "DROP CONSTRAINT IF EXISTS ck_refresh_sessions_scope, "
        "DROP COLUMN IF EXISTS session_scope"
    )
