"""Real SDK conversion against HTTPX MockTransport. Network connections are forbidden."""

import json
import socket
from typing import Any

import httpx
import pytest
from google import genai
from google.genai import types
from pydantic import ValidationError

import app.modules.atelier.ai_provider as module
from app.core.config import Settings
from app.modules.atelier.ai_provider import SYSTEM, AIError, GeminiProvider
from app.modules.atelier.provider_schema import provider_schema
from app.modules.atelier.schemas import Extraction, ModelPlan
from scripts.smoke_gemini import smoke_cases

MODELS = {"extract": "gemini-3.5-flash-lite", "plan": "gemini-3.8-flash"}
VALID_STOP = {
    "place_id": "00000000-0000-0000-0000-000000000101",
    "day": 1,
    "start_minute": 540,
    "end_minute": 600,
}


def install(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
    original = genai.Client

    def client(**kwargs: Any) -> Any:
        kwargs["http_options"].async_client_args["transport"] = httpx.MockTransport(handler)
        return original(**kwargs)

    monkeypatch.setattr(module.genai, "Client", client)

    def denied(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Offline test attempted a socket connection")

    monkeypatch.setattr(socket.socket, "connect", denied)


def settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        gemini_enabled=True,
        gemini_api_key="TEST-ONLY-NOT-A-KEY",
        gemini_fast_model=MODELS["extract"],
        gemini_planner_model=MODELS["plan"],
    )


@pytest.mark.parametrize("operation", ["extract", "plan"])
@pytest.mark.asyncio
async def test_actual_sdk_wire_contract(monkeypatch: pytest.MonkeyPatch, operation: str) -> None:
    captured = []
    payload = next(case[3] for case in smoke_cases(settings()) if case[1] == operation)

    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        captured.append(body)
        assert request.url.path.endswith(MODELS[operation] + ":generateContent")
        cfg = body["generationConfig"]
        assert bool(
            body["contents"][0]["parts"][0]["text"] == json.dumps(payload, ensure_ascii=False)
        )
        assert body["systemInstruction"]["parts"][0]["text"] == SYSTEM
        assert cfg["maxOutputTokens"] == 2048 and cfg["temperature"] == 0
        assert cfg["responseMimeType"] == "application/json"
        rendered = json.dumps(cfg["responseSchema"])
        for keyword in (
            "exclusiveMaximum",
            "exclusiveMinimum",
            "$ref",
            "$defs",
            "additionalProperties",
            "additional_properties",
            "default",
            "anyOf",
        ):
            if operation == "plan" or keyword not in {
                "additionalProperties",
                "additional_properties",
            }:
                assert keyword not in rendered
        output = {"inferred": {"days": 2}} if operation == "extract" else {"stops": [VALID_STOP]}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [{"text": json.dumps(output)}]}}
                ],
                "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 30},
            },
            request=request,
        )

    install(monkeypatch, handler)
    result, usage = await GeminiProvider(settings()).request(operation, payload)
    assert result and len(captured) == 1 and usage.http_status == 200
    assert usage.input_tokens == 100 and usage.output_tokens == 30


@pytest.mark.asyncio
async def test_historical_planner_fails_before_dispatch(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(True)
        raise AssertionError("Historical schema must fail before mock dispatch")

    install(monkeypatch, handler)
    client = genai.Client(
        api_key="TEST-ONLY",
        http_options=types.HttpOptions(
            async_client_args={}, retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )
    with pytest.raises(ValidationError) as failure:
        async with client.aio as aio:
            await aio.models.generate_content(
                model=MODELS["plan"],
                contents="TEST ONLY",
                config=types.GenerateContentConfig(response_schema=ModelPlan),
            )
    assert not calls
    paths = [str(item["loc"]) for item in failure.value.errors()]
    assert any("exclusiveMaximum" in path for path in paths)
    assert any("exclusiveMinimum" in path for path in paths)


@pytest.mark.parametrize(
    "status,code",
    [
        (400, "ai_request_rejected"),
        (401, "ai_authentication_failed"),
        (403, "ai_access_denied"),
        (404, "ai_model_unavailable"),
        (429, "ai_rate_limited"),
        (503, "ai_unavailable"),
    ],
)
@pytest.mark.asyncio
async def test_http_failures_are_safe(
    monkeypatch: pytest.MonkeyPatch, status: int, code: str
) -> None:
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(True)
        return httpx.Response(
            status, json={"error": {"code": status, "message": "PRIVATE_BODY"}}, request=request
        )

    install(monkeypatch, handler)
    with pytest.raises(AIError) as caught:
        await GeminiProvider(settings()).request("extract", {"synthetic_only": True})
    assert caught.value.code == code and caught.value.stage == "http_response"
    assert caught.value.http_status == status and len(calls) == 1
    assert "PRIVATE_BODY" not in str(caught.value)


@pytest.mark.parametrize(
    "text",
    [
        "not-json",
        '{"stops":[]}',
        json.dumps({"stops": [dict(VALID_STOP, price=10)]}),
        json.dumps({"stops": [dict(VALID_STOP, place_id="not-a-uuid")]}),
        json.dumps({"stops": [dict(VALID_STOP, start_minute=1440)]}),
    ],
)
@pytest.mark.asyncio
async def test_strict_internal_validation_preserved(
    monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]}, request=request
        )

    install(monkeypatch, handler)
    with pytest.raises(AIError) as caught:
        await GeminiProvider(settings()).request("plan", {"synthetic_only": True})
    assert caught.value.code == "ai_invalid_output"
    assert caught.value.stage == "pydantic_validation" and caught.value.http_status == 200


@pytest.mark.asyncio
async def test_http_body_decoding_failure_retains_status(monkeypatch: pytest.MonkeyPatch) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not json", request=request)

    install(monkeypatch, handler)
    with pytest.raises(AIError) as caught:
        await GeminiProvider(settings()).request("extract", {"synthetic_only": True})
    assert caught.value.stage == "response_decoding" and caught.value.http_status == 200


def test_transfer_field_coverage_and_internal_extra_forbid() -> None:
    fast = provider_schema("extract")
    assert fast.properties and fast.properties["inferred"].properties
    assert set(fast.properties["inferred"].properties) == set(
        Extraction.model_fields["inferred"].annotation.model_fields
    )
    transfer = provider_schema("plan")
    assert isinstance(transfer, types.Schema) and transfer.properties
    assert transfer.properties["stops"].items.properties
    assert set(transfer.properties["stops"].items.properties) == {
        "place_id",
        "day",
        "start_minute",
        "end_minute",
    }
    with pytest.raises(ValidationError):
        Extraction.model_validate({"inferred": {}, "price": 1})


@pytest.mark.asyncio
async def test_local_schema_error_has_pretransport_stage(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(True)
        raise AssertionError("Pretransport failure must not dispatch")

    install(monkeypatch, handler)
    monkeypatch.setattr(module, "provider_schema", lambda operation: ModelPlan)
    with pytest.raises(AIError) as caught:
        await GeminiProvider(settings()).request("plan", {"synthetic_only": True})
    assert not calls
    assert caught.value.stage == "schema_conversion_or_serialization"
    assert caught.value.code == "ai_request_invalid" and caught.value.http_status is None


@pytest.mark.asyncio
async def test_transport_failure_has_no_invented_http_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadError("PRIVATE_NETWORK_MESSAGE")

    install(monkeypatch, handler)
    with pytest.raises(AIError) as caught:
        await GeminiProvider(settings()).request("plan", {"synthetic_only": True})
    assert caught.value.stage == "transport" and caught.value.http_status is None
    assert "PRIVATE_NETWORK_MESSAGE" not in str(caught.value)
