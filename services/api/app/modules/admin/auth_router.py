"""Dedicated administrative authentication routes with isolated session scope."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domain.models.identity import RefreshSession
from app.infrastructure.database import get_session
from app.infrastructure.rate_limit import (
    AuthRateLimiter,
    RateLimitExceeded,
    RateLimitUnavailable,
)
from app.modules.admin.dependencies import (
    AdminPrincipal,
    get_current_admin,
    resolve_user_admin_roles_and_permissions,
)
from app.modules.identity.repository import IdentityRepository
from app.modules.identity.security import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    perform_dummy_password_check,
    summarize_client_label,
    verify_password,
)
from app.modules.identity.service import privacy_preserving_login_subject

router = APIRouter(prefix="/admin/auth", tags=["admin-authentication"])

ADMIN_COOKIE_NAME = "adora_admin_refresh"
ADMIN_COOKIE_PATH = "/api/v1/admin/auth"


class AdminStrictDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AdminLoginRequest(AdminStrictDTO):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)
    client_type: Literal["web", "api"] = "web"

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class AdminRefreshRequest(AdminStrictDTO):
    refresh_token: SecretStr | None = None
    client_type: Literal["web", "api"] = "web"


class AdminLogoutRequest(AdminStrictDTO):
    refresh_token: SecretStr | None = None


class AdminStaffProfileResponse(BaseModel):
    id: UUID
    email: EmailStr
    display_name: str
    status: str
    admin_roles: list[str]
    permissions: list[str]


class AdminTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    refresh_token: str | None = None
    staff: AdminStaffProfileResponse


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _client_label(request: Request) -> str:
    ua = request.headers.get("x-adora-client-ua") or request.headers.get("user-agent")
    return f"Admin · {summarize_client_label(ua, 'web')}"[:80]


async def _enforce_rate_limit(action: str, subject: str, limit: int, settings: Settings) -> None:
    try:
        await AuthRateLimiter(settings).consume(action, subject, limit)
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many administrative authentication attempts",
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except RateLimitUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Administrative rate limiter unavailable",
        ) from exc


def _set_admin_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=ADMIN_COOKIE_NAME,
        value=token,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        path=ADMIN_COOKIE_PATH,
    )


def _resolve_admin_refresh_token(
    request: Request, body_token: str | None, settings: Settings
) -> str:
    if body_token:
        return body_token
    cookie_token = request.cookies.get(ADMIN_COOKIE_NAME)
    if cookie_token:
        origin = request.headers.get("origin")
        if origin not in settings.cors_origins:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin not allowed")
        return cookie_token
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Administrative refresh token required",
    )


@router.post("/login", response_model=AdminTokenResponse)
async def admin_login(
    payload: AdminLoginRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AdminTokenResponse:
    settings = get_settings()
    subject = privacy_preserving_login_subject(str(payload.email), _client_ip(request))
    await _enforce_rate_limit("admin-login", subject, settings.login_rate_limit, settings)

    password = payload.password.get_secret_value()
    now = datetime.now(UTC)

    async with session.begin():
        repo = IdentityRepository(session)
        user = await repo.get_user_by_email(str(payload.email).lower())
        pw_ok = False
        if user is None:
            perform_dummy_password_check(password)
        else:
            pw_ok = verify_password(password, user.password_hash)

        if user is None or not pw_ok:
            repo.add_audit_event(
                "admin.login_failed",
                actor_user_id=user.id if user else None,
                entity_type="admin_auth",
                entity_id=user.id if user else None,
                metadata={"reason": "invalid_credentials"},
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid administrative credentials",
            )

        if user.status != "active":
            repo.add_audit_event(
                "admin.login_rejected",
                actor_user_id=user.id,
                entity_type="admin_auth",
                entity_id=user.id,
                metadata={"reason": "inactive_account"},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Staff account is not active",
            )

        base_roles = {role.role for role in user.roles}
        admin_roles, perms = await resolve_user_admin_roles_and_permissions(session, user.id)
        if "admin" not in base_roles or not admin_roles or not perms:
            repo.add_audit_event(
                "admin.login_rejected",
                actor_user_id=user.id,
                entity_type="admin_auth",
                entity_id=user.id,
                metadata={"reason": "not_authorized_staff"},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrative privilege required",
            )

        raw_refresh = generate_refresh_token()
        session.add(
            RefreshSession(
                user_id=user.id,
                token_hash=hash_refresh_token(raw_refresh),
                expires_at=now + timedelta(days=settings.refresh_token_days),
                client_label=_client_label(request),
                last_used_at=now,
                session_scope="admin",
            )
        )
        repo.add_audit_event(
            "admin.login_succeeded",
            actor_user_id=user.id,
            entity_type="admin_auth",
            entity_id=user.id,
            metadata={"admin_roles": list(admin_roles)},
        )

        issued_at = (
            user.tokens_valid_after + timedelta(microseconds=1000)
            if user.tokens_valid_after is not None and now <= user.tokens_valid_after
            else now
        )
        access_token = create_access_token(user.id, settings, issued_at, scope="admin")
        staff_profile = AdminStaffProfileResponse(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            status=user.status,
            admin_roles=list(admin_roles),
            permissions=sorted(perms),
        )

    if payload.client_type == "web":
        _set_admin_cookie(response, raw_refresh, settings)
    return AdminTokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_minutes * 60,
        refresh_token=raw_refresh if payload.client_type == "api" else None,
        staff=staff_profile,
    )


@router.post("/refresh", response_model=AdminTokenResponse)
async def admin_refresh(
    payload: AdminRefreshRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AdminTokenResponse:
    settings = get_settings()
    body_token = payload.refresh_token.get_secret_value() if payload.refresh_token else None
    raw_token = _resolve_admin_refresh_token(request, body_token, settings)
    await _enforce_rate_limit(
        "admin-refresh",
        f"{_client_ip(request)}:{raw_token[:16]}",
        settings.refresh_rate_limit,
        settings,
    )

    now = datetime.now(UTC)
    token_hash = hash_refresh_token(raw_token)
    async with session.begin():
        repo = IdentityRepository(session)
        row = await repo.get_refresh_session_for_update(token_hash)
        if row is None or row.session_scope != "admin":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid administrative refresh token",
            )
        if row.revoked_at is not None:
            await repo.revoke_active_sessions(row.user_id, now)
            repo.add_audit_event(
                "admin.refresh_reuse_detected",
                actor_user_id=row.user_id,
                entity_type="refresh_session",
                entity_id=row.id,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid administrative refresh token",
            )
        if row.expires_at <= now:
            row.revoked_at = now
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Administrative session expired",
            )
        user = row.user
        base_roles = {role.role for role in user.roles}
        admin_roles, perms = await resolve_user_admin_roles_and_permissions(session, user.id)
        if user.status != "active" or "admin" not in base_roles or not admin_roles or not perms:
            row.revoked_at = now
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrative privilege revoked",
            )

        row.revoked_at = now
        row.last_used_at = now
        rotated = generate_refresh_token()
        session.add(
            RefreshSession(
                user_id=user.id,
                token_hash=hash_refresh_token(rotated),
                expires_at=now + timedelta(days=settings.refresh_token_days),
                client_label=_client_label(request),
                last_used_at=now,
                session_scope="admin",
            )
        )
        issued_at = (
            user.tokens_valid_after + timedelta(microseconds=1000)
            if user.tokens_valid_after is not None and now <= user.tokens_valid_after
            else now
        )
        access_token = create_access_token(user.id, settings, issued_at, scope="admin")
        staff_profile = AdminStaffProfileResponse(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            status=user.status,
            admin_roles=list(admin_roles),
            permissions=sorted(perms),
        )

    if payload.client_type == "web":
        _set_admin_cookie(response, rotated, settings)
    return AdminTokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_minutes * 60,
        refresh_token=rotated if payload.client_type == "api" else None,
        staff=staff_profile,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def admin_logout(
    payload: AdminLogoutRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    settings = get_settings()
    body_token = payload.refresh_token.get_secret_value() if payload.refresh_token else None
    cookie_token = request.cookies.get(ADMIN_COOKIE_NAME)
    raw = body_token or cookie_token
    if raw:
        now = datetime.now(UTC)
        async with session.begin():
            repo = IdentityRepository(session)
            row = await repo.get_refresh_session_for_update(hash_refresh_token(raw))
            if row is not None and row.session_scope == "admin" and row.revoked_at is None:
                row.revoked_at = now
                repo.add_audit_event(
                    "admin.logout",
                    actor_user_id=row.user_id,
                    entity_type="refresh_session",
                    entity_id=row.id,
                )
    response.delete_cookie(
        ADMIN_COOKIE_NAME,
        path=ADMIN_COOKIE_PATH,
        secure=settings.auth_cookie_secure,
        httponly=True,
        samesite=settings.auth_cookie_samesite,
    )


@router.get("/me", response_model=AdminStaffProfileResponse)
async def admin_me(
    admin: Annotated[AdminPrincipal, Depends(get_current_admin)],
) -> AdminStaffProfileResponse:
    return AdminStaffProfileResponse(
        id=admin.user.id,
        email=admin.user.email,
        display_name=admin.user.display_name,
        status=admin.user.status,
        admin_roles=list(admin.admin_roles),
        permissions=sorted(admin.permissions),
    )
