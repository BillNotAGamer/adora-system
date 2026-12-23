"""Add controlled real-money demonstration payment terms and SePay ledger."""

from alembic import op

revision = "0012_sepay_demo"
down_revision = "0011_survey_discovery_ai"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE adora.service_orders
          ADD COLUMN payment_mode text NOT NULL DEFAULT 'simulated',
          ADD COLUMN grand_total bigint,
          ADD COLUMN charge_amount bigint,
          ADD COLUMN received_amount bigint,
          ADD COLUMN payment_reference text UNIQUE,
          ADD COLUMN payment_terms jsonb,
          ADD COLUMN payment_expires_at timestamptz,
          ADD COLUMN pricing_snapshot jsonb,
          DROP CONSTRAINT ck_service_order_status;

        ALTER TABLE adora.service_orders
          ADD CONSTRAINT ck_service_order_status CHECK (
            status IN ('pending_payment','cancelled','paid_demo','paid','manual_review')
          ),
          ADD CONSTRAINT ck_service_order_payment_terms CHECK (
            (payment_mode = 'simulated' AND grand_total IS NULL AND charge_amount IS NULL
             AND received_amount IS NULL AND payment_reference IS NULL AND payment_terms IS NULL
             AND payment_expires_at IS NULL AND pricing_snapshot IS NULL
             AND status IN ('pending_payment','cancelled','paid_demo')) OR
            (payment_mode = 'sepay_demo' AND grand_total IS NOT NULL AND grand_total = amount_vnd
             AND charge_amount IS NOT NULL AND charge_amount = 2000
             AND received_amount IS NOT NULL AND received_amount BETWEEN 0 AND 2000
             AND payment_reference IS NOT NULL AND payment_reference ~ '^ADORA[A-Z0-9]{16}$'
             AND payment_terms IS NOT NULL AND payment_expires_at IS NOT NULL
             AND pricing_snapshot IS NOT NULL AND status <> 'paid_demo'
             AND ((status = 'paid' AND received_amount = charge_amount)
                  OR (status <> 'paid' AND received_amount = 0)))
          );

        CREATE TABLE adora.service_bank_transfers (
          provider_id bigint PRIMARY KEY,
          order_id uuid REFERENCES adora.service_orders (id) ON DELETE RESTRICT,
          amount_vnd bigint NOT NULL,
          bank_timestamp timestamptz NOT NULL,
          bank_reference text NOT NULL,
          receiving_account_sha256 text NOT NULL,
          payment_reference text,
          fingerprint text NOT NULL,
          disposition text NOT NULL,
          conflict_count bigint NOT NULL DEFAULT 0,
          last_conflict_sha256 text,
          last_conflict_at timestamptz,
          receipt_pdf bytea,
          receipt_sha256 text,
          created_at timestamptz NOT NULL DEFAULT now(),
          CONSTRAINT ck_service_bank_amount CHECK (provider_id > 0 AND amount_vnd > 0),
          CONSTRAINT ck_service_bank_disposition CHECK (
            disposition IN ('unmatched','ambiguous','underpaid','overpaid','late','early',
                            'additional','cancelled','review','confirmed')
          ),
          CONSTRAINT ck_service_bank_confirmed CHECK (
            disposition <> 'confirmed' OR (order_id IS NOT NULL AND amount_vnd = 2000)
          )
        );
        CREATE UNIQUE INDEX uq_service_bank_confirmed_order
          ON adora.service_bank_transfers (order_id) WHERE disposition = 'confirmed';
        CREATE INDEX ix_adora_service_bank_transfers_order_id
          ON adora.service_bank_transfers (order_id);
        CREATE INDEX ix_service_bank_disposition_created
          ON adora.service_bank_transfers (disposition, created_at);
        CREATE INDEX ix_service_bank_account_reference
          ON adora.service_bank_transfers (receiving_account_sha256, bank_reference)
          WHERE bank_reference <> '';
        ALTER TABLE adora.service_bank_transfers ENABLE ROW LEVEL SECURITY;
        REVOKE ALL ON adora.service_bank_transfers FROM PUBLIC;
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'adora_app_runtime') THEN
            GRANT SELECT, INSERT, UPDATE ON adora.service_bank_transfers TO adora_app_runtime;
            REVOKE DELETE ON adora.service_bank_transfers FROM adora_app_runtime;
            CREATE POLICY service_bank_runtime ON adora.service_bank_transfers
              TO adora_app_runtime USING (true) WITH CHECK (true);
          END IF;
        END $$;

        ALTER FUNCTION adora.guard_service_order() RENAME TO guard_service_order_before_sepay;
        DROP TRIGGER service_order_immutable ON adora.service_orders;
        CREATE FUNCTION adora.guard_service_order() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'INSERT' THEN
            IF NEW.status <> 'pending_payment' THEN
              RAISE EXCEPTION 'service order must start pending';
            END IF;
            RETURN NEW;
          END IF;
          IF (to_jsonb(NEW) - 'status' - 'updated_at' - 'received_amount') IS DISTINCT FROM
             (to_jsonb(OLD) - 'status' - 'updated_at' - 'received_amount') THEN
            RAISE EXCEPTION 'service order snapshot is immutable';
          END IF;
          IF OLD.status = NEW.status THEN
            RETURN NEW;
          END IF;
          IF NEW.payment_mode = 'simulated' THEN
            IF OLD.status <> 'pending_payment' OR NEW.status NOT IN ('cancelled','paid_demo') THEN
              RAISE EXCEPTION 'invalid simulated service order transition';
            END IF;
            IF NEW.status = 'paid_demo' AND NOT EXISTS (
              SELECT 1 FROM adora.service_payment_attempts a
              JOIN adora.service_payment_events e ON e.attempt_id = a.id
              WHERE a.order_id = NEW.id AND a.user_id = NEW.user_id
                AND a.amount_vnd = NEW.amount_vnd AND a.currency = NEW.currency
                AND a.status = 'succeeded_demo' AND e.status = 'succeeded_demo'
                AND e.order_id = NEW.id
            ) THEN RAISE EXCEPTION 'successful synthetic evidence required'; END IF;
          ELSE
            IF NOT ((OLD.status = 'pending_payment' AND NEW.status = 'manual_review')
                     OR (OLD.status IN ('pending_payment','manual_review') AND NEW.status = 'paid'))
            THEN RAISE EXCEPTION 'invalid VietQR service order transition'; END IF;
            IF NEW.status = 'paid' AND NOT EXISTS (
              SELECT 1 FROM adora.service_bank_transfers t
              WHERE t.order_id = NEW.id AND t.disposition = 'confirmed'
                AND t.amount_vnd = NEW.received_amount AND t.conflict_count = 0
            ) THEN RAISE EXCEPTION 'verified bank evidence required'; END IF;
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER service_order_immutable BEFORE INSERT OR UPDATE ON adora.service_orders
          FOR EACH ROW EXECUTE FUNCTION adora.guard_service_order();

        CREATE FUNCTION adora.guard_service_bank_transfer() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'bank transfer evidence is immutable'; END IF;
          IF (to_jsonb(NEW) - 'order_id' - 'disposition' - 'conflict_count'
               - 'last_conflict_sha256' - 'last_conflict_at' - 'receipt_pdf' - 'receipt_sha256')
             IS DISTINCT FROM
             (to_jsonb(OLD) - 'order_id' - 'disposition' - 'conflict_count'
               - 'last_conflict_sha256' - 'last_conflict_at' - 'receipt_pdf' - 'receipt_sha256')
             OR (OLD.order_id IS NOT NULL AND NEW.order_id IS DISTINCT FROM OLD.order_id)
             OR (OLD.disposition = 'confirmed' AND NEW.disposition <> 'confirmed')
             OR NEW.conflict_count < OLD.conflict_count
          THEN RAISE EXCEPTION 'bank transfer evidence is immutable'; END IF;
          IF (NEW.receipt_pdf, NEW.receipt_sha256)
             IS DISTINCT FROM (OLD.receipt_pdf, OLD.receipt_sha256) THEN
            IF OLD.receipt_pdf IS NOT NULL OR NEW.disposition <> 'confirmed'
               OR NEW.receipt_pdf IS NULL OR NEW.receipt_sha256 IS NULL
               OR length(NEW.receipt_pdf) > 2097152
               OR encode(sha256(NEW.receipt_pdf), 'hex') <> NEW.receipt_sha256
            THEN RAISE EXCEPTION 'invalid write-once receipt'; END IF;
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER service_bank_transfer_immutable
          BEFORE UPDATE OR DELETE ON adora.service_bank_transfers
          FOR EACH ROW EXECUTE FUNCTION adora.guard_service_bank_transfer();

        ALTER FUNCTION adora.guard_order_journey() RENAME TO guard_order_journey_before_sepay;
        DROP TRIGGER order_journey_immutable ON adora.service_order_journeys;
        CREATE FUNCTION adora.guard_order_journey() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE o adora.service_orders;
        BEGIN
          IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'order journey snapshot is immutable'; END IF;
          SELECT * INTO o FROM adora.service_orders WHERE id = NEW.order_id;
          IF o.id IS NULL OR o.journey_id <> NEW.journey_id
             OR o.journey_revision <> NEW.journey_revision THEN
            RAISE EXCEPTION 'order journey snapshot mismatch';
          END IF;
          IF TG_OP = 'INSERT' THEN
            IF NEW.pdf_bytes IS NOT NULL OR NEW.pdf_sha256 IS NOT NULL
               OR NEW.renderer_version IS NOT NULL THEN
              RAISE EXCEPTION 'document must be generated after payment';
            END IF;
          ELSE
            IF (to_jsonb(NEW) - 'pdf_bytes' - 'pdf_sha256' - 'renderer_version') IS DISTINCT FROM
               (to_jsonb(OLD) - 'pdf_bytes' - 'pdf_sha256' - 'renderer_version')
               OR OLD.pdf_bytes IS NOT NULL OR NEW.pdf_bytes IS NULL OR NEW.pdf_sha256 IS NULL
               OR NOT ((o.status = 'paid_demo' AND NEW.renderer_version
                        IS NOT DISTINCT FROM 'demo05-chromium-v1')
                       OR (o.status = 'paid' AND NEW.renderer_version
                           IS NOT DISTINCT FROM 'adora-unicode-v1'))
               OR length(NEW.pdf_bytes) > 2097152
               OR encode(sha256(NEW.pdf_bytes), 'hex') <> NEW.pdf_sha256 THEN
              RAISE EXCEPTION 'invalid write-once travel document';
            END IF;
          END IF;
          RETURN NEW;
        END $$;
        CREATE TRIGGER order_journey_immutable BEFORE INSERT OR UPDATE OR DELETE
          ON adora.service_order_journeys FOR EACH ROW EXECUTE FUNCTION adora.guard_order_journey();

        UPDATE adora.admin_roles
          SET permissions = permissions || '["payments.reconcile"]'::jsonb
          WHERE code = 'super_admin' AND NOT permissions ? 'payments.reconcile';
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM adora.service_bank_transfers)
             OR EXISTS (SELECT 1 FROM adora.service_orders WHERE payment_mode = 'sepay_demo') THEN
            RAISE EXCEPTION 'Refusing to downgrade a populated SePay ledger';
          END IF;
        END $$;
        UPDATE adora.admin_roles SET permissions = permissions - 'payments.reconcile';
        DROP TRIGGER order_journey_immutable ON adora.service_order_journeys;
        DROP FUNCTION adora.guard_order_journey();
        ALTER FUNCTION adora.guard_order_journey_before_sepay() RENAME TO guard_order_journey;
        CREATE TRIGGER order_journey_immutable BEFORE INSERT OR UPDATE OR DELETE
          ON adora.service_order_journeys FOR EACH ROW EXECUTE FUNCTION adora.guard_order_journey();
        DROP TRIGGER service_order_immutable ON adora.service_orders;
        DROP FUNCTION adora.guard_service_order();
        ALTER FUNCTION adora.guard_service_order_before_sepay() RENAME TO guard_service_order;
        CREATE TRIGGER service_order_immutable BEFORE UPDATE ON adora.service_orders
          FOR EACH ROW EXECUTE FUNCTION adora.guard_service_order();
        DROP TABLE adora.service_bank_transfers;
        DROP FUNCTION adora.guard_service_bank_transfer();
        ALTER TABLE adora.service_orders
          DROP CONSTRAINT ck_service_order_payment_terms,
          DROP CONSTRAINT ck_service_order_status,
          DROP COLUMN payment_mode, DROP COLUMN grand_total, DROP COLUMN charge_amount,
          DROP COLUMN received_amount, DROP COLUMN payment_reference, DROP COLUMN payment_terms,
          DROP COLUMN payment_expires_at, DROP COLUMN pricing_snapshot,
          ADD CONSTRAINT ck_service_order_status CHECK (
            status IN ('pending_payment','cancelled','paid_demo')
          );
    """)
