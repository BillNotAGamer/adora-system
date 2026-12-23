"""Real SDK serialization without sockets; geographic review and consent invariants."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.modules.atelier.ai_provider import AIError, GeminiProvider
from app.modules.demo_planning import smart
from app.modules.demo_planning.intent import interpret, recommend, reserve
from app.modules.demo_planning.intent_schemas import (
    OPERATION,
    IntentInterpretation,
    IntentRecommendation,
    IntentTransfer,
)
from app.modules.demo_planning.knowledge import load, load_verified
from app.modules.demo_planning.smart_schemas import SmartRequest
from scripts.smoke_intent import create_ledger
from tests.test_gemini_serialization import install

WORKSPACE = Path(__file__).resolve().parents[3].parent / "adora-data-workspace"


def _load_workspace() -> Any:
    return load_verified()


OUTPUT: dict[str, Any] = {
    "ranked": [{"intent": "nature", "weight": 100}, {"intent": "relaxation", "weight": 65}],
    "pace": "balanced",
    "comfort": "rest",
    "explanation": "rest-priority",
}


def body(consent: bool = True) -> IntentRecommendation:
    return IntentRecommendation(
        survey=SmartRequest(
            destination_id="wikidata:Q1359941", start_date="2026-12-10", intents=["culture"]
        ),
        consent=consent,
    )


def configured(tmp_path: Path) -> Settings:
    path = tmp_path / "intent-ledger.json"
    create_ledger(path, "gemini-3.5-flash-lite")
    return Settings(
        _env_file=None,
        environment="test",
        gemini_enabled=True,
        intent_ai_enabled=True,
        intent_ai_ledger=path,
        gemini_api_key="TEST-ONLY-NOT-A-KEY",
        gemini_fast_model="gemini-3.5-flash-lite",
    )


async def test_sdk_intent_payload_is_allowlisted_and_drives_local_ranking(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = configured(tmp_path)
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        data = json.loads(request.content)
        sent = json.loads(data["contents"][0]["parts"][0]["text"])
        assert set(sent) == {"contract", "preferences", "consent", "synthetic_only"}
        assert set(sent["preferences"]) == {"interests", "days", "pace", "budget", "party_size"}
        assert "osm:" not in json.dumps(sent) and "2026-12-10" not in json.dumps(sent)
        assert data["generationConfig"]["maxOutputTokens"] == 2048
        assert request.url.path.endswith("gemini-3.5-flash-lite:generateContent")
        return httpx.Response(
            200,
            request=request,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [{"text": json.dumps(OUTPUT)}]}}
                ],
                "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 30},
            },
        )

    install(monkeypatch, handler)
    knowledge = _load_workspace()
    result = await recommend(body(), knowledge, settings)
    assert result["mode"] == "live-ai-assisted-intent"
    assert result["effective_intents"] == ["nature", "relaxation"]
    assert (
        result["recommendation"]["ranked"]
        != smart.recommendations(body().survey, knowledge)["ranked"]
    )
    assert len(calls) == 1
    assert len(json.loads(settings.intent_ai_ledger.read_text())["calls"]) == 1  # type: ignore[union-attr]


async def test_no_consent_or_disabled_never_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = configured(tmp_path)

    async def denied(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No provider call authorized")

    monkeypatch.setattr(GeminiProvider, "request", denied)
    assert (await interpret(body(False), settings))[1:] == (
        "deterministic-preview",
        "consent-not-given",
    )
    assert (await interpret(body(), settings.model_copy(update={"intent_ai_enabled": False})))[
        1:
    ] == ("deterministic-preview", "intent-provider-disabled")


@pytest.mark.parametrize("status", [400, 403, 404, 429, 503])
async def test_provider_failure_falls_back_without_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    settings = configured(tmp_path)
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(
            status, request=request, json={"error": {"code": status, "message": "TEST"}}
        )

    install(monkeypatch, handler)
    result = await interpret(body(), settings)
    assert result[1] == "deterministic-preview" and len(calls) == 1


@pytest.mark.parametrize(
    "output",
    [
        {**OUTPUT, "destinations": ["invented"]},
        {**OUTPUT, "ranked": [{"intent": "<script>", "weight": 50}]},
        {**OUTPUT, "ranked": OUTPUT["ranked"] * 2},
        {**OUTPUT, "price": 0},
        {**OUTPUT, "pace": "active"},
    ],
)
async def test_untrusted_output_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: Any
) -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            request=request,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [{"text": json.dumps(output)}]}}
                ]
            },
        )

    install(monkeypatch, handler)
    assert (await interpret(body(), configured(tmp_path)))[1] == "deterministic-preview"


def test_input_forbids_identity_location_sources_and_notes() -> None:
    transfer = {
        "preferences": {
            "interests": ["culture"],
            "days": 3,
            "pace": "balanced",
            "budget": "low",
            "party_size": 2,
        },
        "consent": True,
    }
    for field in ["email", "location", "source_records", "urls", "notes", "journey_id"]:
        with pytest.raises(ValidationError):
            IntentTransfer.model_validate({**transfer, field: "untrusted"})
    with pytest.raises(ValidationError):
        IntentTransfer.model_validate({**transfer, "consent": False})
    assert IntentInterpretation.model_validate(OUTPUT)


def test_durable_budget_and_uncertain_lock_fail_closed(tmp_path: Path) -> None:
    settings = configured(tmp_path)
    for _ in range(3):
        reserve(settings, {"test": True})
    with pytest.raises(AIError):
        reserve(settings, {})
    path = settings.intent_ai_ledger
    assert path is not None
    before = path.read_bytes()
    Path(str(path) + ".lock").write_text("uncertain owner")
    with pytest.raises(AIError):
        reserve(settings, {})
    assert path.read_bytes() == before and Path(str(path) + ".lock").exists()
    with pytest.raises(FileExistsError):
        create_ledger(path, "model")


async def test_production_rejected_before_reservation(tmp_path: Path) -> None:
    settings = configured(tmp_path).model_copy(update={"environment": "production"})
    with pytest.raises(AIError, match="ai_privacy_gate"):
        await GeminiProvider(settings).request(OPERATION, {})


def test_national_review_reproduces_exact_original_rows_and_boundaries() -> None:
    from scripts.curate_discovery import build, digest

    if not WORKSPACE.is_dir():
        pytest.skip("Covers the older external dataset, which is not in this checkout")
    current = smart.discovery(load(WORKSPACE))
    replay, review = build(WORKSPACE, WORKSPACE / "backend-finalization-20261129/VN.zip")
    assert current["entries"] == replay["entries"]
    assert len(current["entries"]) == 170 and all(
        p["entry_count"] == 5 for p in current["provinces"]
    )
    assert len(review["entry_digests"]) == 155
    baseline = json.loads(
        (WORKSPACE / "backend-finalization-20261129/discovery-baseline.json").read_text(
            encoding="utf-8"
        )
    )
    assert current["entries"][:15] == baseline["entries"]
    assert all(digest(e) == review["entry_digests"][e["id"]] for e in current["entries"][15:])
    assert all(
        e["planning_eligible"] is False and e["independent_entity_verification"] is False
        for e in current["entries"][15:]
    )


async def test_discovery_only_cannot_become_trip_or_operational_place() -> None:
    knowledge = _load_workspace()
    catalog = smart.discovery(knowledge)
    entry = next(e for e in catalog["entries"] if e["cluster"] == "discovery-only")
    assert entry["id"] not in knowledge.places
    with pytest.raises(ValueError, match="discovery_only"):
        await smart.compose(
            body().survey.model_copy(update={"destination_id": entry["id"]}), knowledge
        )


def test_national_record_tampering_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    original = smart.artifact
    data, digest = original("discovery.json")
    data["entries"][15]["latitude"] = 0
    monkeypatch.setattr(
        smart,
        "artifact",
        lambda name: (data, digest) if name == "discovery.json" else original(name),
    )
    with pytest.raises(ValueError, match="discovery_not_reviewed"):
        smart.discovery(_load_workspace())


def test_runtime_rejects_repository_state_and_occupied_port(tmp_path: Path) -> None:
    import socket

    from scripts.local_demo import ROOT, check_port, external

    with pytest.raises(ValueError):
        external(ROOT / "private-runtime")
    with pytest.raises(ValueError):
        external(ROOT.parent)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        with pytest.raises(OSError):
            check_port(listener.getsockname()[1])


def test_runtime_rejects_cloud_or_changed_source_before_container_access(tmp_path: Path) -> None:
    from scripts.local_demo import pins, state

    path = tmp_path / "runtime.json"
    record = {
        "environment": {
            "DATABASE_URL": "postgresql+psycopg://a:b@cloud.invalid/db",
            "ADORA_GEMINI_ENABLED": "false",
        },
        "pins": pins(),
    }
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        state(tmp_path)
    record["environment"]["DATABASE_URL"] = (
        "postgresql+psycopg://a:b@127.0.0.1:5555/adora_pe01_fake"
    )
    record["pins"] = {}
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="identity changed"):
        state(tmp_path)


def test_runtime_cannot_stop_changed_process_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts import local_demo

    monkeypatch.setattr(
        local_demo,
        "state",
        lambda path: {
            "processes": [{"port": 3121, "identity": {"ProcessId": 1, "CreationDate": "original"}}]
        },
    )
    monkeypatch.setattr(
        local_demo, "process_identity", lambda *args: {"ProcessId": 1, "CreationDate": "reused"}
    )
    monkeypatch.setattr(
        local_demo, "run", lambda *args: pytest.fail("Unowned process must not be stopped")
    )
    with pytest.raises(ValueError, match="identity changed"):
        local_demo.stop(tmp_path)
