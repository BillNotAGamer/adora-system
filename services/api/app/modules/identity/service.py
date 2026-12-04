"""Transactional identity use cases independent of FastAPI transport."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.models.identity import AuthActionToken, RefreshSession, User, UserRole
from app.modules.identity.email_delivery import dispatch_account_email
from app.modules.identity.errors import (
    DuplicateEmailError,
    InactiveAccountError,
    InvalidActionTokenError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    PasswordUnchangedError,
)
from app.modules.identity.repository import IdentityRepository
from app.modules.identity.schemas import LoginRequest, RegisterRequest, UserResponse
from app.modules.identity.security import (
    create_access_token,
    generate_action_token,
    generate_refresh_token,
    hash_action_token,
    hash_client_ip,
    hash_password,
    hash_refresh_token,
    perform_dummy_password_check,
    verify_password,
)


@dataclass(frozen=True)
class AuthResult:
    access_token: str
    refresh_token: str
    user: User


def user_response(user: User) -> UserResponse:
    preferred_lang: Literal["vi", "en"] = "en" if user.preferred_language == "en" else "vi"
    return UserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        status=user.status,
        roles=sorted(role.role for role in user.roles),
        email_verified=user.email_verified_at is not None,
        email_verified_at=user.email_verified_at,
        preferred_language=preferred_lang,
        ai_consent_default=bool(user.ai_consent_default),
        created_at=user.created_at,
    )


def _fresh_token_issued_at(user: User, now: datetime) -> datetime:
    if user.tokens_valid_after is not None and now <= user.tokens_valid_after:
        return user.tokens_valid_after + timedelta(microseconds=1000)
    return now


class IdentityService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repository = IdentityRepository(session)

    async def register(
        self,
        request: RegisterRequest,
        *,
        client_ip: str | None = None,
    ) -> User:
        now = datetime.now(UTC)
        raw_verification_token = generate_action_token()
        verification_expires_at = now + timedelta(
            minutes=self.settings.email_verification_ttl_minutes
        )
        user = User(
            email=str(request.email).lower(),
            password_hash=hash_password(request.password.get_secret_value()),
            display_name=request.display_name,
            status="active",
        )
        user.roles.append(UserRole(role="traveler"))
        try:
            async with self.session.begin():
                self.session.add(user)
                await self.session.flush()
                self.session.add(
                    AuthActionToken(
                        user_id=user.id,
                        purpose="email_verification",
                        token_hash=hash_action_token(raw_verification_token),
                        created_at=now,
                        expires_at=verification_expires_at,
                        requested_ip_hash=hash_client_ip(client_ip),
                    )
                )
                self.repository.add_audit_event(
                    "identity.user_registered",
                    actor_user_id=user.id,
                    entity_type="user",
                    entity_id=user.id,
                )
        except IntegrityError as exc:
            await self.session.rollback()
            raise DuplicateEmailError("An account with this email already exists") from exc

        dispatch_account_email(
            self.settings,
            purpose="email_verification",
            recipient_email=user.email,
            recipient_name=user.display_name,
            raw_token=raw_verification_token,
            expires_at=verification_expires_at,
        )
        return user

    async def login(
        self,
        request: LoginRequest,
        *,
        client_label: str | None = None,
    ) -> AuthResult:
        password = request.password.get_secret_value()
        async with self.session.begin():
            user = await self.repository.get_user_by_email(str(request.email).lower())
            password_valid = False
            if user is None:
                perform_dummy_password_check(password)
            else:
                password_valid = verify_password(password, user.password_hash)

        if user is None or not password_valid:
            await self._record_auth_rejection(
                "identity.login_failed",
                user.id if user else None,
                "invalid_credentials",
            )
            raise InvalidCredentialsError("Invalid email or password")
        if user.status != "active":
            await self._record_auth_rejection(
                "identity.login_rejected", user.id, "inactive_account"
            )
            raise InactiveAccountError("Account is not active")

        now = datetime.now(UTC)
        refresh_token = generate_refresh_token()
        async with self.session.begin():
            self.session.add(
                RefreshSession(
                    user_id=user.id,
                    token_hash=hash_refresh_token(refresh_token),
                    expires_at=now + timedelta(days=self.settings.refresh_token_days),
                    client_label=client_label,
                    last_used_at=now,
                )
            )
            self.repository.add_audit_event(
                "identity.login_succeeded",
                actor_user_id=user.id,
                entity_type="user",
                entity_id=user.id,
            )
        return AuthResult(
            access_token=create_access_token(
                user.id, self.settings, _fresh_token_issued_at(user, now)
            ),
            refresh_token=refresh_token,
            user=user,
        )

    async def refresh(
        self,
        raw_token: str,
        *,
        client_label: str | None = None,
    ) -> AuthResult:
        token_hash = hash_refresh_token(raw_token)
        now = datetime.now(UTC)
        error: InvalidRefreshTokenError | InactiveAccountError | None = None
        result: AuthResult | None = None
        async with self.session.begin():
            refresh_session = await self.repository.get_refresh_session_for_update(token_hash)
            if refresh_session is None:
                self.repository.add_audit_event(
                    "identity.refresh_rejected",
                    actor_user_id=None,
                    metadata={"reason": "invalid_token"},
                )
                error = InvalidRefreshTokenError("Invalid refresh token")
            elif refresh_session.revoked_at is not None:
                await self.repository.revoke_active_sessions(refresh_session.user_id, now)
                self.repository.add_audit_event(
                    "identity.refresh_reuse_detected",
                    actor_user_id=refresh_session.user_id,
                    entity_type="refresh_session",
                    entity_id=refresh_session.id,
                    metadata={"policy": "revoke_all_active_user_sessions"},
                )
                error = InvalidRefreshTokenError("Invalid refresh token")
            elif refresh_session.expires_at <= now:
                refresh_session.revoked_at = now
                self.repository.add_audit_event(
                    "identity.refresh_rejected",
                    actor_user_id=refresh_session.user_id,
                    entity_type="refresh_session",
                    entity_id=refresh_session.id,
                    metadata={"reason": "expired"},
                )
                error = InvalidRefreshTokenError("Invalid refresh token")
            elif refresh_session.user.status != "active":
                refresh_session.revoked_at = now
                self.repository.add_audit_event(
                    "identity.refresh_rejected",
                    actor_user_id=refresh_session.user_id,
                    entity_type="refresh_session",
                    entity_id=refresh_session.id,
                    metadata={"reason": "inactive_account"},
                )
                error = InactiveAccountError("Account is not active")
            else:
                refresh_session.revoked_at = now
                refresh_session.last_used_at = now
                rotated_token = generate_refresh_token()
                self.session.add(
                    RefreshSession(
                        user_id=refresh_session.user_id,
                        token_hash=hash_refresh_token(rotated_token),
                        expires_at=now + timedelta(days=self.settings.refresh_token_days),
                        client_label=client_label or refresh_session.client_label,
                        last_used_at=now,
                    )
                )
                self.repository.add_audit_event(
                    "identity.refresh_rotated",
                    actor_user_id=refresh_session.user_id,
                    entity_type="refresh_session",
                    entity_id=refresh_session.id,
                )
                result = AuthResult(
                    access_token=create_access_token(
                        refresh_session.user_id,
                        self.settings,
                        _fresh_token_issued_at(refresh_session.user, now),
                    ),
                    refresh_token=rotated_token,
                    user=refresh_session.user,
                )
        if error is not None:
            raise error
        if result is None:
            raise InvalidRefreshTokenError("Invalid refresh token")
        return result

    async def logout(self, raw_token: str) -> None:
        token_hash = hash_refresh_token(raw_token)
        now = datetime.now(UTC)
        async with self.session.begin():
            refresh_session = await self.repository.get_refresh_session_for_update(token_hash)
            if refresh_session is None or refresh_session.revoked_at is not None:
                return
            refresh_session.revoked_at = now
            self.repository.add_audit_event(
                "identity.logout",
                actor_user_id=refresh_session.user_id,
                entity_type="refresh_session",
                entity_id=refresh_session.id,
            )

    async def verify_email(self, raw_token: str) -> datetime:
        token_hash = hash_action_token(raw_token)
        now = datetime.now(UTC)
        verified_at: datetime | None = None
        async with self.session.begin():
            action_token = await self.repository.get_action_token_for_update(
                token_hash, "email_verification"
            )
            if (
                action_token is None
                or action_token.consumed_at is not None
                or action_token.revoked_at is not None
                or action_token.expires_at <= now
            ):
                self.repository.add_audit_event(
                    "identity.email_verification_rejected",
                    actor_user_id=action_token.user_id if action_token else None,
                    entity_type="auth_action_token",
                    entity_id=action_token.id if action_token else None,
                    metadata={"reason": "invalid_or_expired"},
                )
                raise InvalidActionTokenError("Invalid or expired verification token")

            if action_token.user.status != "active":
                raise InactiveAccountError("Account is not active")

            action_token.consumed_at = now
            await self.repository.revoke_active_action_tokens(
                action_token.user_id, "email_verification", now
            )
            if action_token.user.email_verified_at is None:
                action_token.user.email_verified_at = now
                action_token.user.updated_at = now
            verified_at = action_token.user.email_verified_at
            self.repository.add_audit_event(
                "identity.email_verified",
                actor_user_id=action_token.user_id,
                entity_type="user",
                entity_id=action_token.user_id,
            )

        assert verified_at is not None
        return verified_at

    async def request_email_verification(
        self,
        *,
        email: str | None = None,
        user_id: UUID | None = None,
        client_ip: str | None = None,
    ) -> bool:
        now = datetime.now(UTC)
        raw_token = generate_action_token()
        expires_at = now + timedelta(minutes=self.settings.email_verification_ttl_minutes)
        recipient_email: str | None = None
        recipient_name: str | None = None

        async with self.session.begin():
            user = (
                await self.repository.get_user_by_id_for_update(user_id)
                if user_id is not None
                else (await self.repository.get_user_by_email(email.lower()) if email else None)
            )
            if user is not None and user.status == "active" and user.email_verified_at is None:
                await self.repository.revoke_active_action_tokens(
                    user.id, "email_verification", now
                )
                self.session.add(
                    AuthActionToken(
                        user_id=user.id,
                        purpose="email_verification",
                        token_hash=hash_action_token(raw_token),
                        created_at=now,
                        expires_at=expires_at,
                        requested_ip_hash=hash_client_ip(client_ip),
                    )
                )
                self.repository.add_audit_event(
                    "identity.email_verification_requested",
                    actor_user_id=user.id,
                    entity_type="user",
                    entity_id=user.id,
                )
                recipient_email = user.email
                recipient_name = user.display_name

        if recipient_email is not None and recipient_name is not None:
            result = dispatch_account_email(
                self.settings,
                purpose="email_verification",
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                raw_token=raw_token,
                expires_at=expires_at,
            )
            return result.delivered
        return False

    async def request_password_reset(
        self,
        email: str,
        *,
        client_ip: str | None = None,
    ) -> bool:
        now = datetime.now(UTC)
        raw_token = generate_action_token()
        expires_at = now + timedelta(minutes=self.settings.password_reset_ttl_minutes)
        recipient_email: str | None = None
        recipient_name: str | None = None

        async with self.session.begin():
            user = await self.repository.get_user_by_email(email.lower())
            if user is not None and user.status == "active":
                await self.repository.revoke_active_action_tokens(user.id, "password_reset", now)
                self.session.add(
                    AuthActionToken(
                        user_id=user.id,
                        purpose="password_reset",
                        token_hash=hash_action_token(raw_token),
                        created_at=now,
                        expires_at=expires_at,
                        requested_ip_hash=hash_client_ip(client_ip),
                    )
                )
                self.repository.add_audit_event(
                    "identity.password_reset_requested",
                    actor_user_id=user.id,
                    entity_type="user",
                    entity_id=user.id,
                )
                recipient_email = user.email
                recipient_name = user.display_name

        if recipient_email is not None and recipient_name is not None:
            result = dispatch_account_email(
                self.settings,
                purpose="password_reset",
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                raw_token=raw_token,
                expires_at=expires_at,
            )
            return result.delivered
        return False

    async def reset_password(self, raw_token: str, new_password: str) -> None:
        token_hash = hash_action_token(raw_token)
        now = datetime.now(UTC)
        async with self.session.begin():
            action_token = await self.repository.get_action_token_for_update(
                token_hash, "password_reset"
            )
            if (
                action_token is None
                or action_token.consumed_at is not None
                or action_token.revoked_at is not None
                or action_token.expires_at <= now
            ):
                self.repository.add_audit_event(
                    "identity.password_reset_rejected",
                    actor_user_id=action_token.user_id if action_token else None,
                    entity_type="auth_action_token",
                    entity_id=action_token.id if action_token else None,
                    metadata={"reason": "invalid_or_expired"},
                )
                raise InvalidActionTokenError("Invalid or expired password reset token")

            user = action_token.user
            if user.status != "active":
                raise InactiveAccountError("Account is not active")

            action_token.consumed_at = now
            await self.repository.revoke_active_action_tokens(user.id, "password_reset", now)
            user.password_hash = hash_password(new_password)
            user.tokens_valid_after = now
            user.updated_at = now
            revoked_sessions = await self.repository.revoke_active_sessions(user.id, now)
            self.repository.add_audit_event(
                "identity.password_reset_completed",
                actor_user_id=user.id,
                entity_type="user",
                entity_id=user.id,
                metadata={"revoked_sessions": revoked_sessions},
            )

    async def change_password(
        self,
        user_id: UUID,
        current_password: str,
        new_password: str,
        *,
        client_label: str | None = None,
    ) -> AuthResult:
        now = datetime.now(UTC)
        new_refresh_token = generate_refresh_token()
        async with self.session.begin():
            user = await self.repository.get_user_by_id_for_update(user_id)
            if user is None:
                raise InvalidCredentialsError("Account not found")
            if user.status != "active":
                raise InactiveAccountError("Account is not active")
            if not verify_password(current_password, user.password_hash):
                self.repository.add_audit_event(
                    "identity.password_change_failed",
                    actor_user_id=user.id,
                    entity_type="user",
                    entity_id=user.id,
                    metadata={"reason": "wrong_current_password"},
                )
                raise InvalidCredentialsError("Current password is incorrect")
            if verify_password(new_password, user.password_hash):
                raise PasswordUnchangedError("New password must differ from current password")

            user.password_hash = hash_password(new_password)
            user.tokens_valid_after = now
            user.updated_at = now
            revoked_sessions = await self.repository.revoke_active_sessions(user.id, now)
            await self.repository.revoke_active_action_tokens(user.id, "password_reset", now)
            self.session.add(
                RefreshSession(
                    user_id=user.id,
                    token_hash=hash_refresh_token(new_refresh_token),
                    expires_at=now + timedelta(days=self.settings.refresh_token_days),
                    client_label=client_label,
                    last_used_at=now,
                )
            )
            self.repository.add_audit_event(
                "identity.password_changed",
                actor_user_id=user.id,
                entity_type="user",
                entity_id=user.id,
                metadata={"revoked_prior_sessions": revoked_sessions},
            )

        issued_at = _fresh_token_issued_at(user, now)
        return AuthResult(
            access_token=create_access_token(user.id, self.settings, issued_at),
            refresh_token=new_refresh_token,
            user=user,
        )

    async def _record_auth_rejection(self, action: str, user_id: UUID | None, reason: str) -> None:
        async with self.session.begin():
            self.repository.add_audit_event(
                action,
                actor_user_id=user_id,
                entity_type="user",
                entity_id=user_id,
                metadata={"reason": reason},
            )


def privacy_preserving_login_subject(email: str, client_ip: str) -> str:
    email_digest = hashlib.sha256(email.lower().encode("utf-8")).hexdigest()
    return f"{client_ip}:{email_digest}"
