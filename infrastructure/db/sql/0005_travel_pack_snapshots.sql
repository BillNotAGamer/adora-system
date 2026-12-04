-- Order-bound reference snapshots and write-once local demo document cache.
CREATE TABLE adora.service_order_journeys (
 order_id uuid PRIMARY KEY REFERENCES adora.service_orders(id) ON DELETE RESTRICT,
 journey_id uuid NOT NULL REFERENCES adora.atelier_sessions(id) ON DELETE RESTRICT,
 journey_revision integer NOT NULL,
 snapshot jsonb NOT NULL,
 snapshot_sha256 text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 pdf_bytes bytea,
 pdf_sha256 text,
 renderer_version text,
 CONSTRAINT ck_order_journey_revision CHECK(journey_revision>0),
 CONSTRAINT ck_order_journey_snapshot CHECK(jsonb_typeof(snapshot)='object'),
 CONSTRAINT ck_order_journey_hash CHECK(length(snapshot_sha256)=64)
);
CREATE FUNCTION adora.guard_order_journey() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE o adora.service_orders;
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'order journey snapshot is immutable'; END IF;
 SELECT * INTO o FROM adora.service_orders WHERE id=NEW.order_id;
 IF o.id IS NULL OR o.journey_id<>NEW.journey_id OR o.journey_revision<>NEW.journey_revision THEN
  RAISE EXCEPTION 'order journey snapshot mismatch';
 END IF;
 IF TG_OP='INSERT' THEN
  IF NEW.pdf_bytes IS NOT NULL OR NEW.pdf_sha256 IS NOT NULL OR NEW.renderer_version IS NOT NULL THEN
   RAISE EXCEPTION 'document must be generated after successful simulation';
  END IF;
 ELSE
  IF (to_jsonb(NEW)-'pdf_bytes'-'pdf_sha256'-'renderer_version') IS DISTINCT FROM
     (to_jsonb(OLD)-'pdf_bytes'-'pdf_sha256'-'renderer_version') OR OLD.pdf_bytes IS NOT NULL
     OR o.status<>'paid_demo' OR NEW.pdf_bytes IS NULL OR NEW.pdf_sha256 IS NULL
     OR NEW.renderer_version IS DISTINCT FROM 'demo05-chromium-v1'
     OR length(NEW.pdf_bytes)>2097152
     OR encode(sha256(NEW.pdf_bytes),'hex')<>NEW.pdf_sha256 THEN
   RAISE EXCEPTION 'invalid write-once travel document';
  END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER order_journey_immutable BEFORE INSERT OR UPDATE OR DELETE ON adora.service_order_journeys FOR EACH ROW EXECUTE FUNCTION adora.guard_order_journey();
