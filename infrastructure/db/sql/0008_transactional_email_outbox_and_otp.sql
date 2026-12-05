-- ADORA V2.1-01: Transactional Email Outbox, Secure OTP Verification & Live Quota Ledger
-- Additive revision 0008_transactional_email (down_revision: 0007_admin_operations).
-- Preserves all historical tables, migrations, orders, and issued documents untouched.

CREATE TABLE adora.email_otp_challenges (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES adora.users(id) ON DELETE CASCADE,
    purpose VARCHAR(40) NOT NULL,
    email_normalized VARCHAR(254) NOT NULL,
    code_digest VARCHAR(64) NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 5,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ NULL,
    superseded_at TIMESTAMPTZ NULL,
    requested_ip_hash VARCHAR(64) NULL,
    CONSTRAINT ck_email_otp_purpose CHECK (purpose IN ('email_verification')),
    CONSTRAINT ck_email_otp_attempts CHECK (attempt_count >= 0 AND max_attempts >= 1 AND max_attempts <= 20),
    CONSTRAINT ck_email_otp_expiry CHECK (expires_at > created_at)
);

CREATE INDEX ix_email_otp_user_purpose_created
    ON adora.email_otp_challenges (user_id, purpose, created_at DESC);

CREATE INDEX ix_email_otp_active_lookup
    ON adora.email_otp_challenges (email_normalized, purpose, created_at DESC)
    WHERE consumed_at IS NULL AND superseded_at IS NULL;

CREATE TABLE adora.email_outbox_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    logical_key VARCHAR(160) NOT NULL UNIQUE,
    category VARCHAR(48) NOT NULL,
    template_code VARCHAR(64) NOT NULL,
    template_version VARCHAR(32) NOT NULL,
    recipient_email_masked VARCHAR(254) NOT NULL,
    recipient_email_hash VARCHAR(64) NOT NULL,
    recipient_name VARCHAR(120) NOT NULL,
    subject VARCHAR(240) NOT NULL,
    encrypted_payload TEXT NULL,
    payload_key_id VARCHAR(32) NOT NULL DEFAULT 'v1',
    attachment_refs JSONB NOT NULL DEFAULT '[]'::jsonb,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    attempt_count INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NULL,
    lease_owner VARCHAR(80) NULL,
    lease_expires_at TIMESTAMPTZ NULL,
    provider_name VARCHAR(32) NULL,
    provider_message_id VARCHAR(240) NULL,
    provider_status_code INTEGER NULL,
    last_error_code VARCHAR(80) NULL,
    last_error_redacted VARCHAR(300) NULL,
    correlation_id UUID NOT NULL DEFAULT gen_random_uuid(),
    user_id UUID NULL REFERENCES adora.users(id) ON DELETE SET NULL,
    order_id UUID NULL REFERENCES adora.service_orders(id) ON DELETE SET NULL,
    otp_challenge_id UUID NULL REFERENCES adora.email_otp_challenges(id) ON DELETE SET NULL,
    action_token_id UUID NULL REFERENCES adora.auth_action_tokens(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    accepted_at TIMESTAMPTZ NULL,
    delivered_at TIMESTAMPTZ NULL,
    failed_at TIMESTAMPTZ NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_email_outbox_category CHECK (
        category IN (
            'account_verification_otp',
            'welcome_verified',
            'password_reset',
            'password_changed',
            'order_confirmation',
            'payment_fulfillment',
            'order_cancellation'
        )
    ),
    CONSTRAINT ck_email_outbox_status CHECK (
        status IN (
            'pending',
            'processing',
            'provider_accepted',
            'delivered',
            'retry_scheduled',
            'failed',
            'uncertain_delivery',
            'expired',
            'cancelled'
        )
    ),
    CONSTRAINT ck_email_outbox_attempts CHECK (attempt_count >= 0 AND max_attempts >= 1 AND max_attempts <= 10)
);

CREATE INDEX ix_email_outbox_claim
    ON adora.email_outbox_messages (status, next_attempt_at ASC, created_at ASC);

CREATE INDEX ix_email_outbox_lease
    ON adora.email_outbox_messages (status, lease_expires_at ASC)
    WHERE status = 'processing';

CREATE INDEX ix_email_outbox_admin_list
    ON adora.email_outbox_messages (created_at DESC, id);

CREATE INDEX ix_email_outbox_cat_status
    ON adora.email_outbox_messages (category, status, created_at DESC);

CREATE INDEX ix_email_outbox_user
    ON adora.email_outbox_messages (user_id, created_at DESC)
    WHERE user_id IS NOT NULL;

CREATE INDEX ix_email_outbox_order
    ON adora.email_outbox_messages (order_id, created_at DESC)
    WHERE order_id IS NOT NULL;

CREATE TABLE adora.email_outbox_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id UUID NOT NULL REFERENCES adora.email_outbox_messages(id) ON DELETE CASCADE,
    event_type VARCHAR(64) NOT NULL,
    status_after VARCHAR(32) NOT NULL,
    attempt_no INTEGER NOT NULL DEFAULT 0,
    provider_name VARCHAR(32) NULL,
    provider_message_id VARCHAR(240) NULL,
    http_status INTEGER NULL,
    error_code VARCHAR(80) NULL,
    detail_redacted VARCHAR(300) NULL,
    actor_user_id UUID NULL REFERENCES adora.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_email_outbox_event_status CHECK (
        status_after IN (
            'pending',
            'processing',
            'provider_accepted',
            'delivered',
            'retry_scheduled',
            'failed',
            'uncertain_delivery',
            'expired',
            'cancelled'
        )
    )
);

CREATE INDEX ix_email_outbox_events_message
    ON adora.email_outbox_events (message_id, created_at ASC);

CREATE TABLE adora.email_live_quota_ledger (
    scope_key VARCHAR(80) PRIMARY KEY,
    live_requests_used INTEGER NOT NULL DEFAULT 0,
    max_requests INTEGER NOT NULL DEFAULT 5,
    live_enabled_since TIMESTAMPTZ NULL,
    last_message_id UUID NULL REFERENCES adora.email_outbox_messages(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_email_live_quota_nonneg CHECK (live_requests_used >= 0 AND max_requests >= 0)
);

-- Additive RBAC permissions for ADORA Email Operations (least-privilege)
UPDATE adora.admin_roles
SET permissions = (
    SELECT jsonb_agg(DISTINCT p ORDER BY p)
    FROM jsonb_array_elements_text(permissions || '["email.read","email.manage","email.retry"]'::jsonb) AS t(p)
),
    updated_at = now()
WHERE code IN ('super_admin', 'operations_manager');

UPDATE adora.admin_roles
SET permissions = (
    SELECT jsonb_agg(DISTINCT p ORDER BY p)
    FROM jsonb_array_elements_text(permissions || '["email.read"]'::jsonb) AS t(p)
),
    updated_at = now()
WHERE code = 'customer_support';
