"""Pydantic request and response contracts for identity APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator


def validate_strong_password(value: SecretStr) -> SecretStr:
    password = value.get_secret_value()
    required = (
        any(character.islower() for character in password),
        any(character.isupper() for character in password),
        any(character.isdigit() for character in password),
        any(not character.isalnum() for character in password),
    )
    if not all(required):
        raise ValueError(
            "Password must include lowercase, uppercase, number, and symbol characters"
        )
    return value


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(StrictRequest):
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=128)
    display_name: str = Field(min_length=1, max_length=120)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str) -> str:
        normalized = " ".join(value.strip().split())
        if not normalized:
            raise ValueError("Display name cannot be blank")
        return normalized

    @field_validator("password")
    @classmethod
    def enforce_password_policy(cls, value: SecretStr) -> SecretStr:
        return validate_strong_password(value)


class LoginRequest(StrictRequest):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)
    client_type: Literal["web", "mobile"] = "web"

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class RefreshRequest(StrictRequest):
    refresh_token: SecretStr | None = None
    client_type: Literal["web", "mobile"] = "web"


class LogoutRequest(StrictRequest):
    refresh_token: SecretStr | None = None


class VerifyEmailRequest(StrictRequest):
    token: SecretStr = Field(min_length=16, max_length=256)


class VerifyEmailOtpRequest(StrictRequest):
    email: EmailStr
    otp_code: SecretStr = Field(min_length=6, max_length=8)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("otp_code")
    @classmethod
    def validate_digits(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value().strip()
        if not raw.isdigit() or not 6 <= len(raw) <= 8:
            raise ValueError("OTP code must be a numeric verification code")
        return SecretStr(raw)


class UpdatePendingEmailRequest(StrictRequest):
    new_email: EmailStr
    current_password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("new_email", mode="before")
    @classmethod
    def normalize_new_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class ResendVerificationRequest(StrictRequest):
    email: EmailStr | None = None

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip().lower()
            return stripped or None
        return value


class ForgotPasswordRequest(StrictRequest):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class ResetPasswordRequest(StrictRequest):
    token: SecretStr = Field(min_length=16, max_length=256)
    new_password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def enforce_password_policy(cls, value: SecretStr) -> SecretStr:
        return validate_strong_password(value)


class ChangePasswordRequest(StrictRequest):
    current_password: SecretStr = Field(min_length=1, max_length=128)
    new_password: SecretStr = Field(min_length=12, max_length=128)
    client_type: Literal["web", "mobile"] = "web"

    @field_validator("new_password")
    @classmethod
    def enforce_password_policy(cls, value: SecretStr) -> SecretStr:
        return validate_strong_password(value)


class UserResponse(BaseModel):
    id: UUID
    email: EmailStr
    display_name: str
    status: str
    roles: list[str]
    email_verified: bool
    email_verified_at: datetime | None = None
    preferred_language: Literal["vi", "en"] = "vi"
    ai_consent_default: bool = False
    created_at: datetime | None = None


class RegistrationResponse(BaseModel):
    user: UserResponse
    verification_dispatched: bool = False
    email_delivery_mode: Literal["local_sink", "brevo", "disabled"] = "local_sink"
    external_email_delivered: bool = False


class EmailDeliveryStatusResponse(BaseModel):
    email_delivery_mode: Literal["local_sink", "brevo", "disabled"]
    external_delivery_enabled: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    refresh_token: str | None = None
    user: UserResponse


class VerifyEmailResponse(BaseModel):
    verified: bool
    email_verified_at: datetime
    message: str


class VerificationStatusResponse(BaseModel):
    """Progress of the caller's own verification code; `accepted` is not proof of delivery."""

    status: Literal["queued", "accepted", "failed", "expired", "verified"]
    resend_after_seconds: int
    expires_in_seconds: int


class GenericAuthNoticeResponse(BaseModel):
    message: str


class AuthorizationScope(BaseModel):
    user_id: UUID
    roles: frozenset[str]
    partner_id: UUID | None = None
    membership_role: str | None = None
    access_token_expires_at: datetime | None = None
