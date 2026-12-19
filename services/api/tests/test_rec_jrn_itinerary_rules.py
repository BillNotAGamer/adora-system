"""F-04, F-09, F-12, F-13, F-26: one rule set times every itinerary and keeps what was chosen."""

from __future__ import annotations

import hashlib
from collections.abc import Collection
from dataclasses import replace
from typing import Any

import pytest

from app.core.config import Settings
from app.modules.concierge.editorial_catalog import get_cached_knowledge
from app.modules.concierge.minimal_change import itinerary_state
from app.modules.concierge.orchestrator import ConciergeOrchestrator
from app.modules.concierge.provider import ProviderStreamChunk
from app.modules.concierge.schemas import JourneyCanvasState, WorkspaceMutationRequest
from app.modules.concierge.workspace import WorkspaceValidationError, apply_workspace_mutation
from app.modules.demo_planning import itinerary, scheduling
from app.modules.demo_planning.itinerary import (
    ItineraryConflict,
    choose_connection,
    modeled_options,
    plan_stops,
    transport_gap_note,
)
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.schemas import ReferencePlace
from app.modules.demo_planning.smart import discovery
from app.modules.demo_planning.smart_schemas import SmartRequest, TransportOption
from tests.test_concierge_v2 import FakeConciergeProvider, _collect_outcome

CLUSTERS = ("hanoi", "dalat", "danang-hoian")


def place(number: int, area: str = "danang", **extra: Any) -> ReferencePlace:
    cluster = "danang-hoian" if area in {"danang", "hoian"} else area
    return ReferencePlace(
        id=f"wikidata:Q{number}",
        name=f"Synthetic stop {number}",
        cluster=cluster,  # type: ignore[arg-type]
        area=area,
        latitude=16.06 + number * 0.002 - (0.18 if area == "hoian" else 0),
        longitude=108.22 + (0.1 if area == "hoian" else 0),
        taxonomy="attraction",
        topics=["culture"],
        quality="R1",
        evidence_fields=[],
        verification=[],
        geometry_method="synthetic",
        evidence=[],
        licenses=["synthetic"],
        source_url="https://example.test/",
        **extra,
    )


def catalogue(places: list[ReferencePlace]) -> Knowledge:
    return Knowledge(places={p.id: p for p in places}, decisions=[], manifest_sha256="a" * 64)


def request(**changes: Any) -> SmartRequest:
    return SmartRequest(
        **{"destination_id": "wikidata:Q1", "start_date": "2027-03-10", "days": 3, **changes}
    )


def leg(departure: str, arrival: str, mode: str = "flight") -> TransportOption:
    return TransportOption(
        id="synthetic",
        mode=mode,  # type: ignore[arg-type]
        carrier="Synthetic",
        origin_hub="hub:a",
        destination_hub="hub:b",
        departure=departure,
        arrival=arrival,
        estimated_minutes=60,
        estimated_door_to_door_minutes=180,
        illustrative_fare_vnd=1,
        version="synthetic",
        explanation="",
    )


def plan(places: list[ReferencePlace], *, days: int = 3, **options: Any) -> Any:
    smart = request(days=days, pace=options.pop("pace", "balanced"))
    return plan_stops(
        catalogue(places),
        cluster="danang-hoian",
        places=places,
        request=smart,
        days=days,
        inbound=options.pop("inbound", None),
        outbound=options.pop("outbound", None),
        **options,
    )


def test_visits_wait_for_the_real_arrival_and_stay_inside_the_day() -> None:
    result = plan(
        [place(i) for i in range(1, 6)],
        inbound=leg("2027-03-10T11:00:00+07:00", "2027-03-10T12:00:00+07:00"),
        outbound=leg("2027-03-12T18:00:00+07:00", "2027-03-12T19:00:00+07:00"),
    )
    first, last = result.timed[0].stops, result.timed[-1].stops
    assert all(s.start_minute >= 12 * 60 + scheduling.ARRIVAL_BUFFER_MINUTES for s in first)
    assert all(s.end_minute <= 18 * 60 - scheduling.DEPARTURE_BUFFER_MINUTES for s in last)
    for day in result.timed:
        assert all(
            0 <= s.start_minute < s.end_minute <= request().day_end_minute for s in day.stops
        )
        assert all(
            b.start_minute > a.end_minute for a, b in zip(day.stops, day.stops[1:], strict=False)
        )
    assert sorted(p.id for p in result.stops) == sorted(f"wikidata:Q{i}" for i in range(1, 6))


def test_an_overnight_arrival_closes_the_first_day() -> None:
    windows = scheduling.day_windows(
        "2027-03-10",
        3,
        leg("2027-03-10T20:00:00+07:00", "2027-03-11T13:00:00+07:00", "coach"),
        None,
    )
    assert windows[0].open_minutes == 0
    assert windows[1].low == 13 * 60 + scheduling.ARRIVAL_BUFFER_MINUTES
    assert all(0 <= w.low <= w.high <= 24 * 60 for w in windows)


@pytest.mark.parametrize("area", ["danang", "hoian"])
def test_a_trip_inside_one_area_is_valid(area: str) -> None:
    result = plan([place(i, area) for i in range(1, 5)])
    assert set(result.areas) == {area}
    assert len(result.stops) == 4


def test_two_areas_never_share_a_day() -> None:
    result = plan([place(1), place(2), place(3, "hoian"), place(4, "hoian")])
    assert all(len({p.area for p in bucket}) <= 1 for bucket in result.buckets)
    assert len(result.stops) == 4


def test_a_published_stay_length_is_used_and_the_estimate_otherwise() -> None:
    stops = [place(1, suggested_visit_minutes=150), place(2)]
    timed = {
        s.reference_id: s.end_minute - s.start_minute for d in plan(stops).timed for s in d.stops
    }
    assert timed == {"wikidata:Q1": 150, "wikidata:Q2": scheduling.visit_minutes(stops[1])}


def test_a_conflict_offers_the_smallest_change_that_really_fits() -> None:
    stops = [place(i, suggested_visit_minutes=60) for i in range(1, 11)]
    with pytest.raises(ItineraryConflict) as caught:
        plan(stops, days=2, pace="slow")
    report = caught.value.report
    by_action = {str(o["action"]): o for o in report.alternatives}
    longer = int(by_action["extend_days"]["suggested_days"])
    assert len(plan(stops, days=longer, pace="slow").stops) == len(stops)
    with pytest.raises(ItineraryConflict):
        plan(stops, days=longer - 1, pace="slow")
    keep = set(by_action["trim_selection"]["keep_activity_ids"])
    assert len(plan([p for p in stops if p.id in keep], days=2, pace="slow").stops) == len(keep)
    assert str(len(stops)) in report.message_vi


def test_no_route_or_a_refused_mode_is_said_and_never_replaced() -> None:
    from_dalat = request(origin="DLI")
    none = modeled_options(from_dalat, "danang-hoian", trip_days=3)
    assert none == [] and choose_connection(none) is None
    assert "chưa có tuyến" in transport_gap_note("DLI", "danang-hoian", none)

    to_hanoi = modeled_options(request(origin="SGN"), "hanoi", trip_days=3)
    assert to_hanoi and all(o.mode == "flight" for o in to_hanoi)
    assert choose_connection(to_hanoi, avoid_flight=True) is None
    assert choose_connection(to_hanoi, preferred_mode="coach") is None
    assert "chưa có" in transport_gap_note("SGN", "hanoi", to_hanoi, avoid_flight=True)


# --- On whichever catalogue is loaded ---------------------------------------------------------


@pytest.fixture
def knowledge() -> Knowledge:
    loaded = get_cached_knowledge()
    if loaded is None:
        pytest.skip("No reference catalogue on this machine")
    return loaded


async def change(
    canvas: JourneyCanvasState, knowledge: Knowledge, **fields: Any
) -> JourneyCanvasState:
    body = WorkspaceMutationRequest(expected_revision=0, **fields)
    return (await apply_workspace_mutation(canvas, body, knowledge))[0]


def stops_of(canvas: JourneyCanvasState) -> list[str]:
    assert canvas.composition is not None
    return [v.place.id for day in canvas.composition.days for v in day.visits]


def assert_valid_hours(canvas: JourneyCanvasState) -> None:
    assert canvas.composition is not None and canvas.composition.composition is not None
    for day in canvas.composition.composition.days:
        assert 0 <= day.free_from_minute <= day.free_until_minute <= 24 * 60
        for visit in day.visits:
            assert day.free_from_minute <= visit.start_minute < visit.end_minute
            assert visit.end_minute <= day.free_until_minute


@pytest.mark.parametrize("cluster", CLUSTERS)
@pytest.mark.parametrize(
    "fields", [{"travelers": 7}, {"start_date": "2027-05-02"}, {"budget": "low"}]
)
async def test_party_date_and_budget_only_retime_and_reprice(
    knowledge: Knowledge, cluster: str, fields: dict[str, Any]
) -> None:
    before = await change(
        JourneyCanvasState(), knowledge, destination_cluster=cluster, origin="SGN", days=3
    )
    before.confirmed_selections_locked = True
    after = await change(before, knowledge, **fields)
    assert stops_of(after) == stops_of(before)
    assert_valid_hours(before)
    assert_valid_hours(after)
    if "travelers" in fields:
        assert before.budget_estimate is not None and after.budget_estimate is not None
        assert (
            after.budget_estimate.estimated_transport_subtotal_vnd
            > before.budget_estimate.estimated_transport_subtotal_vnd
        )


async def test_an_impossible_change_keeps_the_confirmed_version(knowledge: Knowledge) -> None:
    canvas = await change(
        JourneyCanvasState(), knowledge, destination_cluster="hanoi", origin="SGN", days=5
    )
    canvas.confirmed_selections_locked = True
    untouched = canvas.model_copy(deep=True)
    with pytest.raises(WorkspaceValidationError) as refused:
        await change(canvas, knowledge, days=2)
    assert "giữ nguyên" in refused.value.message
    assert canvas == untouched


async def test_an_unstated_budget_stays_unstated(knowledge: Knowledge) -> None:
    canvas = await change(JourneyCanvasState(), knowledge, destination_cluster="dalat", days=3)
    assert canvas.preferences.budget is None


def renamed(knowledge: Knowledge, *, without: Collection[str] = ()) -> Knowledge:
    """The same places under new ids, as a catalogue replacement would publish them."""
    places = {}
    for index, old in enumerate(knowledge.places.values()):
        if old.id not in without:
            new_id = f"wikidata:Q{900_000 + index}"
            places[new_id] = old.model_copy(update={"id": new_id})
    manifest = hashlib.sha256(b"synthetic next catalogue").hexdigest()
    return replace(knowledge, places=places, manifest_sha256=manifest)


async def test_a_draft_follows_its_places_into_a_new_catalogue(
    knowledge: Knowledge, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The discovery list is published with each catalogue; this test only renames the places.
    monkeypatch.setattr(itinerary, "discovery", lambda _: discovery(knowledge))
    draft = await change(JourneyCanvasState(), knowledge, destination_cluster="dalat", days=3)
    assert draft.composition is not None
    names = [v.place.name for d in draft.composition.days for v in d.visits]
    following = renamed(knowledge)
    updated = await change(draft, following)
    assert updated.composition is not None
    assert [v.place.name for d in updated.composition.days for v in d.visits] == names
    assert updated.composition.manifest_sha256 == following.manifest_sha256

    lost = stops_of(draft)[0]
    smaller = renamed(knowledge, without={lost})
    with pytest.raises(WorkspaceValidationError, match="không còn"):
        await change(draft, smaller, travelers=4)
    updated = await change(draft, smaller)
    assert len(stops_of(updated)) == len(names) - 1
    assert names[0] in (updated.planning_coverage_note or "")

    with pytest.raises(WorkspaceValidationError, match="Bản cũ vẫn được giữ"):
        await change(draft, renamed(knowledge, without=set(stops_of(draft))))


@pytest.mark.parametrize(
    "claim", ["Mình đã đổi lịch trình sang 5 ngày cho bạn.", "Đã cập nhật xong!"]
)
async def test_the_assistant_cannot_claim_a_change_it_did_not_make(
    knowledge: Knowledge, claim: str
) -> None:
    canvas = await change(JourneyCanvasState(), knowledge, destination_cluster="dalat", days=3)
    provider = FakeConciergeProvider(
        [[ProviderStreamChunk("text_delta", text=claim), ProviderStreamChunk("complete")]]
    )
    outcome, _ = await _collect_outcome(
        ConciergeOrchestrator(
            Settings(environment="test", gemini_planner_model="gemini-3.8-flash"),
            knowledge,
            provider=provider,
        ),
        user_text="Cho mình xem thêm về lịch trình này",
        canvas=canvas,
        ai_consent_granted=True,
    )
    assert itinerary_state(outcome.canvas) == itinerary_state(canvas)
    assert "chưa có thay đổi nào" in outcome.assistant_text


async def test_the_fallback_says_when_a_change_did_not_fit(knowledge: Knowledge) -> None:
    canvas = await change(JourneyCanvasState(), knowledge, destination_cluster="hanoi", days=5)
    canvas.confirmed_selections_locked = True
    outcome, _ = await _collect_outcome(
        ConciergeOrchestrator(Settings(environment="test", gemini_enabled=False), knowledge),
        user_text="Rút ngắn còn 2 ngày",
        canvas=canvas,
    )
    assert itinerary_state(outcome.canvas) == itinerary_state(canvas)
    assert "chưa thay đổi" in outcome.assistant_text
