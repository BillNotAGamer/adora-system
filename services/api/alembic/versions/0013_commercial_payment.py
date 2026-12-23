"""Enable quoted commercial charges while keeping historical payment terms."""

from alembic import op

revision = "0013_commercial_payment"
down_revision = "0012_sepay_demo"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE adora.service_orders
          DROP CONSTRAINT ck_service_order_payment_terms,
          ADD CONSTRAINT ck_service_order_payment_terms CHECK (
            (payment_mode = 'simulated' AND grand_total IS NULL AND charge_amount IS NULL
             AND received_amount IS NULL AND payment_reference IS NULL AND payment_terms IS NULL
             AND payment_expires_at IS NULL AND pricing_snapshot IS NULL
             AND status IN ('pending_payment','cancelled','paid_demo'))
            OR
            (payment_mode IN ('sepay_demo', 'sepay_commercial')
             AND grand_total IS NOT NULL AND grand_total = amount_vnd
             AND charge_amount IS NOT NULL
             AND ((payment_mode = 'sepay_demo' AND charge_amount = 2000)
                  OR (payment_mode = 'sepay_commercial' AND charge_amount = grand_total))
             AND received_amount IS NOT NULL AND received_amount BETWEEN 0 AND charge_amount
             AND payment_reference IS NOT NULL AND payment_reference ~ '^ADORA[A-Z0-9]{16}$'
             AND payment_terms IS NOT NULL AND payment_expires_at IS NOT NULL
             AND pricing_snapshot IS NOT NULL AND status <> 'paid_demo'
             AND ((status = 'paid' AND received_amount = charge_amount)
                  OR (status <> 'paid' AND received_amount = 0)))
          );

        CREATE UNIQUE INDEX uq_service_order_commercial_journey_revision
          ON adora.service_orders (user_id, journey_id, journey_revision)
          WHERE payment_mode = 'sepay_commercial';

        CREATE FUNCTION adora.guard_service_transfer_amount() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.disposition = 'confirmed' AND NOT EXISTS (
            SELECT 1 FROM adora.service_orders o
            WHERE o.id = NEW.order_id AND o.charge_amount = NEW.amount_vnd
              AND o.payment_mode IN ('sepay_demo', 'sepay_commercial')
          ) THEN
            RAISE EXCEPTION 'confirmed transfer must match immutable order amount';
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER service_transfer_amount
          BEFORE INSERT OR UPDATE OF disposition, order_id, amount_vnd
          ON adora.service_bank_transfers
          FOR EACH ROW EXECUTE FUNCTION adora.guard_service_transfer_amount();

        ALTER TABLE adora.service_bank_transfers
          DROP CONSTRAINT ck_service_bank_confirmed,
          ADD CONSTRAINT ck_service_bank_confirmed CHECK (
            disposition <> 'confirmed' OR order_id IS NOT NULL
          );
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM adora.service_orders WHERE payment_mode = 'sepay_commercial')
          THEN RAISE EXCEPTION 'Refusing to downgrade commercial orders'; END IF;
        END $$;
        ALTER TABLE adora.service_bank_transfers
          DROP CONSTRAINT ck_service_bank_confirmed,
          ADD CONSTRAINT ck_service_bank_confirmed CHECK (
            disposition <> 'confirmed' OR (order_id IS NOT NULL AND amount_vnd = 2000)
          );
        DROP TRIGGER service_transfer_amount ON adora.service_bank_transfers;
        DROP FUNCTION adora.guard_service_transfer_amount();
        DROP INDEX adora.uq_service_order_commercial_journey_revision;
        ALTER TABLE adora.service_orders
          DROP CONSTRAINT ck_service_order_payment_terms,
          ADD CONSTRAINT ck_service_order_payment_terms CHECK (
            (payment_mode = 'simulated' AND grand_total IS NULL AND charge_amount IS
             NULL AND received_amount IS NULL AND payment_reference IS NULL AND
             payment_terms IS NULL AND payment_expires_at IS NULL AND
             pricing_snapshot IS NULL AND status IN
             ('pending_payment','cancelled','paid_demo')) OR (payment_mode =
             'sepay_demo' AND grand_total IS NOT NULL AND grand_total = amount_vnd
             AND charge_amount IS NOT NULL AND charge_amount = 2000 AND
             received_amount IS NOT NULL AND received_amount BETWEEN 0 AND 2000 AND
             payment_reference IS NOT NULL AND payment_reference ~
             '^ADORA[A-Z0-9]{16}$' AND payment_terms IS NOT NULL AND
             payment_expires_at IS NOT NULL AND pricing_snapshot IS NOT NULL AND
             status <> 'paid_demo' AND ((status = 'paid' AND received_amount =
             charge_amount) OR (status <> 'paid' AND received_amount = 0)))
          );
    """)
