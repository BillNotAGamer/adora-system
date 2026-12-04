-- Additive V2-03 customer identity lifecycle, action tokens, and personal account preferences.
-- Preserves 0001_adora through 0005_travel_pack intact; safe for existing rows.

ALTER TABLE adora.users
    ADD COLUMN tokens_valid_after TIMESTAMPTZ,
    ADD COLUMN preferred_language TEXT NOT NULL DEFAULT 'vi',
    ADD COLUMN travel_preferences JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN ai_consent_default BOOLEAN NOT NULL DEFAULT FALSE,
    ADD CONSTRAINT ck_users_preferred_language CHECK (preferred_language IN ('vi', 'en')),
    ADD CONSTRAINT ck_users_travel_preferences CHECK (jsonb_typeof(travel_preferences) = 'object');

ALTER TABLE adora.refresh_sessions
    ADD COLUMN client_label TEXT,
    ADD COLUMN last_used_at TIMESTAMPTZ;

CREATE TABLE adora.auth_action_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES adora.users(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    requested_ip_hash TEXT,
    CONSTRAINT ck_auth_action_tokens_purpose CHECK (purpose IN ('email_verification', 'password_reset')),
    CONSTRAINT ck_auth_action_tokens_hash CHECK (length(token_hash) = 64),
    CONSTRAINT ck_auth_action_tokens_expiry CHECK (expires_at > created_at)
);

CREATE INDEX ix_auth_action_tokens_user_active
    ON adora.auth_action_tokens (user_id, purpose, expires_at)
    WHERE consumed_at IS NULL AND revoked_at IS NULL;
