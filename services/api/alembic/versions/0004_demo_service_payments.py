"""Synthetic service-payment evidence; revision 0004_demo_payments."""
from pathlib import Path
from alembic import op

revision = "0004_demo_payments"
down_revision = "0003_service_commerce"
branch_labels = None
depends_on = None


def upgrade():
    root = Path(__file__).resolve().parents[4]
    op.execute((root / "infrastructure/db/sql/0004_demo_service_payments.sql").read_text(encoding="utf-8"))


def downgrade():
    # Never reinterpret existing demo-paid evidence as an unpaid order.
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT 1 FROM adora.service_payment_attempts)
      OR EXISTS(SELECT 1 FROM adora.service_orders WHERE status='paid_demo') THEN
      RAISE EXCEPTION 'payment evidence prevents downgrade'; END IF; END $$""")
    op.execute("DROP TABLE adora.service_payment_events")
    op.execute("DROP TABLE adora.service_payment_attempts")
    op.execute("DROP FUNCTION adora.guard_service_payment_event()")
    op.execute("DROP FUNCTION adora.guard_service_payment_attempt()")
    op.execute("ALTER TABLE adora.service_orders DROP CONSTRAINT ck_service_order_status")
    op.execute("ALTER TABLE adora.service_orders ADD CONSTRAINT ck_service_order_status CHECK(status IN ('pending_payment','cancelled'))")
    # Restore exactly the historical guard definition, not the table-creation SQL.
    op.execute("""CREATE OR REPLACE FUNCTION adora.guard_service_order() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (to_jsonb(NEW) - 'status' - 'updated_at') IS DISTINCT FROM (to_jsonb(OLD) - 'status' - 'updated_at') THEN RAISE EXCEPTION 'service order snapshot is immutable'; END IF;
 IF NEW.status IS DISTINCT FROM OLD.status AND NOT (OLD.status='pending_payment' AND NEW.status='cancelled') THEN RAISE EXCEPTION 'invalid service order transition'; END IF;
 RETURN NEW;
END $$""")
