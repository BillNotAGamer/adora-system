"""Real reference composition and owner-bound immutable Travel Pack tests."""

import asyncio
import copy
import hashlib
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import delete, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import ServiceOrderJourney
from app.modules.demo_planning import smart
from app.modules.demo_planning.dataset import verified_document
from app.modules.demo_planning.knowledge import Knowledge, load_verified
from app.modules.demo_planning.schemas import ReferenceProposal, ReferenceStop
from app.modules.demo_planning.smart_schemas import SmartRequest
from app.modules.service_commerce.travel_pack import pack_html, render_pdf, snapshot_hash
from tests.test_demo02 import user
from tests.test_demo03 import quote
from tests.test_demo04 import finish, start


@pytest.fixture
def knowledge() -> Knowledge:
    return load_verified()


def request(**patch: Any) -> SmartRequest:
    return SmartRequest.model_validate(
        {"destination_id": "wikidata:Q1359941", "start_date": "2026-12-10", **patch}
    )


def test_catalog_34_units_truthful_partial_and_grounding(knowledge: Knowledge) -> None:
    data = smart.discovery(knowledge)
    expected = len(knowledge.published) + 155 - len(verified_document()["supersedes"])
    assert data["target"] == data["verified_source_identity_entries"] == expected
    assert len(data["provinces"]) == len({p["code"] for p in data["provinces"]}) == 34
    assert sum(p["shortfall"] for p in data["provinces"]) == 0
    assert sum(p["entry_count"] == 0 for p in data["provinces"]) == 0
    assert all(
        (e["id"] in knowledge.published or e["cluster"] == "discovery-only")
        and e["public_publication_eligible"] is (e["id"] in knowledge.published)
        for e in data["entries"]
    )
    assert all(e["licenses"] and e["provider_lineage"] and e["snapshot"] for e in data["entries"])


@pytest.mark.parametrize("fault", ["province", "duplicate", "coordinate", "publication"])
def test_bad_discovery_fails_closed(
    knowledge: Knowledge, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    original = smart.artifact
    data, digest = original("discovery.json")
    data = copy.deepcopy(data)
    if fault == "province":
        data["entries"][20]["province_code"] = "VN68"
    elif fault == "duplicate":
        data["entries"][21]["id"] = data["entries"][20]["id"]
    elif fault == "coordinate":
        data["entries"][20]["latitude"] = 0
    else:
        data["entries"][20]["public_publication_eligible"] = True
    monkeypatch.setattr(
        smart,
        "artifact",
        lambda name: (data, digest) if name == "discovery.json" else original(name),
    )
    with pytest.raises(ValueError):
        smart.discovery(knowledge)


def test_recommendations_and_transport_determinism(knowledge: Knowledge) -> None:
    body = request(destination_id="wikidata:Q10772031", intents=["nature", "relaxation"])
    assert smart.recommendations(body, knowledge) == smart.recommendations(body, knowledge)
    fast = smart.transport_options(body, "DLI")
    cheap = smart.transport_options(body.model_copy(update={"budget": "low"}), "DLI")
    assert fast[0].mode == "flight" and cheap[0].mode == "coach"
    assert all(
        not o.provider_confirmed and not o.bookable and o.status == "simulated" for o in fast
    )
    assert all(o.departure.endswith("+07:00") and o.arrival.endswith("+07:00") for o in fast)
    assert smart.transport_options(body.model_copy(update={"origin": "DAD"}), "DLI") == []
    assert len(smart.artifact("transport.json")[0]["routes"]) == 18
    assert len(smart.artifact("hubs.json")[0]["hubs"]) == 4


async def test_changed_configuration_cannot_adopt_old_composition(
    knowledge: Knowledge, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = await smart.compose(request(), knowledge)
    assert result.composition is not None
    original = smart.artifact

    def changed(name: str) -> tuple[dict[str, Any], str]:
        data, digest = original(name)
        return data, "0" * 64 if name == "transport.json" else digest

    monkeypatch.setattr(smart, "artifact", changed)
    with pytest.raises(ValueError, match="configuration_changed"):
        await smart.compose(result.composition.request, knowledge)


@pytest.mark.parametrize(
    "identifier,intent,pace,expected",
    [
        ("wikidata:Q1359941", "culture", "balanced", 8),
        ("wikidata:Q10772031", "nature", "slow", 6),
        ("wikidata:Q6940790", "culture", "balanced", 9),
    ],
)
async def test_three_grounded_time_compositions(
    knowledge: Knowledge, identifier: str, intent: str, pace: str, expected: int
) -> None:
    body = request(destination_id=identifier, intents=[intent], pace=pace)
    result = await smart.compose(body, knowledge)
    assert result.composition is not None
    assert result.model_dump() == (await smart.compose(body, knowledge)).model_dump()
    assert sum(len(d.visits) for d in result.days) == expected
    # Eight, not nine: the last day ends early for the way home, and the journey says so.
    assert result.status == ("partial" if expected == 8 else "complete")
    assert len({v.place.id for d in result.days for v in d.visits}) == expected
    for day in result.composition.days:
        assert all(
            day.free_from_minute <= v.start_minute < v.end_minute <= day.free_until_minute
            for v in day.visits
        )
        assert all(
            b.start_minute - a.end_minute >= 35
            for a, b in zip(day.visits, day.visits[1:], strict=False)
        )
    for reference_day in result.days:
        assert all(
            v.place.id in knowledge.places
            and v.place.area == reference_day.area
            and v.place.price_vnd is None
            and not v.place.operationally_eligible
            for v in reference_day.visits
        )
    assert result.composition.total_trip_price_vnd is None
    assert result.composition.accommodation.availability is None


async def test_short_missing_route_time_and_exclusion(knowledge: Knowledge) -> None:
    body = request(days=2)
    result = await smart.compose(body, knowledge)
    assert len(result.days) == 2 and result.composition is not None
    first = result.days[0].visits[0].place.id
    changed = await smart.compose(body.model_copy(update={"excluded_ids": [first]}), knowledge)
    assert all(v.place.id != first for d in changed.days for v in d.visits)
    invalid_cases: list[dict[str, Any]] = [
        {"origin": "DAD", "destination_id": "wikidata:Q10772031"},
        {"day_start_minute": 840, "day_end_minute": 720},
    ]
    for patch in invalid_cases:
        unsupported = await smart.compose(body.model_copy(update=patch), knowledge)
        assert unsupported.status == "unsupported" and not any(d.visits for d in unsupported.days)
    with pytest.raises(ValueError):
        await smart.compose(
            body,
            knowledge,
            ReferenceProposal(stops=[ReferenceStop(reference_id="fictional-poi", day=1)]),
        )
    with pytest.raises(ValueError):
        await smart.compose(
            body.model_copy(update={"transport_id": "invented-direct-flight"}), knowledge
        )


@pytest.mark.parametrize(
    "patch",
    [
        {"start_date": "2026-02-30"},
        {"days": 1},
        {"days": 8},
        {"intents": ["culture", "culture"]},
        {"provider_confirmed": True},
    ],
)
def test_invalid_smart_request(patch: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        request(**patch)


async def save_composition(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    days: int = 3,
    identifier: str | None = None,
    revision: int = 0,
) -> dict[str, Any]:
    raw = request(days=days).model_dump(mode="json")
    response = await client.post("/api/v1/smart-travel/compose", json=raw)
    assert response.status_code == 200, response.text
    result = response.json()
    body = {
        "title": "Hành trình văn hoá Hà Nội",
        "request": result["request"],
        "proposal": {
            "stops": [
                {"reference_id": v["place"]["id"], "day": d["day"]}
                for d in result["days"]
                for v in d["visits"]
            ]
        },
        "mode": result["mode"],
        "manifest_sha256": result["manifest_sha256"],
        "receipt": result["generation_receipt"],
        "composition": result["composition"]["request"],
        "confirm_attach": True,
        "revision": revision,
    }
    response = await client.request(
        "PUT" if identifier else "POST",
        "/api/v1/reference-journeys" + ("/" + identifier if identifier else ""),
        headers=headers,
        json=body,
    )
    assert response.status_code in {200, 201}, response.text
    return response.json()  # type: ignore[no-any-return]


async def test_purchased_snapshot_payment_pack_isolation_and_immutability(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token, _ = await user(api_client)
    headers = {"Authorization": "Bearer " + token}
    journey = await save_composition(api_client, headers)
    q = await quote(api_client, headers, journey["id"])
    created = await api_client.post(
        "/api/v1/service-commerce/orders",
        headers=headers,
        json={"quote": q["quote"], "idempotency_key": uuid4().hex, "confirm_demo_order": True},
    )
    assert created.status_code == 201 and created.json()["amount_vnd"] == 100000
    identifier = created.json()["id"]
    url = f"/api/v1/service-commerce/orders/{identifier}/travel-pack"
    assert (await api_client.get(url, headers=headers)).status_code == 409
    row = await db_session.get(ServiceOrderJourney, UUID(identifier))
    assert row is not None
    original_hash = row.snapshot_sha256
    assert snapshot_hash(row.snapshot) == original_hash
    # The actual saved journey changes before payment; the commercial snapshot must not.
    updated = await save_composition(
        api_client, headers, days=2, identifier=journey["id"], revision=1
    )
    assert updated["revision"] == 2 and updated["result"]["composition"]["request"]["days"] == 2
    attempt = await start(api_client, headers, identifier)
    assert (await finish(api_client, headers, attempt)).json()["status"] == "succeeded_demo"
    pdf = await api_client.get(url, headers=headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    import app.modules.service_commerce.travel_pack as document_module

    with monkeypatch.context() as renderer_changed:
        renderer_changed.setattr(document_module, "RENDERER", "future-test-renderer")
        cached = await api_client.get(url, headers=headers)
        assert cached.status_code == 200 and cached.content == pdf.content
    assert (await api_client.get(url, headers=headers)).content == pdf.content
    assert pdf.headers["cache-control"] == "no-store"
    await db_session.refresh(row)
    assert row.journey_revision == 1 and row.snapshot_sha256 == original_hash
    assert row.snapshot["composition"]["request"]["days"] == 3
    assert row.pdf_sha256 == hashlib.sha256(pdf.content).hexdigest()
    target = tmp_path / "pack.pdf"
    target.write_bytes(pdf.content)
    executable = shutil.which("pdftotext")
    assert executable is not None
    extracted = await asyncio.to_thread(
        subprocess.check_output, [executable, "-enc", "UTF-8", str(target), "-"]
    )
    text = extracted.decode("utf-8")
    assert "Hành trình của bạn." in text and "3 days / 2 nights" in text
    assert "NOT VALID FOR TRAVEL" in text and re.search(r"100\.000\s*₫", text)
    assert "NO REAL PAYMENT COLLECTED" in text and "NOT A TAX INVOICE" in text
    for statement in [
        update(ServiceOrderJourney)
        .where(ServiceOrderJourney.order_id == row.order_id)
        .values(snapshot={}),
        update(ServiceOrderJourney)
        .where(ServiceOrderJourney.order_id == row.order_id)
        .values(pdf_bytes=b"fake"),
        delete(ServiceOrderJourney).where(ServiceOrderJourney.order_id == row.order_id),
    ]:
        with pytest.raises(DBAPIError):
            async with db_session.begin_nested():
                await db_session.execute(statement)
    other, _ = await user(api_client)
    assert (
        await api_client.get(url, headers={"Authorization": "Bearer " + other})
    ).status_code == 404
    assert (await api_client.get(url)).status_code == 401


async def test_composition_receipt_tampering_rejected(api_client: httpx.AsyncClient) -> None:
    token, _ = await user(api_client)
    headers = {"Authorization": "Bearer " + token}
    response = await api_client.post(
        "/api/v1/smart-travel/compose", json=request().model_dump(mode="json")
    )
    result = response.json()
    body = {
        "title": "Synthetic",
        "request": result["request"],
        "proposal": {
            "stops": [
                {"reference_id": v["place"]["id"], "day": d["day"]}
                for d in result["days"]
                for v in d["visits"]
            ]
        },
        "mode": result["mode"],
        "manifest_sha256": result["manifest_sha256"],
        "receipt": result["generation_receipt"],
        "composition": {**result["composition"]["request"], "mobility": "minibus"},
        "confirm_attach": True,
    }
    assert (
        await api_client.post("/api/v1/reference-journeys", headers=headers, json=body)
    ).status_code == 422


async def test_renderer_repeat_unicode_and_source_injection(
    knowledge: Knowledge, tmp_path: Path
) -> None:
    result = await smart.compose(request(), knowledge)
    receipt = {
        "journey_id": "synthetic-journey",
        "journey_revision": 1,
        "order_id": "synthetic-order",
        "transaction_id": "synthetic-transaction",
        "timestamp": "2026-11-29T00:00:00+00:00",
        "amount_vnd": 100000,
        "service_name": "ADORA DEMO",
    }
    result = result.model_copy(deep=True)
    result.days[0].visits[0].place.name = "<script>untrusted-source()</script> Hà Nội"
    document = pack_html(result, receipt)
    assert "<script>" not in document and "&lt;script&gt;" in document
    assert "<h2>Hà Nội</h2>" in document and "NGÀY 1" in document
    assert "Chuyến bay mô phỏng" in document and "(UTC+7)" in document
    first = render_pdf(document, "synthetic-render")
    second = render_pdf(document, "synthetic-render")
    assert first == second
    (tmp_path / "unicode.pdf").write_bytes(first)
