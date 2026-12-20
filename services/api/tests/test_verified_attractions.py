"""The committed attraction catalogue: integrity, category quality and trip viability."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from app.modules.concierge.editorial_catalog import build_editorial_catalog, get_destination_detail
from app.modules.demo_planning import dataset, regions, smart
from app.modules.demo_planning.dataset import VERIFIED_BATCH, canonical_sha256, verified_document
from app.modules.demo_planning.journeys import proposal_from
from app.modules.demo_planning.knowledge import Knowledge, load_verified
from app.modules.demo_planning.service import (
    FULL_DAY_VISIT_MINUTES,
    candidates,
    validate_proposal,
)
from app.modules.demo_planning.smart_schemas import SmartRequest
from app.modules.discovery_survey.taxonomy import classify_place_categories

CLUSTERS = regions.ORIGINAL
REPO = Path(__file__).resolve().parents[3]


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
    for place in knowledge.published.values():
        assert place.summary and place.category_label and place.suggested_visit_minutes
        assert not unwanted.search(place.name)
        assert place.verified_on and place.verification and place.licenses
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
    monkeypatch.setattr(dataset, "VERIFIED_FILE", altered)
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
    assert result.batch == VERIFIED_BATCH
    assert result.manifest_sha256 == knowledge.manifest_sha256
    assert all(day.visits for day in result.days)
    validate_proposal(proposal_from(result), candidates(knowledge, result.request), result.request)


def test_discovery_pages_use_the_same_places(knowledge: Knowledge) -> None:
    catalog = build_editorial_catalog(knowledge)
    shown = {e["id"] for e in catalog["entries"] if e["planning_eligible"]}
    assert shown == set(knowledge.places)
    detail = get_destination_detail(knowledge, "ha-noi")
    assert detail is not None
    hanoi = [p for p in knowledge.places.values() if p.cluster == "hanoi"]
    assert len(detail["representative_activities"]) == len(hanoi)
    assert all(a["category_label"] and a["summary"] for a in detail["representative_activities"])


def test_first_release_is_kept_record_for_record(knowledge: Knowledge) -> None:
    """Journeys saved on the first release still find every sight, unchanged."""
    first = json.loads(
        (REPO / "data/verified-attractions/attractions-v1.json").read_text(encoding="utf-8")
    )
    body = {k: v for k, v in first.items() if k != "content_sha256"}
    assert canonical_sha256(body) == first["content_sha256"]
    assert knowledge.accepts(first["content_sha256"])
    now = {row["place"]["id"]: row for row in verified_document()["attractions"]}
    assert all(now[row["place"]["id"]] == row for row in first["attractions"])
    assert {row["place"]["id"] for row in first["attractions"]} <= set(knowledge.places)


def test_all_34_provinces_have_checked_sights(knowledge: Knowledge) -> None:
    covered = {regions.AREAS[p.area].province_code for p in knowledge.published.values()}
    assert len(covered) == 34
    for region in regions.REGIONS.values():
        assert {a.key for a in region.areas} == {
            p.area for p in knowledge.published.values() if p.cluster == region.key
        }


@pytest.mark.parametrize("cluster", list(regions.READY))
async def test_region_fills_every_day_it_advertises(knowledge: Knowledge, cluster: str) -> None:
    region = regions.READY[cluster]
    start = next(p.id for p in knowledge.places.values() if p.cluster == cluster)
    for days in range(2, region.max_days + 1):
        request = SmartRequest(
            destination_id=start,
            origin="SGN",
            start_date="2027-01-10",
            days=days,
            intents=["culture", "nature", "discovery"],
        )
        result = await smart.compose(
            request, knowledge, without_transport=True, schedule_without_transport=True
        )
        for day in result.days:
            minutes = sum(v.estimated_visit_minutes for v in day.visits)
            assert len(day.visits) >= 2 or minutes >= FULL_DAY_VISIT_MINUTES, (days, day.day)


def test_reading_only_sights_stay_out_of_plans(knowledge: Knowledge) -> None:
    assert not set(knowledge.places) & set(knowledge.reading)
    for place in knowledge.places.values():
        assert place.cluster in regions.READY
    names = {p.name for p in knowledge.reading.values()}
    assert {"Hang Sơn Đoòng", "Đảo Phú Quý", "Cửa khẩu quốc tế Móng Cái"} <= names


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mình muốn đi Huế 3 ngày", ["hue"]),
        ("đi sapa rồi qua hà giang", ["sapa-bacha", "hagiang-dongvan"]),
        ("khách sạn gần phố đi bộ Nguyễn Huệ", []),
        ("Buôn Ma Thuột hay Pleiku?", ["buonmathuot", "pleiku"]),
        ("đi Quy Nhơn từ Sài Gòn", ["quynhon", "hochiminh"]),
        ("một ngày ở Hội An", ["danang-hoian"]),
    ],
)
def test_region_names_are_recognised(text: str, expected: list[str]) -> None:
    assert regions.mentioned(text) == expected


def test_website_lists_the_same_regions() -> None:
    web = (REPO / "apps/web/src/lib/travel-regions.ts").read_text(encoding="utf-8")
    for region in regions.REGIONS.values():
        days = region.max_days if region.journey_ready else 0
        assert re.search(rf'key: "{region.key}",\n.*\n.*\n.*\n    maxDays: {days},', web)
