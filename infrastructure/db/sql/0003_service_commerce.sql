-- ADORA-owned demonstration service only; no payment or supplier inventory.
CREATE TABLE adora.service_orders (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 user_id uuid NOT NULL REFERENCES adora.users(id) ON DELETE RESTRICT,
 journey_id uuid NOT NULL,
 journey_revision integer NOT NULL,
 service_sku text NOT NULL,
 service_snapshot jsonb NOT NULL,
 amount_vnd bigint NOT NULL,
 currency text NOT NULL,
 price_version text NOT NULL,
 configuration_sha256 text NOT NULL,
 status text NOT NULL DEFAULT 'pending_payment',
 quote_id uuid NOT NULL,
 idempotency_key text NOT NULL,
 request_hash text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 CONSTRAINT fk_service_order_journey_owner FOREIGN KEY(journey_id,user_id)
 REFERENCES adora.atelier_sessions(id,user_id) ON DELETE RESTRICT,
 CONSTRAINT uq_service_order_idempotency UNIQUE(user_id,idempotency_key),
 CONSTRAINT uq_service_order_quote UNIQUE(user_id,quote_id),
 CONSTRAINT ck_service_order_amount CHECK(amount_vnd BETWEEN 1 AND 1000000000000),
 CONSTRAINT ck_service_order_currency CHECK(currency='VND'),
 CONSTRAINT ck_service_order_status CHECK(status IN ('pending_payment','cancelled')),
 CONSTRAINT ck_service_order_revision CHECK(journey_revision>0),
 CONSTRAINT ck_service_order_snapshot CHECK(jsonb_typeof(service_snapshot)='object')
);
CREATE INDEX ix_service_order_owner_created ON adora.service_orders(user_id,created_at);
CREATE FUNCTION adora.guard_service_order() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (to_jsonb(NEW) - 'status' - 'updated_at') IS DISTINCT FROM
    (to_jsonb(OLD) - 'status' - 'updated_at') THEN
   RAISE EXCEPTION 'service order snapshot is immutable';
 END IF;
 IF NEW.status IS DISTINCT FROM OLD.status AND
    NOT (OLD.status='pending_payment' AND NEW.status='cancelled') THEN
   RAISE EXCEPTION 'invalid service order transition';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER service_order_immutable BEFORE UPDATE ON adora.service_orders
FOR EACH ROW EXECUTE FUNCTION adora.guard_service_order();
