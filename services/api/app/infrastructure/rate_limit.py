"""Atomic Redis-backed protection for sensitive authentication operations."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from fastapi import HTTPException, Request, status
from redis.exceptions import RedisError

from app.core.config import Settings, get_settings
from app.infrastructure.cache import get_redis_client

INCREMENT_SCRIPT = """
local value = redis.call('INCR', KEYS[1])
if value == 1 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
return {value, ttl}
"""


class RateLimitUnavailable(RuntimeError):
    """Redis failed; sensitive operations fail closed instead of bypassing protection."""


@dataclass(frozen=True)
class RateLimitExceeded(RuntimeError):
    retry_after: int


class AuthRateLimiter:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def consume(
        self, action: str, subject: str, limit: int, *, window_seconds: int | None = None
    ) -> None:
        digest = hashlib.sha256(subject.encode("utf-8")).hexdigest()
        key = f"adora:auth-rate:{action}:{digest}"
        client = get_redis_client(self.settings.redis_url, decode_responses=True)
        try:
            result = await client.eval(  # type: ignore[misc]
                INCREMENT_SCRIPT,
                1,
                key,
                str(window_seconds or self.settings.auth_rate_window_seconds),
            )
            count, ttl = int(result[0]), max(int(result[1]), 1)
        except (RedisError, OSError, TypeError, ValueError) as exc:
            raise RateLimitUnavailable("Authentication rate limiting is unavailable") from exc
        if count > limit:
            raise RateLimitExceeded(retry_after=ttl)


async def limit_anonymous_compute(request: Request) -> None:
    """Bound the expensive endpoints a visitor can call before signing in.

    The allowance is per visitor address and deliberately roomy, so a whole classroom behind one
    connection can plan trips at the same time.
    """
    if request.method != "POST":
        return
    settings = get_settings()
    host = request.client.host if request.client else "unknown"
    try:
        await AuthRateLimiter(settings).consume(
            "anonymous-compute", host, settings.anonymous_compute_rate_limit
        )
    except RateLimitExceeded as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "rate_limited",
                "message_vi": "Bạn thao tác hơi nhanh. Vui lòng đợi một lát rồi thử lại.",
            },
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except RateLimitUnavailable as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "protection_unavailable",
                "message_vi": "Dịch vụ đang bận. Vui lòng thử lại sau ít phút.",
            },
        ) from exc
