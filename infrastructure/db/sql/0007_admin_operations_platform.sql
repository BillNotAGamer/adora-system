-- Additive V2-04 Administration & Operations Platform schema.
-- Preserves 0001_adora through 0006_customer_account_lifecycle completely intact.

ALTER TABLE adora.refresh_sessions
    ADD COLUMN session_scope TEXT NOT NULL DEFAULT 'customer',
    ADD CONSTRAINT ck_refresh_sessions_scope CHECK (session_scope IN ('customer', 'admin'));

CREATE TABLE adora.admin_roles (
    code TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    description TEXT NOT NULL,
    is_system BOOLEAN NOT NULL DEFAULT TRUE,
    permissions JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_admin_roles_code CHECK (code ~ '^[a-z][a-z0-9_]{2,40}$'),
    CONSTRAINT ck_admin_roles_permissions CHECK (jsonb_typeof(permissions) = 'array')
);

CREATE TABLE adora.staff_role_assignments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES adora.users(id) ON DELETE CASCADE,
    role_code TEXT NOT NULL REFERENCES adora.admin_roles(code) ON DELETE RESTRICT,
    assigned_by UUID REFERENCES adora.users(id) ON DELETE SET NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at TIMESTAMPTZ,
    reason TEXT NOT NULL DEFAULT 'bootstrap',
    CONSTRAINT ck_staff_role_reason CHECK (length(btrim(reason)) BETWEEN 1 AND 300)
);

CREATE UNIQUE INDEX uq_staff_active_role
    ON adora.staff_role_assignments (user_id, role_code)
    WHERE revoked_at IS NULL;

CREATE INDEX ix_staff_role_user_active
    ON adora.staff_role_assignments (user_id)
    WHERE revoked_at IS NULL;

CREATE TABLE adora.cms_catalog_publications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    version_no INTEGER NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'published',
    published_by UUID NOT NULL REFERENCES adora.users(id) ON DELETE RESTRICT,
    published_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    rollback_from_version INTEGER,
    change_summary TEXT NOT NULL,
    snapshot_sha256 TEXT NOT NULL,
    entry_count INTEGER NOT NULL DEFAULT 0,
    snapshot_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT ck_cms_pub_version CHECK (version_no > 0),
    CONSTRAINT ck_cms_pub_status CHECK (status IN ('published', 'superseded')),
    CONSTRAINT ck_cms_pub_hash CHECK (length(snapshot_sha256) = 64),
    CONSTRAINT ck_cms_pub_payload CHECK (jsonb_typeof(snapshot_payload) = 'object')
);

CREATE UNIQUE INDEX uq_cms_single_published
    ON adora.cms_catalog_publications (status)
    WHERE status = 'published';

CREATE TABLE adora.cms_editorial_entries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_entry_id TEXT NOT NULL,
    entity_scope TEXT NOT NULL DEFAULT 'discovery_entry',
    revision_no INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'draft',
    display_name TEXT NOT NULL,
    editorial_summary TEXT NOT NULL,
    tagline TEXT,
    story TEXT,
    exploration_style TEXT,
    intent_tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    editorial_weight INTEGER NOT NULL DEFAULT 0,
    planning_eligible_override BOOLEAN,
    province_code TEXT,
    reference_kind TEXT NOT NULL DEFAULT 'attraction',
    source_provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
    author_id UUID NOT NULL REFERENCES adora.users(id) ON DELETE RESTRICT,
    reviewer_id UUID REFERENCES adora.users(id) ON DELETE SET NULL,
    review_notes TEXT,
    publication_id UUID REFERENCES adora.cms_catalog_publications(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_cms_editorial_source_rev UNIQUE (source_entry_id, revision_no),
    CONSTRAINT ck_cms_editorial_scope CHECK (entity_scope IN ('discovery_entry', 'pilot_cluster', 'poi')),
    CONSTRAINT ck_cms_editorial_rev CHECK (revision_no > 0),
    CONSTRAINT ck_cms_editorial_status CHECK (
        status IN ('draft', 'in_review', 'approved', 'published', 'rejected', 'archived', 'superseded')
    ),
    CONSTRAINT ck_cms_editorial_ref_kind CHECK (reference_kind IN ('attraction', 'settlement', 'cluster')),
    CONSTRAINT ck_cms_editorial_intents CHECK (jsonb_typeof(intent_tags) = 'array'),
    CONSTRAINT ck_cms_editorial_provenance CHECK (jsonb_typeof(source_provenance) = 'object'),
    CONSTRAINT ck_cms_editorial_weight CHECK (editorial_weight BETWEEN -100 AND 100)
);

CREATE INDEX ix_cms_editorial_status_updated
    ON adora.cms_editorial_entries (status, updated_at);

CREATE TABLE adora.cms_media_assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    target_slug TEXT NOT NULL,
    target_entry_id TEXT,
    storage_rel_path TEXT NOT NULL UNIQUE,
    mime_type TEXT NOT NULL,
    byte_size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    alt_text TEXT NOT NULL,
    caption TEXT NOT NULL,
    display_order INTEGER NOT NULL DEFAULT 0,
    source_creator TEXT NOT NULL,
    rights_holder TEXT,
    license_code TEXT NOT NULL,
    attribution_text TEXT NOT NULL,
    allowed_scope TEXT NOT NULL DEFAULT 'internal_only',
    expires_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'draft',
    uploaded_by UUID NOT NULL REFERENCES adora.users(id) ON DELETE RESTRICT,
    reviewed_by UUID REFERENCES adora.users(id) ON DELETE SET NULL,
    review_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_cms_media_mime CHECK (mime_type IN ('image/webp', 'image/jpeg', 'image/png')),
    CONSTRAINT ck_cms_media_bytes CHECK (byte_size > 0 AND byte_size <= 5242880),
    CONSTRAINT ck_cms_media_sha CHECK (length(sha256) = 64),
    CONSTRAINT ck_cms_media_scope CHECK (allowed_scope IN ('internal_only', 'customer_presentation', 'restricted')),
    CONSTRAINT ck_cms_media_status CHECK (status IN ('draft', 'in_review', 'approved', 'published', 'rejected', 'archived'))
);

CREATE INDEX ix_cms_media_slug_status
    ON adora.cms_media_assets (target_slug, status, display_order);

CREATE TABLE adora.cms_source_governance (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_key TEXT NOT NULL UNIQUE,
    source_name TEXT NOT NULL,
    source_url TEXT,
    snapshot_version TEXT NOT NULL,
    license_code TEXT NOT NULL,
    attribution_text TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'under_review',
    allow_internal_processing BOOLEAN NOT NULL DEFAULT TRUE,
    allow_customer_presentation BOOLEAN NOT NULL DEFAULT FALSE,
    allow_public_redistribution BOOLEAN NOT NULL DEFAULT FALSE,
    allow_external_ai_transmission BOOLEAN NOT NULL DEFAULT FALSE,
    field_provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
    review_notes TEXT,
    reviewed_by UUID REFERENCES adora.users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_cms_source_verif CHECK (verification_status IN ('verified', 'under_review', 'restricted', 'unknown')),
    CONSTRAINT ck_cms_source_prov CHECK (jsonb_typeof(field_provenance) = 'object')
);

CREATE TABLE adora.cms_transport_templates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    template_key TEXT NOT NULL,
    revision_no INTEGER NOT NULL DEFAULT 1,
    origin_code TEXT NOT NULL,
    destination_cluster TEXT NOT NULL,
    mode TEXT NOT NULL,
    carrier_name TEXT NOT NULL,
    hub_origin TEXT NOT NULL,
    hub_destination TEXT NOT NULL,
    city_pickup_note TEXT,
    estimated_minutes INTEGER NOT NULL,
    door_to_door_minutes INTEGER NOT NULL,
    illustrative_fare_vnd BIGINT NOT NULL,
    transfer_minutes INTEGER NOT NULL DEFAULT 30,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    status TEXT NOT NULL DEFAULT 'draft',
    author_id UUID NOT NULL REFERENCES adora.users(id) ON DELETE RESTRICT,
    reviewer_id UUID REFERENCES adora.users(id) ON DELETE SET NULL,
    review_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_cms_transport_key_rev UNIQUE (template_key, revision_no),
    CONSTRAINT ck_cms_transport_rev CHECK (revision_no > 0),
    CONSTRAINT ck_cms_transport_origin CHECK (origin_code IN ('SGN', 'HAN', 'DAD')),
    CONSTRAINT ck_cms_transport_cluster CHECK (destination_cluster IN ('hanoi', 'dalat', 'danang-hoian')),
    CONSTRAINT ck_cms_transport_mode CHECK (mode IN ('flight', 'coach', 'local')),
    CONSTRAINT ck_cms_transport_minutes CHECK (estimated_minutes > 0 AND door_to_door_minutes >= estimated_minutes AND transfer_minutes >= 0),
    CONSTRAINT ck_cms_transport_fare CHECK (illustrative_fare_vnd >= 0 AND illustrative_fare_vnd <= 100000000),
    CONSTRAINT ck_cms_transport_status CHECK (status IN ('draft', 'in_review', 'approved', 'published', 'rejected', 'archived'))
);

CREATE TABLE adora.cms_accommodation_areas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    area_key TEXT NOT NULL,
    revision_no INTEGER NOT NULL DEFAULT 1,
    destination_cluster TEXT NOT NULL,
    area_name TEXT NOT NULL,
    editorial_rationale TEXT NOT NULL,
    suitable_intents JSONB NOT NULL DEFAULT '[]'::jsonb,
    mobility_assumptions TEXT NOT NULL,
    geographic_reference TEXT NOT NULL,
    provenance_note TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    author_id UUID NOT NULL REFERENCES adora.users(id) ON DELETE RESTRICT,
    reviewer_id UUID REFERENCES adora.users(id) ON DELETE SET NULL,
    review_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_cms_accom_key_rev UNIQUE (area_key, revision_no),
    CONSTRAINT ck_cms_accom_rev CHECK (revision_no > 0),
    CONSTRAINT ck_cms_accom_cluster CHECK (destination_cluster IN ('hanoi', 'dalat', 'danang-hoian')),
    CONSTRAINT ck_cms_accom_intents CHECK (jsonb_typeof(suitable_intents) = 'array'),
    CONSTRAINT ck_cms_accom_status CHECK (status IN ('draft', 'in_review', 'approved', 'published', 'rejected', 'archived'))
);

CREATE TABLE adora.admin_ai_configs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    version_no INTEGER NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'draft',
    prompt_label TEXT NOT NULL,
    system_prompt_notes TEXT NOT NULL,
    force_fallback_only BOOLEAN NOT NULL DEFAULT FALSE,
    max_calls_cap INTEGER NOT NULL DEFAULT 40,
    max_input_tokens_cap INTEGER NOT NULL DEFAULT 4000,
    max_output_tokens_cap INTEGER NOT NULL DEFAULT 1024,
    author_id UUID NOT NULL REFERENCES adora.users(id) ON DELETE RESTRICT,
    activated_by UUID REFERENCES adora.users(id) ON DELETE SET NULL,
    activated_at TIMESTAMPTZ,
    review_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_ai_cfg_ver CHECK (version_no > 0),
    CONSTRAINT ck_ai_cfg_status CHECK (status IN ('draft', 'active', 'archived')),
    CONSTRAINT ck_ai_cfg_caps CHECK (
        max_calls_cap BETWEEN 1 AND 40 AND
        max_input_tokens_cap BETWEEN 256 AND 4000 AND
        max_output_tokens_cap BETWEEN 128 AND 1024
    )
);

CREATE TABLE adora.admin_ai_telemetry (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_kind TEXT NOT NULL,
    mode TEXT NOT NULL,
    provider_status TEXT NOT NULL,
    model_name TEXT NOT NULL,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    estimated_cost_microusd INTEGER NOT NULL DEFAULT 0,
    fallback_reason TEXT,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_ai_tel_mode CHECK (mode IN ('live-ai', 'fallback', 'offline')),
    CONSTRAINT ck_ai_tel_nonneg CHECK (latency_ms >= 0 AND input_tokens >= 0 AND output_tokens >= 0 AND estimated_cost_microusd >= 0)
);

CREATE INDEX ix_ai_telemetry_occurred
    ON adora.admin_ai_telemetry (occurred_at);

CREATE TABLE adora.admin_service_catalog_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sku TEXT NOT NULL,
    version_no INTEGER NOT NULL DEFAULT 1,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    amount_vnd BIGINT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'VND',
    exclusions TEXT NOT NULL,
    available BOOLEAN NOT NULL DEFAULT TRUE,
    demo_only BOOLEAN NOT NULL DEFAULT TRUE,
    status TEXT NOT NULL DEFAULT 'draft',
    effective_from TIMESTAMPTZ,
    author_id UUID NOT NULL REFERENCES adora.users(id) ON DELETE RESTRICT,
    reviewer_id UUID REFERENCES adora.users(id) ON DELETE SET NULL,
    review_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_admin_service_sku_ver UNIQUE (sku, version_no),
    CONSTRAINT ck_admin_service_ver CHECK (version_no > 0),
    CONSTRAINT ck_admin_service_amount CHECK (amount_vnd BETWEEN 1000 AND 1000000000),
    CONSTRAINT ck_admin_service_currency CHECK (currency = 'VND'),
    CONSTRAINT ck_admin_service_demo CHECK (demo_only = TRUE),
    CONSTRAINT ck_admin_service_status CHECK (status IN ('draft', 'in_review', 'approved', 'published', 'rejected', 'archived'))
);

CREATE TABLE adora.admin_system_settings (
    setting_key TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    value_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    description TEXT NOT NULL,
    updated_by UUID REFERENCES adora.users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_sys_setting_cat CHECK (
        category IN ('editable', 'readonly_deployment', 'sensitive_external', 'security_critical')
    ),
    CONSTRAINT ck_sys_setting_val CHECK (jsonb_typeof(value_json) = 'object')
);

-- Seed canonical least-privilege system roles idempotently
INSERT INTO adora.admin_roles (code, display_name, description, is_system, permissions) VALUES
(
    'super_admin',
    'Super Admin',
    'Toàn quyền quản trị hệ thống, nhân sự, phân quyền và cấu hình an toàn (bảo vệ Super Admin cuối cùng).',
    TRUE,
    '[
      "customers.read","customers.manage","sessions.revoke",
      "staff.read","staff.manage","roles.manage",
      "knowledge.read","knowledge.edit","knowledge.publish",
      "media.manage","sources.manage","transport.manage","accommodation.manage",
      "ai.read","ai.manage","journeys.read","services.manage",
      "orders.read","orders.manage","payments.read",
      "documents.read","documents.download",
      "audit.read","settings.read","settings.manage"
    ]'::jsonb
),
(
    'operations_manager',
    'Operations Manager',
    'Điều hành nội dung, duyệt xuất bản tri thức, quản trị vận hành khách hàng, đơn demo và AI.',
    TRUE,
    '[
      "customers.read","customers.manage","sessions.revoke",
      "staff.read",
      "knowledge.read","knowledge.edit","knowledge.publish",
      "media.manage","sources.manage","transport.manage","accommodation.manage",
      "ai.read","ai.manage","journeys.read","services.manage",
      "orders.read","orders.manage","payments.read",
      "documents.read","documents.download",
      "audit.read","settings.read"
    ]'::jsonb
),
(
    'content_editor',
    'Content Editor',
    'Biên tập bản nháp tri thức du lịch, media, nguồn dữ liệu, di chuyển và khu vực lưu trú (không tự xuất bản).',
    TRUE,
    '[
      "knowledge.read","knowledge.edit",
      "media.manage","sources.manage","transport.manage","accommodation.manage"
    ]'::jsonb
),
(
    'customer_support',
    'Customer Support',
    'Hỗ trợ khách hàng, tạm khoá/mở khoá tài khoản có lý do, thu hồi phiên và tra cứu đơn/hành trình.',
    TRUE,
    '[
      "customers.read","customers.manage","sessions.revoke",
      "journeys.read","orders.read","payments.read","documents.read"
    ]'::jsonb
)
ON CONFLICT (code) DO NOTHING;

-- Seed default allowlisted operational settings
INSERT INTO adora.admin_system_settings (setting_key, category, value_json, description) VALUES
(
    'operations.maintenance_banner',
    'editable',
    '{"enabled": false, "message_vi": ""}'::jsonb,
    'Thông báo bảo trì hiển thị nội bộ trong Operations Studio (không làm gián đoạn luồng khách hàng).'
),
(
    'cms.require_distinct_reviewer',
    'editable',
    '{"enabled": true}'::jsonb,
    'Bắt buộc người duyệt xuất bản phải khác tác giả bản nháp (tách biệt quyền biên tập và xuất bản).'
),
(
    'ai.runtime_kill_switch',
    'editable',
    '{"force_fallback_only": false}'::jsonb,
    'Công tắc ngắt khẩn cấp: ép Concierge chỉ chạy chế độ an toàn cục bộ (không bao giờ tự kích hoạt AI ngoài).'
),
(
    'email.delivery_boundary',
    'readonly_deployment',
    '{"mode": "local_sink", "external_smtp_configured": false}'::jsonb,
    'Cấu hình gửi thư hiện dùng Local Email Sink; tích hợp SMTP bên ngoài do Product Owner triển khai sau.'
),
(
    'commerce.demo_boundary',
    'security_critical',
    '{"demo_only": true, "real_payment_gateway_enabled": false, "canonical_fee_vnd": 100000}'::jsonb,
    'Ranh giới thương mại mô phỏng — không thể bật thanh toán thật từ giao diện quản trị.'
),
(
    'privacy.external_ai_allowlist',
    'security_critical',
    '{"raw_source_redistribution_blocked": true, "pii_redaction_enforced": true}'::jsonb,
    'Chính sách bảo vệ dữ liệu nguồn và ngăn truyền PII/dữ liệu thô sang nhà cung cấp AI.'
)
ON CONFLICT (setting_key) DO NOTHING;
