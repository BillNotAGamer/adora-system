"""R2 ordering, accounting and basic-request serialization without network calls."""

import json
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest

from app.modules.atelier.ai_provider import Usage
from app.modules.atelier.schemas import Extraction, ModelPlan, Preferences
from scripts import smoke_gemini_r2 as r2
from tests.test_gemini_serialization import install, settings


@pytest.mark.parametrize("basic_success", [True, False])
@pytest.mark.asyncio
async def test_budget_and_independent_planner(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, basic_success: bool
) -> None:
    called = []

    async def basic(_settings):
        called.append("basic")
        return {"inference_success": basic_success, "http_status": 200 if basic_success else 400}

    class Fake:
        def __init__(self, _settings):
            pass

        async def request(self, operation, payload):
            called.append(operation)
            if operation == "extract":
                output = Extraction(inferred=Preferences(days=2, travelers=2, budget_vnd=4000000))
            else:
                output = ModelPlan.model_validate_json(
                    json.dumps(
                        {
                            "stops": [
                                {
                                    "place_id": p,
                                    "day": i + 1,
                                    "start_minute": 540,
                                    "end_minute": 600,
                                }
                                for i, p in enumerate(payload["candidate_ids"])
                            ]
                        }
                    )
                )
            return output, Usage("fake", 10, 20, 5, 200)

    monkeypatch.setattr(r2, "basic", basic)
    monkeypatch.setattr(r2, "GeminiProvider", Fake)
    monkeypatch.setattr(r2.logging, "disable", lambda level: None)
    ledger = tmp_path / "r2.json"
    await r2.run(ledger, settings())
    data = json.loads(ledger.read_text())
    assert called == (["basic", "extract", "plan"] if basic_success else ["basic", "plan"])
    assert data["reserved_calls"] == (3 if basic_success else 2)
    assert data["results"][-1]["purpose"] == "PLANNER_structured"
    assert data["results"][-1]["allowlist_valid"]
    with pytest.raises(ValueError):
        await r2.run(ledger, settings())


def test_no_approval_never_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    execute = AsyncMock(side_effect=AssertionError("No new approval"))
    monkeypatch.setattr(r2, "run", execute)
    monkeypatch.setattr("sys.argv", ["smoke_gemini_r2.py"])
    monkeypatch.delenv("ADORA_PE02L_R2", raising=False)
    with pytest.raises(SystemExit):
        r2.main()
    execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_basic_has_no_structured_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        config = body["generationConfig"]
        assert "responseSchema" not in config and "responseMimeType" not in config
        assert config["maxOutputTokens"] == 2048
        calls.append(True)
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "Synthetic response."}]}}],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 4},
            },
            request=request,
        )

    install(monkeypatch, handler)
    result = await r2.basic(settings())
    assert calls == [True] and result["http_status"] == 200 and result["inference_success"]
