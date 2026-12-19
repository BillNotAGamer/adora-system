"""Environment-backed application configuration."""

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse
from uuid import UUID

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
SERVICE_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Validated settings with safe local-development defaults."""

    model_config = SettingsConfigDict(
        env_file=(REPOSITORY_ROOT / ".env", SERVICE_ROOT / ".env"),
        env_file_encoding="utf-8",
        env_prefix="ADORA_",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = "ADORA API"
    cloud_runtime_enabled: bool = False
    cloud_catalog_profile: Literal[
        "verified_attractions", "public_unrestricted", "academic_preview"
    ] = "verified_attractions"
    demo_reference_enabled: bool = False
    demo_payment_enabled: bool = False
    commercial_payment_enabled: bool = False
    # The one account allowed to create payable orders. Unset means nobody can.
    controlled_payment_customer_id: UUID | None = None
    sepay_demo_enabled: bool = False
    sepay_webhook_enabled: bool = False
    sepay_demo_customer_ids: frozenset[UUID] = frozenset()
    sepay_bank_code: str = Field(default="", validation_alias="SEPAY_BANK_CODE")
    sepay_gateway: str = Field(default="", validation_alias="SEPAY_GATEWAY")
    sepay_account_number: str = Field(default="", validation_alias="SEPAY_ACCOUNT_NUMBER")
    sepay_account_name: str = Field(default="", validation_alias="SEPAY_ACCOUNT_NAME")
    sepay_webhook_api_key: SecretStr = Field(
        default=SecretStr(""), validation_alias="SEPAY_WEBHOOK_API_KEY"
    )
    # Optional, read-only: lets staff compare SePay's own history with the transfer ledger.
    sepay_api_token: SecretStr = Field(default=SecretStr(""), validation_alias="SEPAY_API_TOKEN")
    sepay_payment_prefix: str = Field(default="ADORA", validation_alias="SEPAY_PAYMENT_PREFIX")
    quote_signing_secret: SecretStr = Field(
        default=SecretStr(""), validation_alias="QUOTE_SIGNING_SECRET"
    )
    quote_ttl_minutes: str = Field(default="15", validation_alias="QUOTE_TTL_MINUTES")
    payment_demo_fixed_amount: str = Field(
        default="2000", validation_alias="PAYMENT_DEMO_FIXED_AMOUNT"
    )
    demo_pdf_executable: Path | None = None
    demo_document_workspace: Path | None = None
    demo_service_catalog_file: Path | None = None
    demo_knowledge_workspace: Path | None = None
    reference_ai_enabled: bool = False
    intent_ai_enabled: bool = False
    intent_ai_ledger: Path | None = None
    reference_ai_approval_file: Path | None = None
    reference_ai_approval_sha256: str = ""
    concierge_ai_enabled: bool = False
    concierge_approval_file: Path | None = None
    concierge_approval_sha256: str = ""
    concierge_ledger_file: Path | None = None
    concierge_max_calls: int = Field(default=40, ge=1, le=40)
    concierge_max_input_tokens: int = Field(default=4000, ge=256, le=32000)
    concierge_max_output_tokens: int = Field(default=2048, ge=128, le=4096)
    concierge_rate_limit: int = Field(default=30, ge=1, le=200)
    concierge_rate_window_seconds: int = Field(default=60, ge=10, le=3600)
    gemini_api_key: SecretStr | None = Field(default=None, validation_alias="GEMINI_API_KEY")
    gemini_fast_model: str = ""
    gemini_planner_model: str = ""
    gemini_enabled: bool = False
    gemini_profile_mode: Literal[
        "disabled", "bounded_verification", "free_operational", "operational"
    ] = "bounded_verification"
    gemini_operational_enabled: bool = False
    gemini_max_concurrent_requests: int = Field(default=3, ge=1, le=20)
    gemini_daily_budget_usd: float = Field(default=0.0, ge=0.0, le=500.0)
    gemini_monthly_budget_usd: float = Field(default=0.0, ge=0.0, le=5000.0)
    gemini_max_requests_per_day: int = Field(default=0, ge=0, le=50000)
    gemini_max_tokens_per_request: int = Field(default=12000, ge=512, le=32000)
    gemini_customer_rpm_limit: int = Field(default=10, ge=1, le=120)
    gemini_app_rpm_limit: int = Field(default=15, ge=0, le=2000)
    atelier_synthetic_inputs_only: bool = False
    gemini_timeout_seconds: int = Field(default=20, ge=1, le=60)
    atelier_project_calls_per_minute: int = Field(default=20, ge=1, le=100)
    environment: Literal["development", "test", "staging", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    database_url: str = Field(
        default=("postgresql+psycopg://adora:change_me_for_local_development@localhost:5432/adora"),
        validation_alias=AliasChoices("DATABASE_URL", "ADORA_DATABASE_URL"),
    )
    db_pool_size: int = Field(default=5, ge=1, le=20)
    db_max_overflow: int = Field(default=5, ge=0, le=20)
    db_pool_recycle_seconds: int = Field(default=300, ge=30, le=3600)
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        validation_alias=AliasChoices("REDIS_URL", "ADORA_REDIS_URL"),
    )
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:8081"]
    jwt_signing_key: SecretStr = Field(
        default=SecretStr("development-only-change-this-jwt-signing-key-2026"),
        validation_alias=AliasChoices("JWT_SIGNING_KEY", "ADORA_JWT_SIGNING_KEY"),
    )
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_issuer: str = "adora-api"
    jwt_audience: str = "adora-clients"
    access_token_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_days: int = Field(default=7, ge=1, le=30)
    auth_cookie_name: str = "adora_refresh"
    auth_cookie_secure: bool = False
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    auth_cookie_path: str = "/api/v1/auth"
    login_rate_limit: int = Field(default=5, ge=1, le=100)
    register_rate_limit: int = Field(default=5, ge=1, le=100)
    refresh_rate_limit: int = Field(default=20, ge=1, le=200)
    verification_rate_limit: int = Field(default=5, ge=1, le=100)
    password_reset_rate_limit: int = Field(default=5, ge=1, le=100)
    auth_rate_window_seconds: int = Field(default=60, ge=10, le=3600)
    # Ceilings per visitor address. Generous: a classroom may share one connection.
    auth_ip_rate_limit: int = Field(default=60, ge=5, le=1000)
    # Removes guest planning data one day after it expires. Off until the operator enables it.
    guest_retention_enabled: bool = False
    anonymous_compute_rate_limit: int = Field(default=240, ge=10, le=5000)
    # Identity emails per rolling day, so one caller cannot drain the provider allowance.
    identity_email_daily_per_address: int = Field(default=15, ge=1, le=200)
    identity_email_daily_per_ip: int = Field(default=150, ge=1, le=5000)
    email_provider: Literal["brevo", "local_sink"] = Field(
        default="brevo",
        validation_alias=AliasChoices("EMAIL_PROVIDER", "ADORA_EMAIL_PROVIDER"),
    )
    email_delivery_mode: Literal["local_sink", "brevo", "disabled"] = Field(
        default="local_sink",
        validation_alias=AliasChoices("EMAIL_DELIVERY_MODE", "ADORA_EMAIL_DELIVERY_MODE"),
    )
    email_sink_dir: Path | None = Field(
        default=None,
        validation_alias=AliasChoices("ADORA_EMAIL_SINK_DIR", "EMAIL_SINK_DIR"),
    )
    brevo_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("BREVO_API_KEY", "ADORA_BREVO_API_KEY"),
    )
    brevo_api_url: str = Field(
        default="https://api.brevo.com/v3/smtp/email",
        validation_alias=AliasChoices("BREVO_API_URL", "ADORA_BREVO_API_URL"),
    )
    email_from_name: str = Field(
        default="ADORA",
        validation_alias=AliasChoices("EMAIL_FROM_NAME", "ADORA_EMAIL_FROM_NAME"),
    )
    email_from_address: str = Field(
        default="no-reply@adora.local",
        validation_alias=AliasChoices("EMAIL_FROM_ADDRESS", "ADORA_EMAIL_FROM_ADDRESS"),
    )
    email_reply_to: str | None = Field(
        default=None,
        validation_alias=AliasChoices("EMAIL_REPLY_TO", "ADORA_EMAIL_REPLY_TO"),
    )
    email_operational_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "EMAIL_OPERATIONAL_ENABLED", "ADORA_EMAIL_OPERATIONAL_ENABLED"
        ),
    )
    email_operational_since: str | None = Field(
        default=None,
        validation_alias=AliasChoices("EMAIL_OPERATIONAL_SINCE", "ADORA_EMAIL_OPERATIONAL_SINCE"),
    )
    brevo_test_recipient: str | None = Field(
        default=None,
        validation_alias=AliasChoices("BREVO_TEST_RECIPIENT", "ADORA_BREVO_TEST_RECIPIENT"),
    )
    brevo_live_test_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("BREVO_LIVE_TEST_ENABLED", "ADORA_BREVO_LIVE_TEST_ENABLED"),
    )
    brevo_live_test_max_messages: int = Field(
        default=5,
        ge=1,
        le=8,
        validation_alias=AliasChoices(
            "BREVO_LIVE_TEST_MAX_MESSAGES", "ADORA_BREVO_LIVE_TEST_MAX_MESSAGES"
        ),
    )
    brevo_live_campaign_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("BREVO_LIVE_CAMPAIGN_ID", "ADORA_BREVO_LIVE_CAMPAIGN_ID"),
    )
    brevo_live_campaign_expires_at: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "BREVO_LIVE_CAMPAIGN_EXPIRES_AT", "ADORA_BREVO_LIVE_CAMPAIGN_EXPIRES_AT"
        ),
    )
    brevo_live_campaign_ledger_file: Path | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "BREVO_LIVE_CAMPAIGN_LEDGER_FILE", "ADORA_BREVO_LIVE_CAMPAIGN_LEDGER_FILE"
        ),
    )
    email_timeout_seconds: int = Field(
        default=15,
        ge=2,
        le=60,
        validation_alias=AliasChoices("EMAIL_TIMEOUT_SECONDS", "ADORA_EMAIL_TIMEOUT_SECONDS"),
    )
    email_max_retries: int = Field(
        default=3,
        ge=1,
        le=10,
        validation_alias=AliasChoices("EMAIL_MAX_RETRIES", "ADORA_EMAIL_MAX_RETRIES"),
    )
    email_otp_length: int = Field(
        default=6,
        ge=6,
        le=8,
        validation_alias=AliasChoices("EMAIL_OTP_LENGTH", "ADORA_EMAIL_OTP_LENGTH"),
    )
    email_otp_expiry_seconds: int = Field(
        default=600,
        ge=60,
        le=3600,
        validation_alias=AliasChoices("EMAIL_OTP_EXPIRY_SECONDS", "ADORA_EMAIL_OTP_EXPIRY_SECONDS"),
    )
    email_otp_resend_cooldown_seconds: int = Field(
        default=60,
        ge=10,
        le=600,
        validation_alias=AliasChoices(
            "EMAIL_OTP_RESEND_COOLDOWN_SECONDS", "ADORA_EMAIL_OTP_RESEND_COOLDOWN_SECONDS"
        ),
    )
    email_otp_max_attempts: int = Field(
        default=5,
        ge=1,
        le=15,
        validation_alias=AliasChoices("EMAIL_OTP_MAX_ATTEMPTS", "ADORA_EMAIL_OTP_MAX_ATTEMPTS"),
    )
    email_otp_hmac_key: SecretStr = Field(
        default=SecretStr("development-only-change-this-otp-hmac-key-2026"),
        validation_alias=AliasChoices("EMAIL_OTP_HMAC_KEY", "ADORA_EMAIL_OTP_HMAC_KEY"),
    )
    email_outbox_encryption_key: SecretStr = Field(
        default=SecretStr("development-only-change-this-outbox-enc-key-2026"),
        validation_alias=AliasChoices(
            "EMAIL_OUTBOX_ENCRYPTION_KEY", "ADORA_EMAIL_OUTBOX_ENCRYPTION_KEY"
        ),
    )
    email_worker_lease_seconds: int = Field(
        default=45,
        ge=10,
        le=300,
        validation_alias=AliasChoices(
            "EMAIL_WORKER_LEASE_SECONDS", "ADORA_EMAIL_WORKER_LEASE_SECONDS"
        ),
    )
    email_inline_dispatch_in_local_sink: bool = Field(
        default=True,
        validation_alias=AliasChoices(
            "EMAIL_INLINE_DISPATCH_IN_LOCAL_SINK", "ADORA_EMAIL_INLINE_DISPATCH_IN_LOCAL_SINK"
        ),
    )
    email_inprocess_worker_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "EMAIL_INPROCESS_WORKER_ENABLED", "ADORA_EMAIL_INPROCESS_WORKER_ENABLED"
        ),
    )
    email_inprocess_worker_poll_seconds: int = Field(
        default=5,
        ge=1,
        le=60,
        validation_alias=AliasChoices(
            "EMAIL_INPROCESS_WORKER_POLL_SECONDS", "ADORA_EMAIL_INPROCESS_WORKER_POLL_SECONDS"
        ),
    )
    document_storage_provider: Literal["local", "r2"] = Field(
        default="local",
        validation_alias=AliasChoices(
            "DOCUMENT_STORAGE_PROVIDER", "ADORA_DOCUMENT_STORAGE_PROVIDER"
        ),
    )
    admin_media_dir: Path | None = None
    media_storage_provider: Literal["local", "r2"] = Field(
        default="local",
        validation_alias=AliasChoices("MEDIA_STORAGE_PROVIDER", "ADORA_MEDIA_STORAGE_PROVIDER"),
    )
    r2_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("R2_ENABLED", "ADORA_R2_ENABLED"),
    )
    r2_account_id: str = Field(
        default="",
        validation_alias=AliasChoices("R2_ACCOUNT_ID", "ADORA_R2_ACCOUNT_ID"),
    )
    r2_access_key_id: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("R2_ACCESS_KEY_ID", "ADORA_R2_ACCESS_KEY_ID"),
    )
    r2_secret_access_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("R2_SECRET_ACCESS_KEY", "ADORA_R2_SECRET_ACCESS_KEY"),
    )
    r2_bucket_name: str = Field(
        default="adora-system",
        validation_alias=AliasChoices("R2_BUCKET_NAME", "ADORA_R2_BUCKET_NAME"),
    )
    r2_endpoint_url: str = Field(
        default="",
        validation_alias=AliasChoices("R2_ENDPOINT_URL", "ADORA_R2_ENDPOINT_URL"),
    )
    r2_region: str = Field(
        default="auto",
        validation_alias=AliasChoices("R2_REGION", "ADORA_R2_REGION"),
    )
    r2_private_prefix: str = Field(
        default="private/",
        validation_alias=AliasChoices("R2_PRIVATE_PREFIX", "ADORA_R2_PRIVATE_PREFIX"),
    )
    r2_published_prefix: str = Field(
        default="published/",
        validation_alias=AliasChoices("R2_PUBLISHED_PREFIX", "ADORA_R2_PUBLISHED_PREFIX"),
    )
    r2_test_prefix: str = Field(
        default="verification/",
        validation_alias=AliasChoices("R2_TEST_PREFIX", "ADORA_R2_TEST_PREFIX"),
    )
    r2_public_access: bool = Field(
        default=False,
        validation_alias=AliasChoices("R2_PUBLIC_ACCESS", "ADORA_R2_PUBLIC_ACCESS"),
    )
    r2_public_base_url: str = Field(
        default="",
        validation_alias=AliasChoices("R2_PUBLIC_BASE_URL", "ADORA_R2_PUBLIC_BASE_URL"),
    )
    r2_presigned_url_expiry_seconds: int = Field(
        default=300,
        ge=30,
        le=900,
        validation_alias=AliasChoices(
            "R2_PRESIGNED_URL_EXPIRY_SECONDS", "ADORA_R2_PRESIGNED_URL_EXPIRY_SECONDS"
        ),
    )
    r2_live_test_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("R2_LIVE_TEST_ENABLED", "ADORA_R2_LIVE_TEST_ENABLED"),
    )
    r2_live_campaign_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("R2_LIVE_CAMPAIGN_ID", "ADORA_R2_LIVE_CAMPAIGN_ID"),
    )
    r2_live_authorization_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("R2_LIVE_AUTHORIZATION_ID", "ADORA_R2_LIVE_AUTHORIZATION_ID"),
    )
    r2_live_campaign_ledger_file: Path | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "R2_LIVE_CAMPAIGN_LEDGER_FILE", "ADORA_R2_LIVE_CAMPAIGN_LEDGER_FILE"
        ),
    )
    r2_timeout_seconds: int = Field(
        default=15,
        ge=2,
        le=60,
        validation_alias=AliasChoices("R2_TIMEOUT_SECONDS", "ADORA_R2_TIMEOUT_SECONDS"),
    )
    media_max_upload_mb: int = Field(
        default=15,
        ge=1,
        le=25,
        validation_alias=AliasChoices("MEDIA_MAX_UPLOAD_MB", "ADORA_MEDIA_MAX_UPLOAD_MB"),
    )
    media_max_batch_files: int = Field(
        default=10,
        ge=1,
        le=20,
        validation_alias=AliasChoices("MEDIA_MAX_BATCH_FILES", "ADORA_MEDIA_MAX_BATCH_FILES"),
    )
    media_max_image_pixels: int = Field(
        default=40_000_000,
        ge=100_000,
        le=100_000_000,
        validation_alias=AliasChoices("MEDIA_MAX_IMAGE_PIXELS", "ADORA_MEDIA_MAX_IMAGE_PIXELS"),
    )
    media_optimized_format: Literal["webp"] = Field(
        default="webp",
        validation_alias=AliasChoices("MEDIA_OPTIMIZED_FORMAT", "ADORA_MEDIA_OPTIMIZED_FORMAT"),
    )
    media_webp_quality: int = Field(
        default=85,
        ge=50,
        le=95,
        validation_alias=AliasChoices("MEDIA_WEBP_QUALITY", "ADORA_MEDIA_WEBP_QUALITY"),
    )
    media_thumbnail_width: int = Field(
        default=480,
        ge=120,
        le=800,
        validation_alias=AliasChoices("MEDIA_THUMBNAIL_WIDTH", "ADORA_MEDIA_THUMBNAIL_WIDTH"),
    )
    media_card_width: int = Field(
        default=960,
        ge=480,
        le=1600,
        validation_alias=AliasChoices("MEDIA_CARD_WIDTH", "ADORA_MEDIA_CARD_WIDTH"),
    )
    media_hero_width: int = Field(
        default=1920,
        ge=960,
        le=2560,
        validation_alias=AliasChoices("MEDIA_HERO_WIDTH", "ADORA_MEDIA_HERO_WIDTH"),
    )
    public_web_origin: str = "http://127.0.0.1:3000"
    origin_auth_required: bool = False
    origin_auth_secret: SecretStr | None = None
    disable_api_docs: bool = False
    email_verification_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    password_reset_ttl_minutes: int = Field(default=30, ge=5, le=240)

    @property
    def email_delivery_profile(self) -> str:
        """The delivery state that actually applies, safe to show to staff (no secrets)."""
        if self.email_delivery_mode != "brevo":
            return self.email_delivery_mode
        if self.email_operational_enabled:
            return "operational"
        return "controlled_live_test" if self.brevo_live_test_enabled else "brevo"

    @field_validator("controlled_payment_customer_id", mode="before")
    @classmethod
    def blank_customer_means_nobody(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @property
    def commerce_mode(self) -> str:
        """The payment contract new customer orders use."""
        return "sepay_commercial" if self.commercial_payment_enabled else "isolated-demo-payment-v1"

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        # Normalize cloud-supplied postgres:// or postgresql:// URLs for psycopg v3 async/sync.
        raw_db = self.database_url.strip()
        if raw_db.startswith("postgres://"):
            self.database_url = "postgresql+psycopg://" + raw_db[len("postgres://") :]
        elif raw_db.startswith("postgresql://"):
            self.database_url = "postgresql+psycopg://" + raw_db[len("postgresql://") :]

        secret = self.jwt_signing_key.get_secret_value()
        if self.environment in {"staging", "production"}:
            unsafe_markers = ("development", "change-this", "change_me")
            if len(secret) < 32 or any(marker in secret.lower() for marker in unsafe_markers):
                raise ValueError("A strong JWT_SIGNING_KEY is required outside local environments")
            if not self.auth_cookie_secure:
                raise ValueError("Secure refresh cookies are required outside local environments")
            otp_key = self.email_otp_hmac_key.get_secret_value()
            outbox_key = self.email_outbox_encryption_key.get_secret_value()
            if len(otp_key) < 32 or any(m in otp_key.lower() for m in unsafe_markers):
                raise ValueError(
                    "A strong independent EMAIL_OTP_HMAC_KEY is required outside local environments"
                )
            if len(outbox_key) < 32 or any(m in outbox_key.lower() for m in unsafe_markers):
                raise ValueError(
                    "A strong independent EMAIL_OUTBOX_ENCRYPTION_KEY is required outside local"
                )
            if self.cloud_runtime_enabled and not self.origin_auth_required:
                raise ValueError(
                    "ADORA_ORIGIN_AUTH_REQUIRED=true is mandatory when "
                    "ADORA_CLOUD_RUNTIME_ENABLED=true outside local development"
                )
        if self.document_storage_provider == "r2" and not self.r2_enabled:
            raise ValueError("DOCUMENT_STORAGE_PROVIDER=r2 requires R2_ENABLED=true")
        # Never allow Brevo API key to be reused as OTP HMAC or outbox encryption key
        if self.brevo_api_key is not None:
            raw_brevo = self.brevo_api_key.get_secret_value().strip()
            if raw_brevo and raw_brevo in {
                self.email_otp_hmac_key.get_secret_value(),
                self.email_outbox_encryption_key.get_secret_value(),
            }:
                raise ValueError(
                    "EMAIL_OTP_HMAC_KEY and EMAIL_OUTBOX_ENCRYPTION_KEY "
                    "must not reuse BREVO_API_KEY"
                )
        if self.email_operational_since is not None:
            raw_since = self.email_operational_since.strip()
            if raw_since:
                from datetime import datetime as _dt

                parsed_since = _dt.fromisoformat(raw_since)
                if parsed_since.tzinfo is None:
                    raise ValueError("EMAIL_OPERATIONAL_SINCE must be timezone-aware ISO-8601")
                self.email_operational_since = raw_since
            else:
                self.email_operational_since = None
        if not self.brevo_api_url.startswith("https://api.brevo.com/"):
            raise ValueError("BREVO_API_URL must use official HTTPS host https://api.brevo.com/...")
        if "*" in self.cors_origins:
            raise ValueError("Wildcard CORS origins are forbidden for credentialed requests")
        if self.origin_auth_required:
            raw_origin_secret = (
                self.origin_auth_secret.get_secret_value().strip()
                if self.origin_auth_secret is not None
                else ""
            )
            if len(raw_origin_secret) < 32:
                raise ValueError(
                    "ADORA_ORIGIN_AUTH_SECRET (>=32 chars) is required when "
                    "ADORA_ORIGIN_AUTH_REQUIRED=true"
                )
        self.public_web_origin = self.public_web_origin.rstrip("/")
        if not (
            self.public_web_origin.startswith("http://")
            or self.public_web_origin.startswith("https://")
        ):
            raise ValueError("public_web_origin must be an http(s) origin")
        if self.email_sink_dir is not None:
            resolved_sink = self.email_sink_dir.resolve()
            resolved_repo = REPOSITORY_ROOT.resolve()
            if resolved_sink == resolved_repo or resolved_repo in resolved_sink.parents:
                raise ValueError("email_sink_dir must be outside the Git repository")
        if self.admin_media_dir is not None:
            resolved_media = self.admin_media_dir.resolve()
            resolved_repo = REPOSITORY_ROOT.resolve()
            if resolved_media == resolved_repo or resolved_repo in resolved_media.parents:
                raise ValueError("admin_media_dir must be outside the Git repository")
        if self.brevo_live_campaign_ledger_file is not None:
            resolved_ledger = self.brevo_live_campaign_ledger_file.resolve()
            resolved_repo = REPOSITORY_ROOT.resolve()
            if resolved_ledger == resolved_repo or resolved_repo in resolved_ledger.parents:
                raise ValueError(
                    "brevo_live_campaign_ledger_file must be outside the Git repository"
                )
        if self.r2_live_campaign_ledger_file is not None:
            resolved_r2_ledger = self.r2_live_campaign_ledger_file.resolve()
            resolved_repo = REPOSITORY_ROOT.resolve()
            if resolved_r2_ledger == resolved_repo or resolved_repo in resolved_r2_ledger.parents:
                raise ValueError("r2_live_campaign_ledger_file must be outside the Git repository")
        if self.r2_public_access:
            raise ValueError("R2_PUBLIC_ACCESS must remain false; ADORA uses a private R2 bucket")
        for attr in ("r2_private_prefix", "r2_published_prefix", "r2_test_prefix"):
            raw_prefix = str(getattr(self, attr)).strip()
            if (
                not raw_prefix
                or raw_prefix.startswith("/")
                or "\\" in raw_prefix
                or ".." in raw_prefix
                or not re.fullmatch(r"[a-z0-9][a-z0-9/_-]{0,60}/?", raw_prefix)
            ):
                raise ValueError(f"Invalid R2 prefix configured for {attr}")
            setattr(self, attr, raw_prefix.rstrip("/") + "/")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", self.r2_bucket_name):
            raise ValueError("Invalid R2_BUCKET_NAME format")
        if self.r2_live_campaign_id is not None:
            cid = self.r2_live_campaign_id.strip()
            if cid and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{2,63}", cid):
                raise ValueError("Invalid R2_LIVE_CAMPAIGN_ID format")
            self.r2_live_campaign_id = cid or None
        if self.media_storage_provider == "r2" or self.r2_enabled or self.r2_live_test_enabled:
            self.normalized_r2_endpoint_url()
            if self.media_storage_provider == "r2" and not self.r2_enabled:
                raise ValueError("MEDIA_STORAGE_PROVIDER=r2 requires R2_ENABLED=true")
            if self.r2_live_test_enabled and (
                not self.r2_enabled or self.media_storage_provider != "r2"
            ):
                raise ValueError(
                    "R2_LIVE_TEST_ENABLED=true requires R2_ENABLED=true "
                    "and MEDIA_STORAGE_PROVIDER=r2"
                )
            if self.r2_live_test_enabled and not self.r2_live_campaign_id:
                raise ValueError("R2_LIVE_TEST_ENABLED=true requires R2_LIVE_CAMPAIGN_ID")
            if self.r2_live_test_enabled and self.r2_live_campaign_ledger_file is None:
                raise ValueError(
                    "R2_LIVE_TEST_ENABLED=true requires an external R2_LIVE_CAMPAIGN_LEDGER_FILE"
                )
        return self

    def normalized_r2_endpoint_url(self) -> str:
        """Validate and normalize the Cloudflare R2 S3 API endpoint for boto3."""
        raw = self.r2_endpoint_url.strip()
        acct = self.r2_account_id.strip().lower()
        if not acct or not re.fullmatch(r"[a-f0-9]{16,64}", acct):
            raise ValueError("R2_ACCOUNT_ID must be a valid Cloudflare account identifier")
        if not raw:
            raise ValueError("R2_ENDPOINT_URL is required when Cloudflare R2 is enabled")
        parsed = urlparse(raw)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("R2_ENDPOINT_URL must use HTTPS")
        if parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.port:
            raise ValueError(
                "R2_ENDPOINT_URL must not include credentials, port, query, or fragment"
            )
        host = parsed.hostname.lower()
        expected_pattern = rf"^{re.escape(acct)}(?:\.[a-z0-9-]+)?\.r2\.cloudflarestorage\.com$"
        if not re.fullmatch(expected_pattern, host):
            raise ValueError(
                "R2_ENDPOINT_URL host must match the authorized Cloudflare R2 account endpoint"
            )
        clean_path = parsed.path.strip("/")
        if clean_path and clean_path != self.r2_bucket_name:
            raise ValueError(
                "R2_ENDPOINT_URL path must be empty or match the configured R2_BUCKET_NAME"
            )
        return f"https://{host}"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide immutable settings instance."""

    return Settings()
