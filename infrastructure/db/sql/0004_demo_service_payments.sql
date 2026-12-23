-- Isolated synthetic transactions only. Canonical 0003 remains immutable.
CREATE TABLE adora.service_payment_attempts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 order_id uuid NOT NULL REFERENCES adora.service_orders(id) ON DELETE RESTRICT,
 user_id uuid NOT NULL REFERENCES adora.users(id) ON DELETE RESTRICT,
 mode text NOT NULL CONSTRAINT ck_service_sim_mode CHECK(mode='isolated-demo-payment-v1'),
 amount_vnd bigint NOT NULL CONSTRAINT ck_service_sim_amount CHECK(amount_vnd BETWEEN 1 AND 1000000000000),
 currency text NOT NULL CONSTRAINT ck_service_sim_currency CHECK(currency='VND'),
 outcome text NOT NULL CONSTRAINT ck_service_sim_outcome CHECK(outcome IN ('success','declined','cancelled','timeout')),
 status text NOT NULL DEFAULT 'pending' CONSTRAINT ck_service_sim_status CHECK(status IN ('pending','succeeded_demo','declined','cancelled','timeout','expired')),
 idempotency_key text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 expires_at timestamptz NOT NULL,
 completed_at timestamptz,
 CONSTRAINT uq_service_payment_key UNIQUE(user_id,idempotency_key)
);
CREATE UNIQUE INDEX uq_service_payment_pending ON adora.service_payment_attempts(order_id) WHERE status='pending';
CREATE UNIQUE INDEX uq_service_payment_success ON adora.service_payment_attempts(order_id) WHERE status='succeeded_demo';
CREATE TABLE adora.service_payment_events (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 attempt_id uuid NOT NULL UNIQUE REFERENCES adora.service_payment_attempts(id) ON DELETE RESTRICT,
 order_id uuid NOT NULL REFERENCES adora.service_orders(id) ON DELETE RESTRICT,
 status text NOT NULL CONSTRAINT ck_service_event_status CHECK(status IN ('succeeded_demo','declined','cancelled','timeout','expired')),
 mode text NOT NULL CONSTRAINT ck_service_event_mode CHECK(mode='isolated-demo-payment-v1'),
 fingerprint text NOT NULL UNIQUE CONSTRAINT ck_service_event_fingerprint CHECK(length(fingerprint)=64),
 snapshot jsonb NOT NULL CONSTRAINT ck_service_event_snapshot CHECK(jsonb_typeof(snapshot)='object'),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE FUNCTION adora.guard_service_payment_attempt() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE o adora.service_orders; e adora.service_payment_events;
BEGIN
 SELECT * INTO o FROM adora.service_orders WHERE id=NEW.order_id FOR UPDATE;
 IF o.id IS NULL OR o.user_id<>NEW.user_id OR o.amount_vnd<>NEW.amount_vnd OR o.currency<>NEW.currency THEN
  RAISE EXCEPTION 'simulation order snapshot mismatch';
 END IF;
 IF TG_OP='INSERT' THEN
  IF NEW.status<>'pending' OR NEW.completed_at IS NOT NULL OR o.status<>'pending_payment' THEN
   RAISE EXCEPTION 'simulation must start pending on eligible order';
  END IF;
 ELSE
  IF (to_jsonb(NEW)-'status'-'completed_at') IS DISTINCT FROM (to_jsonb(OLD)-'status'-'completed_at') OR OLD.status<>'pending' OR NEW.status='pending' OR NEW.completed_at IS NULL THEN
   RAISE EXCEPTION 'simulation terminal or immutable';
  END IF;
  SELECT * INTO e FROM adora.service_payment_events WHERE attempt_id=NEW.id;
  IF e.id IS NULL OR e.status<>NEW.status OR e.order_id<>NEW.order_id THEN
   RAISE EXCEPTION 'simulation event required';
  END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER service_payment_attempt_guard BEFORE INSERT OR UPDATE ON adora.service_payment_attempts FOR EACH ROW EXECUTE FUNCTION adora.guard_service_payment_attempt();
CREATE FUNCTION adora.guard_service_payment_event() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE a adora.service_payment_attempts; o adora.service_orders;
BEGIN
 IF TG_OP<>'INSERT' THEN RAISE EXCEPTION 'simulation events are append-only'; END IF;
 SELECT * INTO a FROM adora.service_payment_attempts WHERE id=NEW.attempt_id;
 SELECT * INTO o FROM adora.service_orders WHERE id=NEW.order_id FOR UPDATE;
 IF a.id IS NULL OR o.id IS NULL OR a.order_id<>o.id OR a.status<>'pending' OR o.status<>'pending_payment'
 OR NEW.snapshot->>'owner_id' IS DISTINCT FROM a.user_id::text
 OR NEW.snapshot->>'attempt_id' IS DISTINCT FROM a.id::text
 OR NEW.snapshot->>'order_id' IS DISTINCT FROM o.id::text
 OR NEW.snapshot->>'amount_vnd' IS DISTINCT FROM o.amount_vnd::text
 OR NEW.snapshot->>'currency' IS DISTINCT FROM o.currency
 OR NEW.snapshot->>'mode' IS DISTINCT FROM NEW.mode
 OR NEW.snapshot->>'status' IS DISTINCT FROM NEW.status
 OR (NEW.status<>'expired' AND NEW.status<>CASE a.outcome WHEN 'success' THEN 'succeeded_demo' ELSE a.outcome END)
 OR (NEW.status='expired' AND a.expires_at>now())
 OR (NEW.status<>'expired' AND a.expires_at<=now()) THEN
  RAISE EXCEPTION 'invalid synthetic event';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER service_payment_event_guard BEFORE INSERT OR UPDATE OR DELETE ON adora.service_payment_events FOR EACH ROW EXECUTE FUNCTION adora.guard_service_payment_event();
ALTER TABLE adora.service_orders DROP CONSTRAINT ck_service_order_status;
ALTER TABLE adora.service_orders ADD CONSTRAINT ck_service_order_status CHECK(status IN ('pending_payment','cancelled','paid_demo'));
CREATE OR REPLACE FUNCTION adora.guard_service_order() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (to_jsonb(NEW)-'status'-'updated_at') IS DISTINCT FROM (to_jsonb(OLD)-'status'-'updated_at') THEN RAISE EXCEPTION 'service order snapshot is immutable'; END IF;
 IF NEW.status IS DISTINCT FROM OLD.status THEN
  IF OLD.status<>'pending_payment' OR NEW.status NOT IN ('cancelled','paid_demo') THEN RAISE EXCEPTION 'invalid service order transition'; END IF;
  IF NEW.status='paid_demo' AND NOT EXISTS (
   SELECT 1 FROM adora.service_payment_attempts a JOIN adora.service_payment_events e ON e.attempt_id=a.id
   WHERE a.order_id=NEW.id AND a.user_id=NEW.user_id AND a.amount_vnd=NEW.amount_vnd AND a.currency=NEW.currency
   AND a.status='succeeded_demo' AND e.status='succeeded_demo' AND e.order_id=NEW.id
  ) THEN RAISE EXCEPTION 'successful synthetic evidence required'; END IF;
 END IF;
 RETURN NEW;
END $$;
