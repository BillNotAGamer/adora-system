"""Tests for server-to-server origin authentication and API docs hiding in demo mode."""

from __future__ import annotations

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.main import create_app


def test_origin_auth_settings_fail_closed_without_strong_secret() -> None:
    with pytest.raises(ValidationError, match="ADORA_ORIGIN_AUTH_SECRET"):
        Settings(_env_file=None, origin_auth_required=True)

    with pytest.raises(ValidationError, match="ADORA_ORIGIN_AUTH_SECRET"):
        Settings(_env_file=None, origin_auth_required=True, origin_auth_secret="short")  # type: ignore[arg-type]

    cfg = Settings(
        _env_file=None,
        origin_auth_required=True,
        origin_auth_secret="a" * 40,  # type: ignore[arg-type]
    )
    assert cfg.origin_auth_required is True


@pytest.mark.asyncio
async def test_origin_auth_middleware_enforces_constant_time_token_and_hides_docs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "adora-instructor-demo-origin-secret-0123456789abcdef"
    monkeypatch.setenv("ADORA_ORIGIN_AUTH_REQUIRED", "true")
    monkeypatch.setenv("ADORA_ORIGIN_AUTH_SECRET", secret)
    monkeypatch.setenv("ADORA_DISABLE_API_DOCS", "true")
    get_settings.cache_clear()

    try:
        secured_app = create_app()
        assert secured_app.docs_url is None
        assert secured_app.redoc_url is None
        assert secured_app.openapi_url is None

        transport = httpx.ASGITransport(app=secured_app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1:8160"
        ) as client:
            # Direct local loopback health without proxy forwarding headers succeeds
            direct_health = await client.get("/api/v1/health")
            assert direct_health.status_code == 200

            # Proxied/tunneled health request without token is rejected with 403
            tunneled_health = await client.get(
                "/api/v1/health",
                headers={"X-Forwarded-For": "203.0.113.10"},
            )
            assert tunneled_health.status_code == 403

            # Protected API endpoint without origin token -> 403
            missing = await client.get("/api/v1/concierge/status")
            assert missing.status_code == 403
            assert missing.json()["error"]["code"] == "origin_auth_required"

            # Wrong token -> 403
            wrong = await client.get(
                "/api/v1/concierge/status",
                headers={"X-Adora-Origin-Token": "wrong-secret-0123456789abcdef0123456789"},
            )
            assert wrong.status_code == 403
            assert wrong.json()["error"]["code"] == "origin_auth_invalid"

            # Valid token -> passes origin auth (reaches route; /docs stays 404)
            docs = await client.get("/docs", headers={"X-Adora-Origin-Token": secret})
            assert docs.status_code == 404
            openapi = await client.get("/openapi.json", headers={"X-Adora-Origin-Token": secret})
            assert openapi.status_code == 404
            ok_health = await client.get(
                "/api/v1/health",
                headers={
                    "X-Forwarded-For": "203.0.113.10",
                    "X-Adora-Origin-Token": secret,
                },
            )
            assert ok_health.status_code == 200
    finally:
        get_settings.cache_clear()
