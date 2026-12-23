-- ADORA V2.1-03: Survey-Driven Intelligent Travel Discovery & Durable Gemini Operational Accounting
-- Additive migration on top of 0010_cloud_media_assets (53 -> 55 tables).

CREATE TABLE IF NOT EXISTS adora.discovery_surveys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES adora.users(id) ON DELETE RESTRICT,
    guest_token_hash TEXT UNIQUE,
    status TEXT NOT NULL DEFAULT 'in_progress'::text,
    stage TEXT NOT NULL DEFAULT 'emotional'::text,
    emotional_answers JSONB NOT NULL DEFAULT '{}'::jsonb,
    destination_preferences JSONB NOT NULL DEFAULT '{}'::jsonb,
    travel_profile JSONB NOT NULL DEFAULT '{}'::jsonb,
    ai_interpreted_profile JSONB NOT NULL DEFAULT '{}'::jsonb,
    recommendation_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    selected_destination_id TEXT,
    selected_destination_cluster TEXT,
    selected_activity_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    confirmed_selections_at TIMESTAMPTZ,
    composed_conversation_id UUID REFERENCES adora.atelier_sessions(id) ON DELETE SET NULL,
    saved_journey_id UUID REFERENCES adora.itineraries(id) ON DELETE SET NULL,
    commercial_selection JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT ck_discovery_survey_owner CHECK (
        (user_id IS NOT NULL AND guest_token_hash IS NULL) OR
        (user_id IS NULL AND guest_token_hash IS NOT NULL AND guest_token_hash ~ '^[a-f0-9]{64}$')
    ),
    CONSTRAINT ck_discovery_survey_status CHECK (
        status IN ('in_progress', 'completed', 'destination_selected', 'composed', 'archived')
    ),
    CONSTRAINT ck_discovery_survey_stage CHECK (
        stage IN ('emotional', 'preferences', 'profile', 'recommendations', 'activities', 'composed')
    ),
    CONSTRAINT ck_discovery_survey_cluster CHECK (
        selected_destination_cluster IS NULL OR
        selected_destination_cluster IN ('hanoi', 'dalat', 'danang-hoian', 'discovery-only')
    ),
    CONSTRAINT ck_discovery_survey_jsonb_objects CHECK (
        jsonb_typeof(emotional_answers) = 'object' AND
        jsonb_typeof(destination_preferences) = 'object' AND
        jsonb_typeof(travel_profile) = 'object' AND
        jsonb_typeof(ai_interpreted_profile) = 'object' AND
        jsonb_typeof(recommendation_snapshot) = 'object' AND
        jsonb_typeof(commercial_selection) = 'object' AND
        jsonb_typeof(selected_activity_ids) = 'array'
    ),
    CONSTRAINT ck_discovery_survey_composed_confirmed CHECK (
        status <> 'composed' OR confirmed_selections_at IS NOT NULL
    ),
    CONSTRAINT ck_discovery_survey_expiry CHECK (expires_at > created_at)
);

CREATE INDEX IF NOT EXISTS ix_discovery_surveys_user_updated
    ON adora.discovery_surveys (user_id, updated_at);
CREATE INDEX IF NOT EXISTS ix_discovery_surveys_status_updated
    ON adora.discovery_surveys (status, updated_at);

CREATE TABLE IF NOT EXISTS adora.ai_operational_usage (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reservation_key TEXT NOT NULL UNIQUE,
    profile_mode TEXT NOT NULL DEFAULT 'operational'::text,
    actor_key TEXT NOT NULL,
    operation TEXT NOT NULL,
    model_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'reserved'::text,
    reserved_input_tokens INTEGER NOT NULL DEFAULT 0,
    reserved_output_tokens INTEGER NOT NULL DEFAULT 0,
    reserved_cost_microusd BIGINT NOT NULL DEFAULT 0,
    actual_input_tokens INTEGER,
    actual_output_tokens INTEGER,
    actual_cost_microusd BIGINT,
    http_status INTEGER,
    latency_ms INTEGER,
    error_code TEXT,
    usage_day_vn TEXT NOT NULL,
    usage_month_vn TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    CONSTRAINT ck_ai_op_usage_profile_mode CHECK (
        profile_mode IN ('operational', 'bounded_verification')
    ),
    CONSTRAINT ck_ai_op_usage_operation CHECK (
        operation IN ('concierge_turn', 'survey_normalize')
    ),
    CONSTRAINT ck_ai_op_usage_status CHECK (
        status IN (
            'reserved',
            'completed',
            'cancelled_measured',
            'failed_measured',
            'failed_unknown',
            'released_pre_transport'
        )
    ),
    CONSTRAINT ck_ai_op_usage_nonnegative CHECK (
        reserved_input_tokens >= 0 AND
        reserved_output_tokens >= 0 AND
        reserved_cost_microusd >= 0 AND
        (actual_input_tokens IS NULL OR actual_input_tokens >= 0) AND
        (actual_output_tokens IS NULL OR actual_output_tokens >= 0) AND
        (actual_cost_microusd IS NULL OR actual_cost_microusd >= 0) AND
        (latency_ms IS NULL OR latency_ms >= 0)
    ),
    CONSTRAINT ck_ai_op_usage_day_month CHECK (
        usage_day_vn ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' AND
        usage_month_vn ~ '^[0-9]{4}-[0-9]{2}$'
    )
);

CREATE INDEX IF NOT EXISTS ix_ai_op_usage_day_profile
    ON adora.ai_operational_usage (usage_day_vn, profile_mode);
CREATE INDEX IF NOT EXISTS ix_ai_op_usage_month_profile
    ON adora.ai_operational_usage (usage_month_vn, profile_mode);
CREATE INDEX IF NOT EXISTS ix_ai_op_usage_actor_created
    ON adora.ai_operational_usage (actor_key, created_at);
