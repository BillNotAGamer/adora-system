"""Editorial policy tests use the real pinned pool; no source or quality mutation."""

import copy
from pathlib import Path

import pytest

from app.modules.demo_planning import editorial, smart
from app.modules.demo_planning.knowledge import Knowledge, load
from app.modules.demo_planning.schemas import ReferenceRequest
from app.modules.demo_planning.service import candidates, propose, validate_proposal
from app.modules.demo_planning.smart_schemas import SmartRequest
from app.modules.service_commerce.travel_pack import pack_html


@pytest.fixture
def knowledge() -> Knowledge:
    workspace = Path(__file__).resolve().parents[3].parent / "adora-data-workspace"
    if not workspace.is_dir():
        pytest.skip("Requires external non-Git adora-data-workspace dataset")
    return load(workspace)


def test_overlay_grounded_and_does_not_promote_or_mutate(knowledge: Knowledge) -> None:
    assert len(knowledge.places) == 407
    assert set(editorial.SELECTION) <= knowledge.places.keys()
    before = {i: p.model_dump() for i, p in knowledge.places.items()}
    request = ReferenceRequest(cluster="hanoi", days=3, interests=["culture"])
    pool = candidates(knowledge, request)
    result = propose(pool, request)
    validate_proposal(result, pool, request)
    assert result == propose(dict(reversed(list(pool.items()))), request)
    assert {i: p.model_dump() for i, p in knowledge.places.items()} == before
    ids = {s.reference_id for s in result.stops}
    assert len(ids) == 9
    assert "osm:node/5070808921" in ids and "osm:way/178995262" in ids
    assert not ids & {"osm:node/2810302635", "osm:node/9399202172", "osm:way/1019050229"}
    assert len({editorial.SELECTION[i][0] for i in ids}) >= 5


@pytest.mark.parametrize("cluster", ["hanoi", "dalat", "danang-hoian"])
async def test_editorial_area_is_grounded_and_independent_of_activity_selection(
    knowledge: Knowledge, cluster: str
) -> None:
    entry = next(e for e in smart.discovery(knowledge)["entries"] if e["cluster"] == cluster)
    result = await smart.compose(
        SmartRequest(destination_id=entry["id"], start_date="2026-12-10"), knowledge
    )
    assert result.composition is not None
    area = result.composition.accommodation
    source = knowledge.places[area.anchor_source_id]
    assert source.id == editorial.AREAS[cluster][0]
    assert area.latitude == source.latitude and area.longitude == source.longitude
    assert area.room_price_vnd is None and area.availability is None
    assert area.provider_confirmed is False and area.status == "editorial-area-reference"
    for leg in result.composition.local_legs:
        if leg.kind in {"departure transfer", "accommodation-area to activity"}:
            assert leg.from_reference == area.anchor_source_id
        if leg.kind == "arrival transfer":
            assert leg.to_reference == area.anchor_source_id


async def test_policy_change_rejects_stale_composition_and_exclusions_survive(
    knowledge: Knowledge, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = SmartRequest(destination_id="osm:way/340128580", start_date="2026-12-10")
    first = await smart.compose(request, knowledge)
    assert first.composition is not None
    excluded = first.days[0].visits[0].place.id
    second = await smart.compose(request.model_copy(update={"excluded_ids": [excluded]}), knowledge)
    assert excluded not in {v.place.id for d in second.days for v in d.visits}
    monkeypatch.setattr(editorial, "VERSION", "incompatible-test-policy")
    with pytest.raises(ValueError, match="composition_configuration_changed"):
        await smart.compose(first.composition.request, knowledge)


async def test_dossier_groups_without_losing_leg_or_source_evidence(knowledge: Knowledge) -> None:
    result = await smart.compose(
        SmartRequest(destination_id="osm:way/340128580", start_date="2026-12-10"), knowledge
    )
    before = copy.deepcopy(result.model_dump())
    receipt: dict[str, object] = {
        "journey_id": "synthetic",
        "journey_revision": 1,
        "order_id": "synthetic",
        "transaction_id": "synthetic",
        "timestamp": "2026-12-09T18:30:00+00:00",
        "amount_vnd": 100000,
        "service_name": "ADORA DEMO",
    }
    document = pack_html(result, receipt)
    assert "10/12/2026" in document and "01:30 (UTC+7)" in document
    assert 'class="source-entry"' in document and 'class="timeline-stop"' in document
    assert "NOT A TAX INVOICE" in document and "DEMO — NOT VALID FOR TRAVEL" in document
    assert result.composition is not None
    for leg in result.composition.local_legs:
        assert leg.from_reference in document and leg.to_reference in document
    for day in result.days:
        for visit in day.visits:
            assert visit.place.id in document and visit.place.source_url in document
    assert result.model_dump() == before
