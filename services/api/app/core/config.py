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
    email_delivery_mode: Literal["local_sink", "disabled"] = "local_sink"
    email_sink_dir: Path | None = None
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
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide immutable settings instance."""

    return Settings()
