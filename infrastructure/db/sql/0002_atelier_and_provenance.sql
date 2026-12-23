-- PE-01 additive schema. Generated once from reviewed new mappings, then versioned as SQL.
ALTER TABLE adora.itineraries
 ADD COLUMN traveler_count integer,
 ADD COLUMN budget_tier text,
 ADD COLUMN pace text,
 ADD COLUMN current_revision_no integer NOT NULL DEFAULT 0,
 ADD CONSTRAINT uq_itinerary_owner UNIQUE (id, user_id),
 ADD CONSTRAINT ck_itinerary_travelers CHECK (traveler_count BETWEEN 1 AND 12),
 ADD CONSTRAINT ck_itinerary_tier CHECK (budget_tier IN ('lean','balanced','curated')),
 ADD CONSTRAINT ck_itinerary_pace CHECK (pace IN ('slow','balanced','active')),
 ADD CONSTRAINT ck_itinerary_revision CHECK (current_revision_no >= 0);
ALTER TABLE adora.place_media ADD COLUMN license_code text, ADD COLUMN attribution_text text,
 ADD COLUMN source_url text, ADD COLUMN alt_text_vi text;

CREATE TABLE adora.data_sources (
	source_type TEXT NOT NULL,
	name TEXT NOT NULL,
	base_url TEXT,
	license_code TEXT,
	attribution_text TEXT,
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT ck_data_sources_type CHECK (source_type IN ('official','open_data','partner','editorial','test_only'))
)

;

CREATE TABLE adora.pricing_profiles (
	destination_id UUID NOT NULL,
	budget_tier TEXT NOT NULL,
	version INTEGER NOT NULL,
	nightly_room_vnd BIGINT,
	daily_vehicle_vnd BIGINT,
	daily_food_per_person_vnd BIGINT,
	daily_activity_per_person_vnd BIGINT,
	room_capacity INTEGER DEFAULT 2 NOT NULL,
	vehicle_capacity INTEGER DEFAULT 4 NOT NULL,
	buffer_bps INTEGER DEFAULT 800 NOT NULL,
	effective_from TIMESTAMP WITH TIME ZONE NOT NULL,
	provenance TEXT NOT NULL,
	authenticity_tier TEXT DEFAULT 'illustrative_estimate' NOT NULL,
	disclaimer_vi TEXT NOT NULL,
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_pricing_version UNIQUE (destination_id, budget_tier, version),
	CONSTRAINT ck_pricing_tier CHECK (budget_tier IN ('lean','balanced','curated')),
	CONSTRAINT ck_pricing_version CHECK (version > 0),
	CONSTRAINT ck_pricing_authenticity CHECK (authenticity_tier IN ('illustrative_estimate','simulated_operation')),
	CONSTRAINT ck_pricing_buffer CHECK (buffer_bps BETWEEN 0 AND 10000),
	CONSTRAINT ck_pricing_capacity CHECK (room_capacity BETWEEN 1 AND 12 AND vehicle_capacity BETWEEN 1 AND 12),
	CONSTRAINT ck_pricing_money CHECK (nightly_room_vnd BETWEEN 0 AND 1000000000000000 AND daily_vehicle_vnd BETWEEN 0 AND 1000000000000000 AND daily_food_per_person_vnd BETWEEN 0 AND 1000000000000000 AND daily_activity_per_person_vnd BETWEEN 0 AND 1000000000000000),
	FOREIGN KEY(destination_id) REFERENCES adora.destinations (id) ON DELETE RESTRICT
)

;
CREATE INDEX ix_pricing_destination ON adora.pricing_profiles (destination_id, effective_from);

CREATE TABLE adora.atelier_sessions (
	user_id UUID,
	guest_token_hash TEXT,
	destination_id UUID,
	active_itinerary_id UUID,
	phase TEXT DEFAULT 'invitation' NOT NULL,
	preferences JSONB DEFAULT '{}'::jsonb NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_atelier_session_owner UNIQUE (id, user_id),
	CONSTRAINT fk_atelier_active_owner FOREIGN KEY(active_itinerary_id, user_id) REFERENCES adora.itineraries (id, user_id) ON DELETE RESTRICT,
	CONSTRAINT ck_atelier_owner CHECK ((user_id IS NOT NULL AND guest_token_hash IS NULL) OR (user_id IS NULL AND guest_token_hash IS NOT NULL AND guest_token_hash ~ '^[a-f0-9]{64}$')),
	CONSTRAINT ck_atelier_active_authenticated CHECK (active_itinerary_id IS NULL OR user_id IS NOT NULL),
	CONSTRAINT ck_atelier_phase CHECK (phase IN ('invitation','discovery','interpretation','reveal','refinement')),
	CONSTRAINT ck_atelier_preferences CHECK (jsonb_typeof(preferences) = 'object'),
	CONSTRAINT ck_atelier_expiry CHECK (expires_at > created_at),
	FOREIGN KEY(user_id) REFERENCES adora.users (id) ON DELETE RESTRICT,
	UNIQUE (guest_token_hash),
	FOREIGN KEY(destination_id) REFERENCES adora.destinations (id) ON DELETE RESTRICT
)

;
CREATE INDEX ix_atelier_owner_updated ON adora.atelier_sessions (user_id, updated_at);

CREATE TABLE adora.place_provenance (
	place_id UUID NOT NULL,
	source_id UUID NOT NULL,
	source_external_id TEXT NOT NULL,
	source_url TEXT,
	authenticity_tier TEXT NOT NULL,
	confidence_grade TEXT,
	retrieved_at TIMESTAMP WITH TIME ZONE NOT NULL,
	last_verified_at TIMESTAMP WITH TIME ZONE,
	refresh_after_days INTEGER NOT NULL,
	commercial_status TEXT DEFAULT 'reference_only' NOT NULL,
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_place_provenance_source UNIQUE (place_id, source_id, source_external_id),
	CONSTRAINT ck_place_provenance_tier CHECK (authenticity_tier IN ('verified_fact','source_backed_stale_risk','curated_editorial','illustrative_estimate','simulated_operation','unverified_unknown')),
	CONSTRAINT ck_provenance_confidence CHECK (confidence_grade IN ('A','B','C')),
	CONSTRAINT ck_provenance_refresh CHECK (refresh_after_days > 0),
	CONSTRAINT ck_provenance_commercial CHECK (commercial_status IN ('reference_only','editorial_estimate','live_partner_future')),
	FOREIGN KEY(place_id) REFERENCES adora.places (id) ON DELETE RESTRICT,
	FOREIGN KEY(source_id) REFERENCES adora.data_sources (id) ON DELETE RESTRICT
)

;
CREATE INDEX ix_place_provenance_place ON adora.place_provenance (place_id);

CREATE TABLE adora.atelier_messages (
	session_id UUID NOT NULL,
	seq_no INTEGER NOT NULL,
	role TEXT NOT NULL,
	content TEXT NOT NULL,
	provenance TEXT NOT NULL,
	request_key TEXT,
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_atelier_message_seq UNIQUE (session_id, seq_no),
	CONSTRAINT uq_atelier_message_request UNIQUE (session_id, request_key),
	CONSTRAINT ck_atelier_seq CHECK (seq_no >= 1),
	CONSTRAINT ck_atelier_message_role CHECK (role IN ('user','assistant','system')),
	CONSTRAINT ck_atelier_message_length CHECK (length(content) BETWEEN 1 AND 10000),
	CONSTRAINT ck_atelier_message_provenance CHECK (provenance IN ('user_input','deterministic','model_suggestion','fallback')),
	FOREIGN KEY(session_id) REFERENCES adora.atelier_sessions (id) ON DELETE CASCADE
)

;

CREATE TABLE adora.itinerary_revisions (
	session_id UUID NOT NULL,
	itinerary_id UUID,
	owner_user_id UUID,
	revision_no INTEGER NOT NULL,
	trigger_kind TEXT NOT NULL,
	snapshot JSONB NOT NULL,
	id UUID DEFAULT gen_random_uuid() NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_atelier_revision UNIQUE (session_id, revision_no),
	CONSTRAINT fk_revision_session_owner FOREIGN KEY(session_id, owner_user_id) REFERENCES adora.atelier_sessions (id, user_id) ON DELETE RESTRICT,
	CONSTRAINT fk_revision_itinerary_owner FOREIGN KEY(itinerary_id, owner_user_id) REFERENCES adora.itineraries (id, user_id) ON DELETE RESTRICT,
	CONSTRAINT ck_revision_binding CHECK ((itinerary_id IS NULL AND owner_user_id IS NULL) OR (itinerary_id IS NOT NULL AND owner_user_id IS NOT NULL)),
	CONSTRAINT ck_revision_number CHECK (revision_no > 0),
	CONSTRAINT ck_revision_trigger CHECK (trigger_kind IN ('initial','refinement','reprice','manual')),
	CONSTRAINT ck_revision_snapshot CHECK (jsonb_typeof(snapshot) = 'object'),
	FOREIGN KEY(session_id) REFERENCES adora.atelier_sessions (id) ON DELETE RESTRICT
)

;
CREATE INDEX ix_revision_itinerary ON adora.itinerary_revisions (itinerary_id, revision_no);

ALTER TABLE adora.ai_generation_logs ADD COLUMN session_id uuid, ADD COLUMN prompt_version text,
 ADD COLUMN input_tokens integer, ADD COLUMN output_tokens integer,
 ADD COLUMN estimated_cost_usd_micros bigint,
 ADD CONSTRAINT fk_ai_session_owner FOREIGN KEY (session_id,user_id)
 REFERENCES adora.atelier_sessions(id,user_id) ON DELETE RESTRICT,
 ADD CONSTRAINT ck_ai_usage CHECK (input_tokens >= 0 AND output_tokens >= 0 AND estimated_cost_usd_micros >= 0);
CREATE FUNCTION adora.reject_versioned_mutation() RETURNS trigger
 LANGUAGE plpgsql SET search_path = pg_catalog AS $$
 BEGIN
 RAISE EXCEPTION USING ERRCODE = '55000', MESSAGE = 'Versioned records are append-only';
 END
 $$;
CREATE TRIGGER immutable_itinerary_revision BEFORE UPDATE OR DELETE ON adora.itinerary_revisions
 FOR EACH ROW EXECUTE FUNCTION adora.reject_versioned_mutation();
CREATE TRIGGER immutable_pricing_profile BEFORE UPDATE OR DELETE ON adora.pricing_profiles
 FOR EACH ROW EXECUTE FUNCTION adora.reject_versioned_mutation();
