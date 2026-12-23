-- ADORA V2.1-01C: Additive Campaign Governance & 8-Request Ceiling on Email Live Quota Ledger
-- Strictly additive migration following 0008_transactional_email.
-- Never modifies historical migrations 0001..0008.

ALTER TABLE adora.email_live_quota_ledger
    ADD COLUMN campaign_id VARCHAR(80) NULL,
    ADD COLUMN authorized_recipient_hash VARCHAR(64) NULL,
    ADD COLUMN authorized_at TIMESTAMPTZ NULL,
    ADD COLUMN expires_at TIMESTAMPTZ NULL,
    ADD COLUMN closed_at TIMESTAMPTZ NULL;

ALTER TABLE adora.email_live_quota_ledger
    ADD CONSTRAINT ck_email_live_quota_ceiling CHECK (
        max_requests <= 8 AND live_requests_used <= max_requests
    );

ALTER TABLE adora.email_live_quota_ledger
    ADD CONSTRAINT ck_email_live_quota_expiry CHECK (
        expires_at IS NULL OR authorized_at IS NULL OR expires_at > authorized_at
    );
