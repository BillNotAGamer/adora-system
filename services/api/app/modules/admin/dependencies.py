"""Server-enforced administrative authentication, live RBAC, and audit helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.models.admin_ops import AdminRole, StaffRoleAssignment
from app.domain.models.governance import AuditLog
from app.domain.models.identity import User
from app.infrastructure.database import get_session
from app.modules.admin.permissions import (
    ALL_ADMIN_PERMISSION_SET,
    effective_role_permissions,
    redact_audit_metadata,
)
from app.modules.identity.dependencies import bearer_scheme
from app.modules.identity.errors import InvalidAccessTokenError
from app.modules.identity.repository import IdentityRepository
from app.modules.identity.security import AccessClaims, decode_access_token


@dataclass(frozen=True)
class AdminPrincipal:
    user: User
    admin_roles: tuple[str, ...]
    permissions: frozenset[str]
    claims: AccessClaims
    request_id: str | None = None


async def resolve_user_admin_roles_and_permissions(
    session: AsyncSession,
    user_id: UUID,
) -> tuple[tuple[str, ...], frozenset[str]]:
    rows = (
        await session.execute(
            select(AdminRole.code, AdminRole.permissions)
            .join(StaffRoleAssignment, StaffRoleAssignment.role_code == AdminRole.code)
            .where(
                StaffRoleAssignment.user_id == user_id,
                StaffRoleAssignment.revoked_at.is_(None),
            )
            .order_by(AdminRole.code.asc())
        )
    ).all()
    role_codes: list[str] = []
    perms: set[str] = set()
    for code, perm_list in rows:
        code_str = str(code)
        role_codes.append(code_str)
        if isinstance(perm_list, list):
            for p in effective_role_permissions(code_str, perm_list):
                if p in ALL_ADMIN_PERMISSION_SET:
                    perms.add(p)
    return tuple(role_codes), frozenset(perms)


async def get_current_admin(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AdminPrincipal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrative authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        claims = decode_access_token(credentials.credentials, get_settings())
    except InvalidAccessTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired administrative token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    # Reject customer-scoped tokens even if the user happens to also have an admin role.
    if claims.scope != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative session scope required",
        )

    async with session.begin():
        user = await IdentityRepository(session).get_user_by_id(claims.subject)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid administrative token",
            )
        if user.status != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Staff account is suspended or inactive",
            )
        if (
            user.tokens_valid_after is not None
            and claims.issued_at is not None
            and claims.issued_at < user.tokens_valid_after
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Administrative token has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )
        base_roles = {role.role for role in user.roles}
        if "admin" not in base_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Staff privilege required",
            )
        admin_roles, permissions = await resolve_user_admin_roles_and_permissions(session, user.id)
        if not admin_roles or not permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No active administrative role assigned",
            )

    req_id = getattr(request.state, "request_id", None)
    return AdminPrincipal(
        user=user,
        admin_roles=admin_roles,
        permissions=permissions,
        claims=claims,
        request_id=str(req_id) if req_id else None,
    )


def require_admin_permission(*required_permissions: str):  # type: ignore[no-untyped-def]
    """Deny-by-default dependency enforcing live server-side permissions."""

    async def dependency(
        admin: Annotated[AdminPrincipal, Depends(get_current_admin)],
    ) -> AdminPrincipal:
        if not all(perm in admin.permissions for perm in required_permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {', '.join(required_permissions)}",
            )
        return admin

    return dependency


def record_admin_audit(
    session: AsyncSession,
    admin: AdminPrincipal,
    *,
    action: str,
    entity_type: str,
    entity_id: UUID | None = None,
    outcome: str = "succeeded",
    reason: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    """Append a redacted, correlation-tagged administrative audit entry inside the active tx."""
    meta: dict[str, Any] = {
        "actor_roles": list(admin.admin_roles),
        "outcome": outcome,
    }
    if admin.request_id:
        meta["request_id"] = admin.request_id
    if reason:
        meta["reason"] = reason[:300]
    if before is not None:
        meta["before"] = redact_audit_metadata(before)
    if after is not None:
        meta["after"] = redact_audit_metadata(after)
    if extra:
        meta["details"] = redact_audit_metadata(extra)

    session.add(
        AuditLog(
            actor_user_id=admin.user.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            event_metadata=meta,
        )
    )
