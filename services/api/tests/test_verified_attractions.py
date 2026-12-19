"""The committed attraction catalogue: integrity, category quality and trip viability."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from app.modules.concierge.editorial_catalog import build_editorial_catalog, get_destination_detail
from app.modules.demo_planning import knowledge as catalogue
from app.modules.demo_planning import smart
from app.modules.demo_planning.journeys import proposal_from
from app.modules.demo_planning.knowledge import Knowledge, load_verified, verified_document
from app.modules.demo_planning.service import candidates, validate_proposal
from app.modules.demo_planning.smart_schemas import SmartRequest
from app.modules.discovery_survey.taxonomy import classify_place_categories

CLUSTERS = ("hanoi", "dalat", "danang-hoian")


@pytest.fixture(scope="module")
def knowledge() -> Knowledge:
    return load_verified()


def test_each_region_has_enough_sights_and_photos(knowledge: Knowledge) -> None:
    for cluster in CLUSTERS:
        places = [p for p in knowledge.places.values() if p.cluster == cluster]
        assert len(places) >= 35
        assert sum(p.image is not None for p in places) / len(places) >= 0.9


def test_every_sight_is_described_sourced_and_licensed(knowledge: Knowledge) -> None:
    unwanted = re.compile(r"chung cư|căn hộ|homestay|khách sạn|siêu thị|cửa hàng", re.IGNORECASE)
    names: set[tuple[str, str]] = set()
    for place in knowledge.places.values():
        assert place.summary and place.category_label and place.suggested_visit_minutes
        assert not unwanted.search(place.name)
        assert place.verified_on and place.verification and place.licenses == ["CC0-1.0"]
        assert place.price_vnd is None and place.opening_hours is None
        assert classify_place_categories(place), place.name
        assert (place.cluster, place.name.casefold()) not in names
        names.add((place.cluster, place.name.casefold()))
        if place.image is not None:
            assert place.image.author and place.image.license
            assert place.image.source_url.startswith("https://commons.wikimedia.org/")


def test_altered_catalogue_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    document = copy.deepcopy(verified_document())
    document["attractions"][0]["place"]["name"] = "Chung cư"
    altered = tmp_path / "attractions.json"
    altered.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(catalogue, "VERIFIED_FILE", altered)
    verified_document.cache_clear()
    try:
        with pytest.raises(ValueError, match="verified_catalog_integrity"):
            verified_document()
    finally:
        monkeypatch.undo()
        verified_document.cache_clear()


@pytest.mark.parametrize("cluster", CLUSTERS)
@pytest.mark.parametrize("intent", ["culture", "nature", "discovery"])
async def test_every_region_fills_three_saveable_days(
    knowledge: Knowledge, cluster: str, intent: str
) -> None:
    start = next(p.id for p in knowledge.places.values() if p.cluster == cluster)
    request = SmartRequest(
        destination_id=start, origin="SGN", start_date="2027-01-10", days=3, intents=[intent]
    )
    result = await smart.compose(request, knowledge)
    assert result.batch == catalogue.VERIFIED_BATCH
    assert result.manifest_sha256 == knowledge.manifest_sha256
    assert all(day.visits for day in result.days)
    validate_proposal(
        proposal_from(result), candidates(knowledge, result.request), result.request
    )


def test_discovery_pages_use_the_same_places(knowledge: Knowledge) -> None:
    catalog = build_editorial_catalog(knowledge)
    shown = {e["id"] for e in catalog["entries"] if e["planning_eligible"]}
    assert shown == set(knowledge.places)
    detail = get_destination_detail(knowledge, "ha-noi")
    assert detail is not None
    hanoi = [p for p in knowledge.places.values() if p.cluster == "hanoi"]
    assert len(detail["representative_activities"]) == len(hanoi)
    assert all(a["category_label"] and a["summary"] for a in detail["representative_activities"])
