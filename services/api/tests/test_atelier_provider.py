"""Mocked installed SDK lifecycle and boundary behavior. No network access."""

import asyncio
from types import SimpleNamespace

import pytest
from google.genai import errors

import app.modules.atelier.ai_provider as module
from app.core.config import Settings
from app.modules.atelier.ai_provider import AIError, GeminiProvider


@pytest.mark.parametrize(
    "case,code",
    [
        ("valid", None),
        ("empty", "ai_invalid_output"),
        ("json", "ai_invalid_output"),
        ("extra", "ai_invalid_output"),
        ("timeout", "ai_timeout_usage_unknown"),
        ("rate", "ai_rate_limited"),
        ("unavailable", "ai_unavailable"),
        ("cancel", "cancel"),
    ],
)
@pytest.mark.asyncio
async def test_sdk_boundary(monkeypatch: pytest.MonkeyPatch, case: str, code: str | None) -> None:
    closed = []
    calls = []

    class AsyncClient:
        models: object

        def __init__(self):
            self.models = self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            closed.append(True)

        async def generate_content(self, **kwargs):
            calls.append(kwargs)
            if case == "timeout":
                raise TimeoutError()
            if case == "rate":
                raise errors.ClientError(429, {"error": {"code": 429, "message": "private"}})
            if case == "unavailable":
                raise errors.ServerError(503, {"error": {"code": 503, "message": "private"}})
            if case == "cancel":
                raise asyncio.CancelledError()
            text = {
                "valid": '{"inferred":{"days":2}}',
                "empty": "",
                "json": "not JSON",
                "extra": '{"inferred":{},"price":123}',
            }[case]
            return SimpleNamespace(text=text, usage_metadata=None)

    monkeypatch.setattr(module.genai, "Client", lambda **kwargs: SimpleNamespace(aio=AsyncClient()))
    settings = Settings(
        _env_file=None,
        environment="test",
        gemini_enabled=True,
        gemini_api_key="TEST-ONLY-PLACEHOLDER",
        gemini_fast_model="test-model",
    )
    if code == "cancel":
        with pytest.raises(asyncio.CancelledError):
            await GeminiProvider(settings).request("extract", {"synthetic_only": True})
    elif code:
        with pytest.raises(AIError, match=code) as caught:
            await GeminiProvider(settings).request("extract", {"synthetic_only": True})
        if case in {"rate", "unavailable"}:
            assert caught.value.http_status == (429 if case == "rate" else 503)
    else:
        result, usage = await GeminiProvider(settings).request("extract", {"synthetic_only": True})
        assert result.model_dump()["inferred"]["days"] == 2
        assert usage.input_tokens is None and usage.output_tokens is None
    assert len(calls) == 1 and closed == [True]


@pytest.mark.asyncio
async def test_real_data_and_production_disabled() -> None:
    settings = Settings(
        _env_file=None,
        gemini_enabled=True,
        gemini_fast_model="test-model",
        gemini_api_key="TEST-ONLY",
    )
    with pytest.raises(AIError, match="ai_privacy_gate"):
        await GeminiProvider(settings).request("extract", {"synthetic_only": False})
