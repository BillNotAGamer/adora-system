"""Password, access-token, action-token, and opaque refresh-token primitives."""

from __future__ import annotations

import asyncio
import hashlib
import secrets
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import Settings
from app.modules.identity.errors import InvalidAccessTokenError

password_hasher = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$NzOEN4620UBp76ssQH7glg$"
    "yaURTgOVgj50Min1hHKGp1GjjD4CklyMj+8I9G0W/pM"
)


@dataclass(frozen=True)
class AccessClaims:
    subject: UUID
    token_id: UUID
    expires_at: datetime
    issued_at: datetime | None = None
    scope: str = "customer"


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password, password_hash)
    except (ValueError, TypeError):
        return False


# Argon2id costs 64 MiB and noticeable CPU per call. Two workers keep request handling responsive
# and cap the memory a burst of sign-ins can take on a small instance; the rest wait their turn.
_password_workers = ThreadPoolExecutor(max_workers=2, thread_name_prefix="adora-argon2")


async def hash_password_async(password: str) -> str:
    return await asyncio.get_running_loop().run_in_executor(
        _password_workers, hash_password, password
    )


async def verify_password_async(password: str, password_hash: str | None) -> bool:
    """Verify off the event loop; a missing account costs the same time as a real one."""
    valid = await asyncio.get_running_loop().run_in_executor(
        _password_workers, verify_password, password, password_hash or DUMMY_PASSWORD_HASH
    )
    return valid and password_hash is not None


def create_access_token(
    user_id: UUID,
    settings: Settings,
    now: datetime | None = None,
    *,
    scope: str = "customer",
) -> str:
    issued_at = now or datetime.now(UTC)
    expires_at = issued_at + timedelta(minutes=settings.access_token_minutes)
    # Encode iat with sub-second float precision so immediate server-side revocation
    # (tokens_valid_after) works deterministically even within the same wall-clock second,
    # while nbf stays floored to whole seconds so tokens are never rejected as immature.
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": issued_at.timestamp(),
        "nbf": int(issued_at.timestamp()),
        "exp": expires_at,
        "jti": str(uuid4()),
        "scope": scope,
    }
    return jwt.encode(
        payload,
        settings.jwt_signing_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str, settings: Settings) -> AccessClaims:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_signing_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={
                "require": ["sub", "iss", "aud", "iat", "nbf", "exp", "jti"],
            },
        )
        subject = UUID(payload["sub"])
        token_id = UUID(payload["jti"])
        issued_at = datetime.fromtimestamp(float(payload["iat"]), UTC)
        expires_at = datetime.fromtimestamp(float(payload["exp"]), UTC)
        raw_scope = payload.get("scope", "customer")
        scope = str(raw_scope) if raw_scope in {"customer", "admin"} else "customer"
    except (InvalidTokenError, KeyError, TypeError, ValueError) as exc:
        raise InvalidAccessTokenError("Invalid access token") from exc
    return AccessClaims(
        subject=subject,
        token_id=token_id,
        expires_at=expires_at,
        issued_at=issued_at,
        scope=scope,
    )


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_action_token() -> str:
    return secrets.token_urlsafe(32)


def hash_action_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_client_ip(client_ip: str | None) -> str | None:
    if not client_ip:
        return None
    return hashlib.sha256(client_ip.strip().encode("utf-8")).hexdigest()[:32]


def summarize_client_label(user_agent: str | None, client_type: str = "web") -> str:
    """Derive a concise, honest client label strictly from the observed User-Agent header."""
    prefix = "Mobile" if client_type == "mobile" else "Web"
    if not user_agent or not user_agent.strip():
        return f"{prefix} session"
    ua = user_agent.lower()
    if "edg/" in ua:
        browser = "Edge"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "chrome/" in ua and "chromium" not in ua:
        browser = "Chrome"
    elif "safari/" in ua and "chrome/" not in ua:
        browser = "Safari"
    elif "okhttp" in ua or "expo" in ua:
        browser = "Expo App"
    else:
        browser = "Browser"

    if "iphone" in ua or "ipad" in ua:
        platform = "iOS"
    elif "android" in ua:
        platform = "Android"
    elif "windows" in ua:
        platform = "Windows"
    elif "mac os x" in ua or "macintosh" in ua:
        platform = "macOS"
    elif "linux" in ua:
        platform = "Linux"
    else:
        platform = ""

    label = f"{prefix} · {browser} ({platform})" if platform else f"{prefix} · {browser}"
    return label[:80]
