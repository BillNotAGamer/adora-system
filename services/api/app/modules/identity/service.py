"""Transactional identity use cases independent of FastAPI transport."""

from __future__ import annotations

import hashlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.models.email_ops import EmailOtpChallenge, EmailOutboxMessage
from app.domain.models.identity import AuthActionToken, RefreshSession, User, UserRole
from app.modules.email.crypto import (
    compute_otp_hmac,
    generate_numeric_otp,
    normalize_email,
    verify_otp_hmac,
)
from app.modules.email.outbox import enqueue_outbox_message, maybe_dispatch_inline_local_sink
from app.modules.identity.email_delivery import build_action_url
from app.modules.identity.errors import (
    AlreadyVerifiedError,
    DuplicateEmailError,
    InactiveAccountError,
    InvalidActionTokenError,
    InvalidCredentialsError,
    InvalidOtpError,
    InvalidRefreshTokenError,
    OtpAttemptsExceededError,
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
    hash_password_async,
    hash_refresh_token,
    verify_password_async,
)
from app.modules.identity.verification import (
    VerificationTicket,
    next_ticket,
    open_ticket,
    seal_ticket,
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
        raw_otp = generate_numeric_otp(self.settings.email_otp_length)
        otp_expires_at = now + timedelta(seconds=self.settings.email_otp_expiry_seconds)
        norm_email = normalize_email(str(request.email))

        user = User(
            email=norm_email,
            password_hash=await hash_password_async(request.password.get_secret_value()),
            display_name=request.display_name,
            status="active",
        )
        user.roles.append(UserRole(role="traveler"))
        try:
            async with self.session.begin():
                self.session.add(user)
                await self.session.flush()
                action_tok = AuthActionToken(
                    user_id=user.id,
                    purpose="email_verification",
                    token_hash=hash_action_token(raw_verification_token),
                    created_at=now,
                    expires_at=verification_expires_at,
                    requested_ip_hash=hash_client_ip(client_ip),
                )
                self.session.add(action_tok)
                otp_row = EmailOtpChallenge(
                    user_id=user.id,
                    purpose="email_verification",
                    email_normalized=norm_email,
                    code_digest=compute_otp_hmac(
                        self.settings,
                        user_id=user.id,
                        purpose="email_verification",
                        email_normalized=norm_email,
                        code=raw_otp,
                    ),
                    attempt_count=0,
                    max_attempts=self.settings.email_otp_max_attempts,
                    created_at=now,
                    expires_at=otp_expires_at,
                    requested_ip_hash=hash_client_ip(client_ip),
                )
                self.session.add(otp_row)
                await self.session.flush()
                action_url = build_action_url(
                    self.settings, "email_verification", raw_verification_token
                )
                verify_page_url = f"{self.settings.public_web_origin.rstrip('/')}/verify-email"
                await enqueue_outbox_message(
                    self.session,
                    self.settings,
                    logical_key=f"identity:verify_otp:{otp_row.id}",
                    category="account_verification_otp",
                    recipient_email=user.email,
                    recipient_name=user.display_name,
                    template_variables={
                        "otp_code": raw_otp,
                        "expiry_minutes": max(1, self.settings.email_otp_expiry_seconds // 60),
                        "verify_url": verify_page_url,
                    },
                    expires_at=otp_expires_at,
                    user_id=user.id,
                    otp_challenge_id=otp_row.id,
                    action_token_id=action_tok.id,
                    sink_metadata={
                        "purpose": "email_verification",
                        "action_url": action_url,
                        "otp_code": raw_otp,
                        "expires_at_utc": otp_expires_at.isoformat(),
                    },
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

        await maybe_dispatch_inline_local_sink(self.session, self.settings)
        return user

    async def resume_pending_registration(
        self,
        request: RegisterRequest,
        *,
        client_ip: str | None = None,
    ) -> str:
        """Registering an address again continues the same unverified account.

        A new OTP is sent when the cooldown allows it. The newly typed password travels only in the
        sealed ticket and replaces the old one after the mailbox owner enters the OTP, so an
        unauthenticated request never changes an existing account.
        """
        email = normalize_email(str(request.email))
        submitted = VerificationTicket(
            challenge_id=uuid4(),
            account_id=uuid4(),
            issued_at=datetime.now(UTC),
            password_hash=await hash_password_async(request.password.get_secret_value()),
            display_name=request.display_name,
        )
        await self.request_email_verification(
            email=email, client_ip=client_ip
        )
        challenge = await self._pending_challenge(email)
        if challenge is not None:
            submitted = replace(submitted, account_id=challenge.user_id)
        return seal_ticket(self.settings, next_ticket(self.settings, challenge, submitted))

    async def verification_ticket(self, email: str, previous: str | None = None) -> str:
        """Issue the follow-up ticket for the latest code; identical in shape for any address."""
        challenge = await self._pending_challenge(normalize_email(email))
        return seal_ticket(
            self.settings,
            next_ticket(self.settings, challenge, open_ticket(self.settings, previous)),
        )

    async def _pending_challenge(self, email: str) -> EmailOtpChallenge | None:
        async with self.session.begin():
            challenge: EmailOtpChallenge | None = await self.session.scalar(
                select(EmailOtpChallenge)
                .join(User, User.id == EmailOtpChallenge.user_id)
                .where(
                    User.email == email,
                    User.status == "active",
                    User.email_verified_at.is_(None),
                    EmailOtpChallenge.purpose == "email_verification",
                )
                .order_by(EmailOtpChallenge.created_at.desc())
                .limit(1)
            )
        return challenge

    async def login(
        self,
        request: LoginRequest,
        *,
        client_label: str | None = None,
    ) -> AuthResult:
        password = request.password.get_secret_value()
        async with self.session.begin():
            user = await self.repository.get_user_by_email(str(request.email).lower())
        # Outside the transaction: a queue of password checks must not hold database connections.
        password_valid = await verify_password_async(
            password, user.password_hash if user is not None else None
        )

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
        async with self._durable_rejection(InvalidActionTokenError):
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
            await self._supersede_active_otps(action_token.user_id, "email_verification", now)
            newly_verified = action_token.user.email_verified_at is None
            if newly_verified:
                action_token.user.email_verified_at = now
                action_token.user.updated_at = now
                await enqueue_outbox_message(
                    self.session,
                    self.settings,
                    logical_key=f"identity:welcome:{action_token.user_id}",
                    category="welcome_verified",
                    recipient_email=action_token.user.email,
                    recipient_name=action_token.user.display_name,
                    template_variables={
                        "account_url": f"{self.settings.public_web_origin.rstrip('/')}/account",
                    },
                    user_id=action_token.user_id,
                    sink_metadata={"purpose": "welcome_verified"},
                )
            verified_at = action_token.user.email_verified_at
            self.repository.add_audit_event(
                "identity.email_verified",
                actor_user_id=action_token.user_id,
                entity_type="user",
                entity_id=action_token.user_id,
            )

        await maybe_dispatch_inline_local_sink(self.session, self.settings)
        assert verified_at is not None
        return verified_at

    async def _supersede_active_otps(
        self, user_id: UUID, purpose: str, now: datetime
    ) -> list[UUID]:
        active_ids = list(
            (
                await self.session.scalars(
                    select(EmailOtpChallenge.id).where(
                        EmailOtpChallenge.user_id == user_id,
                        EmailOtpChallenge.purpose == purpose,
                        EmailOtpChallenge.consumed_at.is_(None),
                        EmailOtpChallenge.superseded_at.is_(None),
                    )
                )
            ).all()
        )
        if active_ids:
            await self.session.execute(
                update(EmailOtpChallenge)
                .where(EmailOtpChallenge.id.in_(active_ids))
                .values(superseded_at=now)
            )
            await self.session.execute(
                update(EmailOutboxMessage)
                .where(
                    EmailOutboxMessage.otp_challenge_id.in_(active_ids),
                    EmailOutboxMessage.status.in_(("pending", "retry_scheduled")),
                )
                .values(
                    status="cancelled",
                    encrypted_payload=None,
                    last_error_code="otp_superseded",
                    last_error_redacted="Superseded by newer challenge or email verification",
                    updated_at=now,
                )
            )
        return active_ids

    async def verify_email_otp(
        self,
        email: str,
        candidate_code: str,
        *,
        expected_user_id: UUID | None = None,
        ticket: str | None = None,
    ) -> datetime:
        """Atomically verify and consume a single-use 6-digit email verification OTP."""
        norm_email = normalize_email(email)
        now = datetime.now(UTC)
        verified_at: datetime | None = None
        error_to_raise: Exception | None = None

        async with self.session.begin():
            user = await self.session.scalar(
                select(User).where(User.email == norm_email).with_for_update()
            )
            if (
                user is None
                or user.status != "active"
                or (expected_user_id is not None and user.id != expected_user_id)
            ):
                self.repository.add_audit_event(
                    "identity.email_otp_rejected",
                    actor_user_id=user.id if user else None,
                    entity_type="user",
                    entity_id=user.id if user else None,
                    metadata={"reason": "account_ineligible_or_mismatch"},
                )
                error_to_raise = InvalidOtpError("Invalid or expired verification code")
            elif user.email_verified_at is not None:
                error_to_raise = InvalidOtpError("Invalid or expired verification code")
            else:
                challenge = await self.session.scalar(
                    select(EmailOtpChallenge)
                    .where(
                        EmailOtpChallenge.user_id == user.id,
                        EmailOtpChallenge.purpose == "email_verification",
                        EmailOtpChallenge.email_normalized == norm_email,
                        EmailOtpChallenge.consumed_at.is_(None),
                        EmailOtpChallenge.superseded_at.is_(None),
                    )
                    .order_by(EmailOtpChallenge.created_at.desc())
                    .limit(1)
                    .with_for_update()
                )
                if challenge is None or challenge.expires_at <= now:
                    self.repository.add_audit_event(
                        "identity.email_otp_rejected",
                        actor_user_id=user.id,
                        entity_type="email_otp_challenge",
                        entity_id=challenge.id if challenge else None,
                        metadata={"reason": "missing_or_expired"},
                    )
                    error_to_raise = InvalidOtpError("Invalid or expired verification code")
                elif challenge.attempt_count >= challenge.max_attempts:
                    self.repository.add_audit_event(
                        "identity.email_otp_locked",
                        actor_user_id=user.id,
                        entity_type="email_otp_challenge",
                        entity_id=challenge.id,
                        metadata={"reason": "max_attempts_exceeded"},
                    )
                    error_to_raise = OtpAttemptsExceededError(
                        "Too many incorrect verification attempts; request a new code"
                    )
                else:
                    matched = verify_otp_hmac(
                        self.settings,
                        expected_digest=challenge.code_digest,
                        user_id=user.id,
                        purpose="email_verification",
                        email_normalized=norm_email,
                        candidate_code=candidate_code,
                    )
                    if not matched:
                        challenge.attempt_count += 1
                        locked_now = challenge.attempt_count >= challenge.max_attempts
                        self.repository.add_audit_event(
                            "identity.email_otp_rejected",
                            actor_user_id=user.id,
                            entity_type="email_otp_challenge",
                            entity_id=challenge.id,
                            metadata={
                                "reason": "code_mismatch",
                                "attempt_count": challenge.attempt_count,
                                "locked": locked_now,
                            },
                        )
                        if locked_now:
                            error_to_raise = OtpAttemptsExceededError(
                                "Too many incorrect verification attempts; request a new code"
                            )
                        else:
                            error_to_raise = InvalidOtpError("Invalid or expired verification code")
                    else:
                        challenge.consumed_at = now
                        await self._supersede_active_otps(user.id, "email_verification", now)
                        await self.repository.revoke_active_action_tokens(
                            user.id, "email_verification", now
                        )
                        user.email_verified_at = now
                        user.updated_at = now
                        verified_at = now
                        await self._apply_submitted_credentials(user, ticket, now)
                        await enqueue_outbox_message(
                            self.session,
                            self.settings,
                            logical_key=f"identity:welcome:{user.id}",
                            category="welcome_verified",
                            recipient_email=user.email,
                            recipient_name=user.display_name,
                            template_variables={
                                "account_url": (
                                    f"{self.settings.public_web_origin.rstrip('/')}/account"
                                ),
                            },
                            user_id=user.id,
                            sink_metadata={"purpose": "welcome_verified"},
                        )
                        self.repository.add_audit_event(
                            "identity.email_verified_via_otp",
                            actor_user_id=user.id,
                            entity_type="user",
                            entity_id=user.id,
                        )

        if error_to_raise is not None:
            raise error_to_raise
        await maybe_dispatch_inline_local_sink(self.session, self.settings)
        assert verified_at is not None
        return verified_at

    async def _apply_submitted_credentials(
        self, user: User, raw_ticket: str | None, now: datetime
    ) -> None:
        """Adopt the password typed when this browser registered the same pending address again."""
        ticket = open_ticket(self.settings, raw_ticket)
        if (
            ticket is None
            or ticket.account_id != user.id
            or not ticket.password_hash
            or ticket.password_hash == user.password_hash
        ):
            return
        roles = set(
            await self.session.scalars(select(UserRole.role).where(UserRole.user_id == user.id))
        )
        if roles != {"traveler"}:
            return
        user.password_hash = ticket.password_hash
        user.display_name = ticket.display_name or user.display_name
        user.tokens_valid_after = now
        await self.repository.revoke_active_sessions(user.id, now)
        self.repository.add_audit_event(
            "identity.pending_registration_completed",
            actor_user_id=user.id,
            entity_type="user",
            entity_id=user.id,
        )

    async def update_pending_email(
        self,
        user_id: UUID,
        current_password: str,
        new_email: str,
        *,
        client_ip: str | None = None,
    ) -> User:
        """Allow an authenticated unverified user to correct a mistyped registration email."""
        norm_new = normalize_email(new_email)
        now = datetime.now(UTC)
        raw_token = generate_action_token()
        token_expires = now + timedelta(minutes=self.settings.email_verification_ttl_minutes)
        raw_otp = generate_numeric_otp(self.settings.email_otp_length)
        otp_expires = now + timedelta(seconds=self.settings.email_otp_expiry_seconds)

        try:
            async with self.session.begin():
                user = await self.repository.get_user_by_id_for_update(user_id)
                if user is None:
                    raise InvalidCredentialsError("Account not found")
                if user.status != "active":
                    raise InactiveAccountError("Account is not active")
                if user.email_verified_at is not None:
                    raise AlreadyVerifiedError("Email is already verified and cannot be replaced")
                if not await verify_password_async(current_password, user.password_hash):
                    raise InvalidCredentialsError("Current password is incorrect")

                existing = await self.repository.get_user_by_email(norm_new)
                if existing is not None and existing.id != user.id:
                    raise DuplicateEmailError("An account with this email already exists")

                user.email = norm_new
                user.updated_at = now
                await self.session.flush()
                await self._supersede_active_otps(user.id, "email_verification", now)
                await self.repository.revoke_active_action_tokens(
                    user.id, "email_verification", now
                )

                action_tok = AuthActionToken(
                    user_id=user.id,
                    purpose="email_verification",
                    token_hash=hash_action_token(raw_token),
                    created_at=now,
                    expires_at=token_expires,
                    requested_ip_hash=hash_client_ip(client_ip),
                )
                self.session.add(action_tok)
                otp_row = EmailOtpChallenge(
                    user_id=user.id,
                    purpose="email_verification",
                    email_normalized=norm_new,
                    code_digest=compute_otp_hmac(
                        self.settings,
                        user_id=user.id,
                        purpose="email_verification",
                        email_normalized=norm_new,
                        code=raw_otp,
                    ),
                    attempt_count=0,
                    max_attempts=self.settings.email_otp_max_attempts,
                    created_at=now,
                    expires_at=otp_expires,
                    requested_ip_hash=hash_client_ip(client_ip),
                )
                self.session.add(otp_row)
                await self.session.flush()
                await enqueue_outbox_message(
                    self.session,
                    self.settings,
                    logical_key=f"identity:verify_otp:{otp_row.id}",
                    category="account_verification_otp",
                    recipient_email=norm_new,
                    recipient_name=user.display_name,
                    template_variables={
                        "otp_code": raw_otp,
                        "expiry_minutes": max(1, self.settings.email_otp_expiry_seconds // 60),
                        "verify_url": f"{self.settings.public_web_origin.rstrip('/')}/verify-email",
                    },
                    expires_at=otp_expires,
                    user_id=user.id,
                    otp_challenge_id=otp_row.id,
                    action_token_id=action_tok.id,
                    sink_metadata={
                        "purpose": "email_verification",
                        "action_url": build_action_url(
                            self.settings, "email_verification", raw_token
                        ),
                        "otp_code": raw_otp,
                        "expires_at_utc": otp_expires.isoformat(),
                    },
                )
                self.repository.add_audit_event(
                    "identity.pending_email_updated",
                    actor_user_id=user.id,
                    entity_type="user",
                    entity_id=user.id,
                )
        except IntegrityError as exc:
            await self.session.rollback()
            raise DuplicateEmailError("An account with this email already exists") from exc

        await maybe_dispatch_inline_local_sink(self.session, self.settings)
        return user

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
        raw_otp = generate_numeric_otp(self.settings.email_otp_length)
        otp_expires_at = now + timedelta(seconds=self.settings.email_otp_expiry_seconds)
        enqueued = False

        async with self.session.begin():
            user = (
                await self.repository.get_user_by_id_for_update(user_id)
                if user_id is not None
                else (
                    await self.session.scalar(
                        select(User).where(User.email == normalize_email(email)).with_for_update()
                    )
                    if email
                    else None
                )
            )
            if user is not None and user.status == "active" and user.email_verified_at is None:
                latest_otp = await self.session.scalar(
                    select(EmailOtpChallenge)
                    .where(
                        EmailOtpChallenge.user_id == user.id,
                        EmailOtpChallenge.purpose == "email_verification",
                    )
                    .order_by(EmailOtpChallenge.created_at.desc())
                    .limit(1)
                )
                cooldown_s = self.settings.email_otp_resend_cooldown_seconds
                if (
                    latest_otp is not None
                    and (now - latest_otp.created_at).total_seconds() < cooldown_s
                ):
                    self.repository.add_audit_event(
                        "identity.email_otp_resend_cooldown",
                        actor_user_id=user.id,
                        entity_type="user",
                        entity_id=user.id,
                    )
                    return False

                await self.repository.revoke_active_action_tokens(
                    user.id, "email_verification", now
                )
                await self._supersede_active_otps(user.id, "email_verification", now)

                action_tok = AuthActionToken(
                    user_id=user.id,
                    purpose="email_verification",
                    token_hash=hash_action_token(raw_token),
                    created_at=now,
                    expires_at=expires_at,
                    requested_ip_hash=hash_client_ip(client_ip),
                )
                self.session.add(action_tok)
                otp_row = EmailOtpChallenge(
                    user_id=user.id,
                    purpose="email_verification",
                    email_normalized=user.email,
                    code_digest=compute_otp_hmac(
                        self.settings,
                        user_id=user.id,
                        purpose="email_verification",
                        email_normalized=user.email,
                        code=raw_otp,
                    ),
                    attempt_count=0,
                    max_attempts=self.settings.email_otp_max_attempts,
                    created_at=now,
                    expires_at=otp_expires_at,
                    requested_ip_hash=hash_client_ip(client_ip),
                )
                self.session.add(otp_row)
                await self.session.flush()
                await enqueue_outbox_message(
                    self.session,
                    self.settings,
                    logical_key=f"identity:verify_otp:{otp_row.id}",
                    category="account_verification_otp",
                    recipient_email=user.email,
                    recipient_name=user.display_name,
                    template_variables={
                        "otp_code": raw_otp,
                        "expiry_minutes": max(1, self.settings.email_otp_expiry_seconds // 60),
                        "verify_url": f"{self.settings.public_web_origin.rstrip('/')}/verify-email",
                    },
                    expires_at=otp_expires_at,
                    user_id=user.id,
                    otp_challenge_id=otp_row.id,
                    action_token_id=action_tok.id,
                    sink_metadata={
                        "purpose": "email_verification",
                        "action_url": build_action_url(
                            self.settings, "email_verification", raw_token
                        ),
                        "otp_code": raw_otp,
                        "expires_at_utc": otp_expires_at.isoformat(),
                    },
                )
                self.repository.add_audit_event(
                    "identity.email_verification_requested",
                    actor_user_id=user.id,
                    entity_type="user",
                    entity_id=user.id,
                )
                enqueued = True

        if enqueued:
            await maybe_dispatch_inline_local_sink(self.session, self.settings)
        return enqueued

    async def request_password_reset(
        self,
        email: str,
        *,
        client_ip: str | None = None,
    ) -> bool:
        now = datetime.now(UTC)
        raw_token = generate_action_token()
        expires_at = now + timedelta(minutes=self.settings.password_reset_ttl_minutes)
        enqueued = False

        async with self.session.begin():
            user = await self.repository.get_user_by_email(normalize_email(email))
            if user is not None and user.status == "active":
                latest = await self.session.scalar(
                    select(func.max(AuthActionToken.created_at)).where(
                        AuthActionToken.user_id == user.id,
                        AuthActionToken.purpose == "password_reset",
                    )
                )
                cooldown_s = self.settings.email_otp_resend_cooldown_seconds
                if latest is not None and (now - latest).total_seconds() < cooldown_s:
                    # The link sent moments ago still works; the caller sees the same notice.
                    return False
                await self.repository.revoke_active_action_tokens(user.id, "password_reset", now)
                action_tok = AuthActionToken(
                    user_id=user.id,
                    purpose="password_reset",
                    token_hash=hash_action_token(raw_token),
                    created_at=now,
                    expires_at=expires_at,
                    requested_ip_hash=hash_client_ip(client_ip),
                )
                self.session.add(action_tok)
                await self.session.flush()
                reset_url = build_action_url(self.settings, "password_reset", raw_token)
                await enqueue_outbox_message(
                    self.session,
                    self.settings,
                    logical_key=f"identity:pw_reset:{action_tok.id}",
                    category="password_reset",
                    recipient_email=user.email,
                    recipient_name=user.display_name,
                    template_variables={
                        "reset_url": reset_url,
                        "expiry_minutes": self.settings.password_reset_ttl_minutes,
                    },
                    expires_at=expires_at,
                    user_id=user.id,
                    action_token_id=action_tok.id,
                    sink_metadata={
                        "purpose": "password_reset",
                        "action_url": reset_url,
                        "expires_at_utc": expires_at.isoformat(),
                    },
                )
                self.repository.add_audit_event(
                    "identity.password_reset_requested",
                    actor_user_id=user.id,
                    entity_type="user",
                    entity_id=user.id,
                )
                enqueued = True

        if enqueued:
            await maybe_dispatch_inline_local_sink(self.session, self.settings)
        return enqueued

    async def reset_password(self, raw_token: str, new_password: str) -> None:
        token_hash = hash_action_token(raw_token)
        now = datetime.now(UTC)
        async with self._durable_rejection(InvalidActionTokenError):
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
            user.password_hash = await hash_password_async(new_password)
            user.tokens_valid_after = now
            user.updated_at = now
            revoked_sessions = await self.repository.revoke_active_sessions(user.id, now)
            local_ts = now.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%d/%m/%Y · %H:%M")
            await enqueue_outbox_message(
                self.session,
                self.settings,
                logical_key=f"identity:pw_changed:reset:{action_token.id}",
                category="password_changed",
                recipient_email=user.email,
                recipient_name=user.display_name,
                template_variables={
                    "trigger_source": "Đặt lại mật khẩu qua liên kết khôi phục",
                    "changed_at_display": f"{local_ts} (UTC+7)",
                },
                user_id=user.id,
                sink_metadata={"purpose": "password_changed"},
            )
            self.repository.add_audit_event(
                "identity.password_reset_completed",
                actor_user_id=user.id,
                entity_type="user",
                entity_id=user.id,
                metadata={"revoked_sessions": revoked_sessions},
            )
        await maybe_dispatch_inline_local_sink(self.session, self.settings)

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
        async with self._durable_rejection(InvalidCredentialsError):
            user = await self.repository.get_user_by_id_for_update(user_id)
            if user is None:
                raise InvalidCredentialsError("Account not found")
            if user.status != "active":
                raise InactiveAccountError("Account is not active")
            if not await verify_password_async(current_password, user.password_hash):
                self.repository.add_audit_event(
                    "identity.password_change_failed",
                    actor_user_id=user.id,
                    entity_type="user",
                    entity_id=user.id,
                    metadata={"reason": "wrong_current_password"},
                )
                raise InvalidCredentialsError("Current password is incorrect")
            if await verify_password_async(new_password, user.password_hash):
                raise PasswordUnchangedError("New password must differ from current password")

            user.password_hash = await hash_password_async(new_password)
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
            local_ts = now.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%d/%m/%Y · %H:%M")
            await enqueue_outbox_message(
                self.session,
                self.settings,
                logical_key=f"identity:pw_changed:self:{user.id}:{now.strftime('%Y%m%d%H%M%S%f')}",
                category="password_changed",
                recipient_email=user.email,
                recipient_name=user.display_name,
                template_variables={
                    "trigger_source": "Đổi mật khẩu trực tiếp trong Tài khoản cá nhân",
                    "changed_at_display": f"{local_ts} (UTC+7)",
                },
                user_id=user.id,
                sink_metadata={"purpose": "password_changed"},
            )
            self.repository.add_audit_event(
                "identity.password_changed",
                actor_user_id=user.id,
                entity_type="user",
                entity_id=user.id,
                metadata={"revoked_prior_sessions": revoked_sessions},
            )

        await maybe_dispatch_inline_local_sink(self.session, self.settings)
        issued_at = _fresh_token_issued_at(user, now)
        return AuthResult(
            access_token=create_access_token(user.id, self.settings, issued_at),
            refresh_token=new_refresh_token,
            user=user,
        )

    @asynccontextmanager
    async def _durable_rejection(self, rejection: type[Exception]) -> AsyncIterator[None]:
        """Run one transaction whose audit entry survives when `rejection` ends it.

        Raised before any other change is made, so committing keeps only the audit record.
        """
        refused: Exception | None = None
        async with self.session.begin():
            try:
                yield
            except rejection as exc:
                refused = exc
        if refused is not None:
            raise refused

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
