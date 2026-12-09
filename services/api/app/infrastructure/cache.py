"""Pooled Redis connection helpers with explicit TLS verification for Upstash/cloud Redis."""

from __future__ import annotations

import asyncio
from typing import Any

from redis.asyncio import Redis

from app.core.config import get_settings

_POOLED_CLIENTS: dict[tuple[int, str, bool], Redis] = {}


def _build_redis_kwargs(redis_url: str, *, decode_responses: bool) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "decode_responses": decode_responses,
        "socket_connect_timeout": 5.0,
        "socket_timeout": 5.0,
        "max_connections": 10,
        "health_check_interval": 30,
        "retry_on_timeout": False,
    }
    if redis_url.strip().lower().startswith("rediss://"):
        kwargs["ssl_cert_reqs"] = "required"
    return kwargs


def get_redis_client(
    redis_url: str | None = None,
    *,
    decode_responses: bool = False,
) -> Redis:
    """Return a pooled async Redis client scoped to the current event loop and URL."""
    url = (redis_url or get_settings().redis_url).strip()
    loop_id = id(asyncio.get_running_loop())
    cache_key = (loop_id, url, decode_responses)
    client = _POOLED_CLIENTS.get(cache_key)
    if client is None:
        client = Redis.from_url(url, **_build_redis_kwargs(url, decode_responses=decode_responses))
        _POOLED_CLIENTS[cache_key] = client
    return client


async def close_redis_clients() -> None:
    """Gracefully close all pooled Redis clients on application shutdown."""
    clients = list(_POOLED_CLIENTS.values())
    _POOLED_CLIENTS.clear()
    for client in clients:
        try:
            await client.aclose()
        except Exception:
            continue


async def check_redis() -> None:
    """Verify Redis connectivity over the pooled TLS-aware client."""
    client = get_redis_client(decode_responses=False)
    await client.ping()
