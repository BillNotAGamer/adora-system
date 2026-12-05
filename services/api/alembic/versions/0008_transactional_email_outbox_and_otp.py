"""Transactional Email Outbox, Secure OTP & Live Quota Ledger; revision 0008_transactional_email."""

from pathlib import Path

from alembic import op

revision = "0008_transactional_email"
down_revision = "0007_admin_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql_path = (
        Path(__file__).resolve().parents[4]
        / "infrastructure/db/sql/0008_transactional_email_outbox_and_otp.sql"
    )
    op.execute(sql_path.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS adora.email_live_quota_ledger")
    op.execute("DROP TABLE IF EXISTS adora.email_outbox_events")
    op.execute("DROP TABLE IF EXISTS adora.email_outbox_messages")
    op.execute("DROP TABLE IF EXISTS adora.email_otp_challenges")
