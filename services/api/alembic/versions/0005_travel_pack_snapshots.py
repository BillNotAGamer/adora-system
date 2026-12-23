"""Immutable purchased reference journey; revision 0005_travel_pack."""
from pathlib import Path
from alembic import op

revision = "0005_travel_pack"
down_revision = "0004_demo_payments"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[4] / "infrastructure/db/sql/0005_travel_pack_snapshots.sql").read_text(encoding="utf-8"))


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT 1 FROM adora.service_order_journeys) THEN
      RAISE EXCEPTION 'purchased journey snapshots prevent downgrade'; END IF; END $$""")
    op.execute("DROP TABLE adora.service_order_journeys")
    op.execute("DROP FUNCTION adora.guard_order_journey()")
