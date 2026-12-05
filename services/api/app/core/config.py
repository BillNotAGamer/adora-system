"""Environment-backed application configuration."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, model_validator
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
    demo_reference_enabled: bool = False
    demo_payment_enabled: bool = False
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
    concierge_max_output_tokens: int = Field(default=1024, ge=128, le=4096)
    concierge_rate_limit: int = Field(default=30, ge=1, le=200)
    concierge_rate_window_seconds: int = Field(default=60, ge=10, le=3600)
    gemini_api_key: SecretStr | None = Field(default=None, validation_alias="GEMINI_API_KEY")
    gemini_fast_model: str = ""
    gemini_planner_model: str = ""
    gemini_enabled: bool = False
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
    admin_media_dir: Path | None = None
    public_web_origin: str = "http://127.0.0.1:3000"
    email_verification_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    password_reset_ttl_minutes: int = Field(default=30, ge=5, le=240)

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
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
        if not self.brevo_api_url.startswith("https://api.brevo.com/"):
            raise ValueError("BREVO_API_URL must use official HTTPS host https://api.brevo.com/...")
        if "*" in self.cors_origins:
            raise ValueError("Wildcard CORS origins are forbidden for credentialed requests")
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
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide immutable settings instance."""

    return Settings()
