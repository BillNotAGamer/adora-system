"""Admission prices and opening hours: the data file, ticket sums, planning and wording."""

from __future__ import annotations

import io
import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader

from app.core.config import Settings
from app.modules.concierge import ticket_facts
from app.modules.concierge.editorial_catalog import get_destination_detail
from app.modules.concierge.narrative_guard import validate_and_reconcile_narrative
from app.modules.concierge.orchestrator import ConciergeOrchestrator
from app.modules.concierge.schemas import JourneyCanvasState, WorkspaceMutationRequest
from app.modules.concierge.tools import ConciergeToolRegistry
from app.modules.concierge.trip_signals import child_ages
from app.modules.concierge.workspace import WorkspaceValidationError, apply_workspace_mutation
from app.modules.demo_planning import editorial, scheduling, visiting
from app.modules.demo_planning.dataset import verified_document
from app.modules.demo_planning.knowledge import Knowledge, load_verified
from app.modules.demo_planning.schemas import ReferenceResult
from app.modules.service_commerce.commercial_dossier import commercial_dossier_pdf
from app.modules.service_commerce.pricing import pricing
from scripts import build_visiting_info as build
from tests.test_concierge_v2 import FakeConciergeProvider, _collect_outcome
from tests.test_controlled_payment import itinerary
from tests.test_rec_jrn_itinerary_rules import place

WEDNESDAY, SATURDAY, MONDAY, NEW_YEAR = "2027-03-10", "2027-03-13", "2027-03-15", "2027-01-01"
SITE = "wikidata:Q1"


def source(kind: str = "official") -> dict[str, Any]:
    return {"publisher": "Ban quản lý", "url": "https://example.test/ve", "kind": kind}


def ticket(price: int, who: str = "adult", **more: Any) -> dict[str, Any]:
    return {
        "ticket_vi": "Vé tham quan",
        "scope": "entry",
        "who": who,
        "nationality": "any",
        "days": "any",
        "price_vnd": price,
        **more,
    }


def span(opens: str, closes: str, days: tuple[int, ...] = (1, 2, 3, 4, 5, 6, 7)) -> dict[str, Any]:
    return {"days": days, "open": opens, "close": closes}


def record(place_id: str = SITE, **changes: Any) -> visiting.VisitingInfo:
    return visiting.VisitingInfo.model_validate(
        {
            "poi_id": place_id,
            "admission": "paid",
            "operation": "operating",
            "price_basis": "official",
            "hours_basis": "official",
            "tariffs": [ticket(100_000)],
            "price_note_vi": None,
            "extras": [],
            "hours": [],
            "closed_days": [],
            "last_entry": None,
            "hours_note_vi": None,
            "booking": None,
            "access_vi": None,
            "price_sources": [source()],
            "hours_sources": [source()],
            "access_sources": [],
            "price_as_of": "2026-01-01",
            "hours_as_of": "2026-01-01",
            "checked_on": "2026-12-20",
            **changes,
        }
    )


Sights = Callable[..., None]


@pytest.fixture
def sights(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Replace what is known about some sights; every other sight keeps its committed record."""
    real = dict(visiting._records())

    def use(*records: visiting.VisitingInfo) -> None:
        known = real | {r.poi_id: r for r in records}
        monkeypatch.setattr(visiting, "_records", lambda: known)
        visiting.openings.cache_clear()

    yield use
    monkeypatch.undo()
    visiting.openings.cache_clear()


@pytest.fixture(scope="module")
def knowledge() -> Knowledge:
    return load_verified()


def cost(on: str = WEDNESDAY, adults: int = 2, ages: tuple[int, ...] = ()) -> Any:
    return visiting.price_stop(SITE, "Điểm thử", 1, on, adults=adults, child_ages=ages)


# --- The committed file ---------------------------------------------------------------------


def test_every_published_sight_has_exactly_one_record() -> None:
    document, catalog = visiting.visiting_document(), verified_document()
    listed = [row["poi_id"] for row in document["places"]]
    published = [row["place"]["id"] for row in catalog["attractions"]]
    assert sorted(listed) == sorted(published)
    assert len(set(listed)) == len(listed) == 736
    assert document["catalog_sha256"] == catalog["content_sha256"]


def test_no_price_or_time_stands_without_a_source() -> None:
    for place_id, known in visiting._records().items():
        if known.admission in {"free", "paid", "conditional"}:
            assert known.price_basis and known.price_sources, place_id
        if known.admission == "unverified":
            assert not known.tariffs and known.price_basis is None, place_id
        if known.hours or known.closed_days:
            assert known.hours_basis and known.hours_sources, place_id
        if known.price_basis == "official":
            kinds = {s.kind for s in known.price_sources}
            assert kinds & {"legal", "official", "government"}, place_id
        for item in (*known.price_sources, *known.hours_sources, *known.access_sources):
            assert item.url.startswith("http")
            assert not any(host in item.url for host in ("wikipedia.org", "wikidata.org"))


def test_customers_never_see_codes_and_unknown_is_said_plainly() -> None:
    codes = ("unverified", "conditional", "restricted", "historical", "reported", "official")
    for place_id, known in visiting._records().items():
        view = visiting.public_view(place_id)
        assert view is not None
        shown = json.dumps(
            {k: v for k, v in view.items() if k != "sources"}, ensure_ascii=False
        ).lower()
        assert not any(code in shown for code in codes), place_id
        if known.admission == "unverified":
            assert view["price_headline_vi"] == visiting.UNKNOWN_PRICE
            assert not view["free"]
        if known.price_basis == "historical" and known.admission != "restricted":
            assert "thông tin năm" in view["price_headline_vi"] or (
                "chưa rõ thời điểm" in view["price_headline_vi"]
            ), place_id


def test_an_altered_file_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    document = json.loads(visiting.VISITING_FILE.read_text(encoding="utf-8"))
    document["places"][0]["price_note_vi"] = "Miễn phí"
    altered = tmp_path / "visiting.json"
    altered.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(visiting, "VISITING_FILE", altered)
    visiting.visiting_document.cache_clear()
    try:
        with pytest.raises(ValueError, match="visiting_info_integrity"):
            visiting.visiting_document()
    finally:
        monkeypatch.undo()
        visiting.visiting_document.cache_clear()


# --- Ticket sums ----------------------------------------------------------------------------


def test_a_free_sight_costs_nothing(sights: Sights) -> None:
    sights(record(admission="free", tariffs=[]))
    assert (cost().status, cost().total_vnd) == ("free", 0)


def test_adults_pay_the_published_price(sights: Sights) -> None:
    sights(record())
    assert (cost().status, cost().total_vnd) == ("counted", 200_000)


def test_children_pay_only_by_a_published_age_rule(sights: Sights) -> None:
    sights(
        record(
            tariffs=[
                ticket(100_000),
                ticket(30_000, "child", age_from=7, age_to=12),
                ticket(0, "child", age_to=6),
            ]
        )
    )
    assert cost(adults=1, ages=(3, 8, 8)).total_vnd == 160_000
    assert cost(adults=1, ages=(15,)).total_vnd == 200_000  # past every child price


@pytest.mark.parametrize(
    "child",
    [[], [ticket(50_000, "child")], [ticket(50_000, "child", height_to_cm=139)]],
    ids=["no child price", "no age given", "priced by height"],
)
def test_a_child_price_is_never_guessed(sights: Sights, child: list[dict[str, Any]]) -> None:
    sights(record(tariffs=[ticket(100_000), *child]))
    priced = cost(ages=(8,))
    assert (priced.status, priced.total_vnd) == ("partly", 200_000)
    assert "giá vé trẻ 8 tuổi" in priced.note_vi


def test_weekend_and_holiday_prices_follow_the_date(sights: Sights) -> None:
    sights(
        record(
            tariffs=[
                ticket(100_000, days="weekday"),
                ticket(150_000, days="weekend"),
                ticket(200_000, days="holiday"),
            ]
        )
    )
    assert [cost(on, adults=1).total_vnd for on in (WEDNESDAY, SATURDAY, NEW_YEAR)] == [
        100_000,
        150_000,
        200_000,
    ]


def test_a_published_free_day_costs_nothing(sights: Sights) -> None:
    sights(record(free_dates=["01-01", "2027-03-10"]))
    assert (cost(NEW_YEAR).status, cost(NEW_YEAR).total_vnd) == ("free", 0)
    assert cost(WEDNESDAY).status == "free"
    assert cost(SATURDAY).total_vnd == 200_000


@pytest.mark.parametrize(
    "changes",
    [
        {"admission": "conditional", "price_note_vi": "Giá theo tuyến."},
        {"admission": "unverified", "tariffs": [], "price_basis": None},
        {"price_basis": "historical", "price_as_of": "2019-05-01"},
        {"tariffs": [ticket(100_000), ticket(120_000)]},
        {"tariffs": [ticket(100_000, days="season")]},
        {"operation": "permanently_closed"},
    ],
    ids=["variable", "unverified", "old price", "two prices", "seasonal", "closed for good"],
)
def test_an_uncertain_price_is_left_out_not_zeroed(sights: Sights, changes: Any) -> None:
    sights(record(**changes))
    assert (cost().status, cost().total_vnd) == ("unknown", None)


def test_a_foreign_price_is_not_charged_to_vietnamese_guests(sights: Sights) -> None:
    sights(
        record(tariffs=[ticket(40_000, nationality="vn"), ticket(120_000, nationality="foreign")])
    )
    assert cost().total_vnd == 80_000


def test_the_area_of_a_shared_ticket_uses_none_of_its_sights(sights: Sights) -> None:
    town = {"key": "town", "name_vi": "vé phố cổ", "sights": 1}
    sights(
        record("wikidata:Q1", shared_ticket={**town, "area": True}),
        record("wikidata:Q2", shared_ticket=town),
        record("wikidata:Q3", shared_ticket=town),
    )
    trip = visiting.estimate_tickets(
        [(1, "2027-03-10", f"wikidata:Q{i}", f"Điểm {i}", 540, 600) for i in (1, 2, 3)],
        travelers=1,
    )
    assert trip and [s.status for s in trip.stops] == ["counted", "included", "unknown"]


def test_a_boat_is_still_owed_on_a_shared_ticket(sights: Sights) -> None:
    lake = {"key": "lake", "name_vi": "vé hồ", "sights": None}
    boat = {"name_vi": "Thuyền", "price_vnd": None, "unit": "boat", "mandatory": True}
    sights(
        record("wikidata:Q1", shared_ticket=lake),
        record("wikidata:Q2", shared_ticket=lake, extras=[boat]),
    )
    trip = visiting.estimate_tickets(
        [(1, WEDNESDAY, f"wikidata:Q{i}", f"Điểm {i}", 540, 600) for i in (1, 2)], travelers=1
    )
    assert trip and (trip.stops[1].status, trip.stops[1].total_vnd) == ("partly", 0)
    assert "thuyền" in (trip.stops[1].note_vi or "") and not trip.complete


def test_an_old_decision_still_in_force_is_current() -> None:
    page = {"url": "https://example.org", "quote": "100.000 đồng/người", "supports": ["price"]}
    old = {**page, "kind": "legal", "published": None, "effective": "2017-01-01"}
    assert build.basis_of([old], "price")[0] == "historical"
    listed = {**old, "in_force_on": "2026-11-10", "in_force_url": "https://example.org/list"}
    assert build.basis_of([listed], "price") == ("official", "2026-11-10")


def test_free_for_vietnamese_guests_only(sights: Sights) -> None:
    rows = [ticket(0, "all", nationality="vn"), ticket(40_000, nationality="foreign")]
    sights(record(tariffs=rows))
    assert (cost(ages=(8,)).status, cost(ages=(8,)).total_vnd) == ("free", 0)
    headline = visiting.price_headline(visiting._records()[SITE])
    assert "miễn phí" in headline and "40.000" in headline


def test_compulsory_charges_join_the_sum_or_are_named(sights: Sights) -> None:
    boat = {"name_vi": "Thuyền", "price_vnd": 50_000, "unit": "person", "mandatory": True}
    sights(record(extras=[boat]))
    assert cost().total_vnd == 300_000
    sights(record(extras=[{**boat, "price_vnd": 800_000, "unit": "boat"}]))
    assert (cost().status, cost().total_vnd) == ("partly", 200_000)
    assert "phí thuyền" in cost().note_vi


def test_a_mixed_trip_keeps_known_and_unknown_apart(sights: Sights) -> None:
    sights(
        record("wikidata:Q1"),
        record("wikidata:Q2", price_basis="reported", tariffs=[ticket(30_000)]),
        record("wikidata:Q3", admission="unverified", tariffs=[], price_basis=None),
        record("wikidata:Q4", admission="free", tariffs=[]),
    )
    trip = visiting.estimate_tickets(
        [(1, WEDNESDAY, f"wikidata:Q{i}", f"Điểm {i}", 540, 600) for i in range(1, 5)],
        travelers=2,
    )
    assert trip is not None
    assert (trip.official_vnd, trip.reported_vnd) == (200_000, 60_000)
    assert (trip.unknown_count, trip.complete) == (1, False)
    sentence = ticket_facts.tickets_sentence(trip)
    assert "200.000" in sentence and "60.000" in sentence and "Điểm 3" in sentence
    rows = {i.status: i.amount_vnd for i in ticket_facts.cost_items(trip)}
    assert rows == {"verified": 200_000, "reported": 60_000, "unknown": None}


def test_one_ticket_for_several_sights_is_paid_once(sights: Sights) -> None:
    old_town = {"key": "old-town", "name_vi": "vé phố cổ", "sights": 2}
    sights(*(record(f"wikidata:Q{i}", shared_ticket=old_town) for i in (1, 2, 3)))
    trip = visiting.estimate_tickets(
        [(1, WEDNESDAY, f"wikidata:Q{i}", f"Điểm {i}", 540, 600) for i in (1, 2, 3)], travelers=2
    )
    assert trip is not None
    assert [(s.status, s.total_vnd) for s in trip.stops] == [
        ("counted", 200_000),
        ("included", 0),
        ("unknown", None),  # past what one ticket opens: said, not guessed
    ]
    assert (trip.official_vnd, trip.complete) == (200_000, False)


# --- Opening hours --------------------------------------------------------------------------


def test_closed_and_unknown_are_different_answers(sights: Sights) -> None:
    sights(record(closed_days=[1], hours=[span("08:00", "17:00", (2, 3, 4, 5, 6, 7))]))
    assert visiting.openings(SITE, MONDAY) == []
    assert "nghỉ" in (visiting.hours_warning(SITE, MONDAY, 540, 600) or "")
    assert visiting.hours_warning(SITE, WEDNESDAY, 540, 600) is None
    sights(record())
    assert visiting.openings(SITE, MONDAY) is None
    assert visiting.hours_warning(SITE, MONDAY, 540, 600) is None


def test_last_entry_and_lunch_break_bound_the_visit(sights: Sights) -> None:
    sights(record(hours=[span("08:00", "11:30"), span("13:30", "17:00")], last_entry="16:00"))
    assert visiting.opening_start(SITE, WEDNESDAY, 480, 60) == 480
    assert visiting.opening_start(SITE, WEDNESDAY, 660, 60) == 810  # waits for the afternoon
    assert visiting.opening_start(SITE, WEDNESDAY, 970, 30) is None
    assert "ngoài giờ mở cửa" in (visiting.hours_warning(SITE, WEDNESDAY, 720, 780) or "")


def test_the_planner_moves_a_sight_off_its_closing_day(sights: Sights) -> None:
    stops = [place(i) for i in range(1, 5)]
    sights(
        record("wikidata:Q1", closed_days=[3], hours=[span("08:00", "17:00", (1, 2, 4, 5, 6, 7))])
    )
    windows = scheduling.day_windows(WEDNESDAY, 2, None, None)
    centres = scheduling.area_centres(stops, "danang-hoian")
    found = scheduling.allocate_by_hours(stops, windows, 3, centres)
    assert found.feasible
    assert "wikidata:Q1" in {p.id for p in found.buckets[1]}


def test_sights_closed_to_visitors_are_suggested_last(knowledge: Knowledge, sights: Sights) -> None:
    stops = [p for p in knowledge.places.values() if p.cluster == "hue"]
    sights(*(record(p.id) for p in stops))
    first = editorial.ordered(stops, [], Counter())[0]
    for shut in (
        {"operation": "temporarily_closed"},
        {"admission": "restricted", "operation": "unknown"},
    ):
        sights(record(first.id, **shut))
        assert visiting.off_limits(first.id)
        assert editorial.ordered(stops, [], Counter())[-1] == first
    sights(record(first.id, admission="restricted"))  # under repair, still worth seeing outside
    assert editorial.ordered(stops, [], Counter())[0] == first


def test_unmatched_hours_never_drop_a_chosen_sight(sights: Sights) -> None:
    stops = [place(1), place(2)]
    sights(record("wikidata:Q1", operation="temporarily_closed"))
    windows = scheduling.day_windows(WEDNESDAY, 1, None, None)
    found = scheduling.allocate_by_hours(
        stops, windows, 3, scheduling.area_centres(stops, "danang-hoian")
    )
    assert found.feasible
    assert {p.id for day in found.buckets for p in day} == {"wikidata:Q1", "wikidata:Q2"}


# --- Trips, assistant, pages and documents --------------------------------------------------


async def compose(knowledge: Knowledge, **changes: Any) -> JourneyCanvasState:
    _, _, canvas = await ConciergeToolRegistry(knowledge).execute(
        "compose_itinerary",
        {
            "destination_id_or_cluster": "hue",
            "origin": "SGN",
            "days": 3,
            "travelers": 4,
            "start_date": "2027-03-10",
            **changes,
        },
        JourneyCanvasState(),
    )
    assert canvas.composition is not None and canvas.composition.composition is not None
    return canvas


async def test_a_trip_counts_its_party_and_keeps_tickets_out_of_transport(
    knowledge: Knowledge,
) -> None:
    canvas = await compose(knowledge, child_ages=[8])
    result = canvas.composition
    assert result is not None and result.composition is not None
    tickets = result.composition.tickets
    assert tickets is not None
    assert (tickets.adults, tickets.child_ages) == (3, [8])
    assert len(tickets.stops) == sum(len(d.visits) for d in result.days)
    assert tickets.official_vnd == sum(
        s.total_vnd or 0 for s in tickets.stops if s.basis == "official"
    )
    assert canvas.budget_estimate is not None
    moving = result.composition.estimated_transport_subtotal_vnd
    assert canvas.budget_estimate.estimated_transport_subtotal_vnd == moving
    assert canvas.budget_estimate.total_trip_price_vnd is None

    changed, _ = await apply_workspace_mutation(
        canvas, WorkspaceMutationRequest(expected_revision=1, child_ages=[]), knowledge
    )
    assert changed.composition is not None and changed.composition.composition is not None
    retotal = changed.composition.composition.tickets
    assert retotal is not None and retotal.adults == 4
    with pytest.raises(WorkspaceValidationError):
        await apply_workspace_mutation(
            canvas, WorkspaceMutationRequest(expected_revision=1, child_ages=[3] * 4), knowledge
        )


async def test_a_saved_trip_keeps_the_prices_it_was_saved_with(
    knowledge: Knowledge, sights: Sights
) -> None:
    canvas = await compose(knowledge)
    assert canvas.composition is not None
    stored = json.loads(json.dumps(canvas.composition.model_dump(mode="json")))
    sights(
        *(
            record(v.place.id, tariffs=[ticket(9_000_000)])
            for d in canvas.composition.days
            for v in d.visits
        )
    )
    assert ReferenceResult.model_validate(stored) == canvas.composition
    del stored["composition"]["tickets"]  # saved before ticket data existed
    for field in ("child_ages",):
        stored["composition"]["request"].pop(field, None)
    older = ReferenceResult.model_validate(stored)
    assert older.composition is not None and older.composition.tickets is None


async def test_tickets_never_change_the_adora_fee(knowledge: Knowledge) -> None:
    canvas = await compose(knowledge)
    assert canvas.composition is not None
    with_tickets = canvas.composition.model_dump(mode="json")
    without = json.loads(json.dumps(with_tickets))
    without["composition"]["tickets"] = None
    quotes = [
        pricing(
            {
                "request": {"travelers": 4},
                "proposal": {"stops": [v for d in snapshot["days"] for v in d["visits"]]},
                "composition_snapshot": snapshot,
            },
            100_000,
            "a" * 64,
        )
        for snapshot in (with_tickets, without)
    ]
    assert quotes[0] == quotes[1]


async def test_the_assistant_answers_prices_from_checked_data(knowledge: Knowledge) -> None:
    provider = FakeConciergeProvider([])
    outcome, _ = await _collect_outcome(
        ConciergeOrchestrator(
            Settings(environment="test", gemini_planner_model="gemini-3.8-flash"),
            knowledge,
            provider=provider,
        ),
        user_text="Vé vào Đại Nội Huế bao nhiêu, mấy giờ mở cửa?",
        canvas=JourneyCanvasState(),
        ai_consent_granted=True,
    )
    assert outcome.provider_status == "checked-data-answer"
    sight = next(p for p in knowledge.published.values() if p.name == "Đại Nội Huế")
    assert visiting.price_headline(visiting._records()[sight.id]) in outcome.assistant_text


async def test_the_assistant_admits_an_unknown_price(knowledge: Knowledge, sights: Sights) -> None:
    sight = next(p for p in knowledge.published.values() if p.name == "Đại Nội Huế")
    sights(record(sight.id, admission="unverified", tariffs=[], price_basis=None, hours_basis=None))
    answer = ticket_facts.visiting_answer(
        "Giá vé Đại Nội Huế?", JourneyCanvasState(), knowledge, travelers=2
    )
    assert answer is not None
    assert "chưa tìm được thông tin đủ tin cậy" in answer
    assert "₫" not in answer and "miễn phí" not in answer.lower()


@pytest.mark.parametrize(
    ("text", "asked"),
    [
        ("Vé Đèo Ngang bao nhiêu tiền?", True),
        ("Vé Đại Nội Huế bao nhiêu", True),
        ("Vé Đà Nẵng đi Hà Nội bao nhiêu?", False),
        ("Vé máy bay ra thăm Đại Nội Huế bao nhiêu?", False),
        ("Từ Đại Nội Huế về Đèo Ngang bao nhiêu km?", False),
    ],
)
def test_a_price_question_may_name_the_sight_instead_of_saying_entry_price(
    knowledge: Knowledge, text: str, asked: bool
) -> None:
    assert ticket_facts.asks_about_visiting(text, knowledge) is asked


async def test_an_invented_price_is_replaced_by_the_checked_one(
    knowledge: Knowledge, sights: Sights
) -> None:
    sight = next(p for p in knowledge.published.values() if p.name == "Đại Nội Huế")
    sights(record(sight.id, hours=[span("07:00", "17:30")]))
    canvas = await compose(knowledge)
    told = validate_and_reconcile_narrative(
        "Đại Nội Huế có vé tham quan 350.000đ. Đại Nội Huế mở cửa lúc 05:00.",
        canvas,
        knowledge=knowledge,
    )
    assert "350.000" not in told.text and "05:00" not in told.text
    assert "100.000" in told.text and "07:00" in told.text

    sights(record(sight.id, price_basis="historical", price_as_of="2019-01-01"))
    old = validate_and_reconcile_narrative(
        "Giá vé Đại Nội Huế là 100.000đ.", canvas, knowledge=knowledge
    )
    assert "năm 2019" in old.text


def test_ages_are_read_from_a_message() -> None:
    from app.modules.concierge.orchestrator import _trip_norm

    assert child_ages(_trip_norm("2 người lớn và 2 bé 5 tuổi, 8 tuổi")) == [5, 8]
    assert child_ages(_trip_norm("đi 3 ngày cùng bố 70 tuổi")) == []


@pytest.mark.parametrize("region", ["ha-noi", "hue", "da-lat", "phu-quoc"])
def test_region_and_sight_pages_carry_visiting_facts(knowledge: Knowledge, region: str) -> None:
    detail = get_destination_detail(knowledge, region)
    assert detail is not None
    for activity in detail["representative_activities"]:
        assert activity["visiting"] == visiting.public_view(activity["id"])


def test_the_dossier_shows_tickets_only_when_the_journey_has_them(sights: Sights) -> None:
    receipt = {
        "mode": "sepay_commercial",
        "order_id": "00000000-0000-4000-8000-000000000001",
        "transaction_id": "900000001",
        "payment_reference": "ADORAFIXTURE00000000",
        "journey_id": "00000000-0000-4000-8000-000000000002",
        "journey_revision": 2,
        "service_name": "Gói lập kế hoạch",
        "amount_vnd": 148_500,
        "timestamp_display": "20/12/2026 10:00:00 (UTC+7)",
    }

    def text_of(result: ReferenceResult) -> str:
        pages = PdfReader(io.BytesIO(commercial_dossier_pdf(result, receipt))).pages
        return " ".join(" ".join(page.extract_text().split()) for page in pages)

    result = itinerary()
    assert "Vé tham quan" not in text_of(result).replace("vé tham quan", "")
    assert result.composition is not None
    visit = result.days[0].visits[0].place
    sights(record(visit.id, tariffs=[ticket(70_000)]))
    priced = result.model_copy(
        update={
            "composition": result.composition.model_copy(
                update={"tickets": visiting.tickets_for(result)}
            )
        }
    )
    travelers = result.composition.request.travelers
    assert visiting.vnd(70_000 * travelers).split("\u00a0")[0] in text_of(priced)


# --- The build script -----------------------------------------------------------------------


def researched(**changes: Any) -> dict[str, Any]:
    row = {
        "poi_id": SITE,
        "admission": "paid",
        "operation": "operating",
        "tariffs": [ticket(100_000)],
        "evidence": [
            {
                "supports": ["price", "hours"],
                "url": "https://example.test/ve",
                "publisher": "Ban quản lý",
                "kind": "official",
                "published": "2026-01-01",
                "effective": None,
                "quote": "Giá vé 100.000 đồng/người, mở cửa 8h00–17h00",
            }
        ],
    }
    return build.normalized({**row, **changes})


def test_sound_research_passes() -> None:
    assert build.problems(researched(hours=[span("08:00", "17:00")])) == []


@pytest.mark.parametrize(
    ("changes", "complaint"),
    [
        ({"tariffs": [ticket(-1)]}, "price -1"),
        ({"tariffs": [ticket(120_000)]}, "no quotation states this price"),
        ({"tariffs": [ticket(100_000), ticket(90_000)]}, "two prices"),
        ({"admission": "free"}, "free with a paid entry ticket"),
        ({"admission": "unverified"}, "unverified with a price"),
        ({"admission": "conditional"}, "condition not explained"),
        (
            {"admission": "free", "tariffs": [], "shared_ticket": {"key": "a", "name_vi": "vé"}},
            "shared ticket",
        ),
        ({"free_dates": ["13-01"]}, "bad free date"),
        ({"evidence": []}, "admission without price evidence"),
        ({"hours": [span("17:00", "08:00")]}, "after closing"),
        ({"hours": [span("08:00", "12:00"), span("11:00", "17:00")]}, "overlapping"),
        ({"hours": [span("08:00", "17:00")], "closed_days": [1]}, "open on a closing day"),
        ({"hours": [span("08:00", "17:00")], "last_entry": "18:00"}, "last entry outside"),
    ],
)
def test_misleading_research_is_refused(changes: dict[str, Any], complaint: str) -> None:
    assert any(complaint in found for found in build.problems(researched(**changes)))


@pytest.mark.parametrize(
    ("quote", "amount", "stated"),
    [
        ("vé 65.000đ/người", 65_000, True),
        ("VND65,000 each", 65_000, True),
        ("vé 65k", 65_000, True),
        ("1,35 triệu đồng", 1_350_000, True),
        ("vé 165.000đ", 65_000, False),
        ("vé 650.000đ", 65_000, False),
    ],
)
def test_a_quotation_must_name_the_sum(quote: str, amount: int, stated: bool) -> None:
    assert build.says_amount(quote, amount) is stated


def test_old_and_replaced_prices_are_not_current() -> None:
    page = researched()["evidence"][0]
    assert build.basis_of([page], "price") == ("official", "2026-01-01")
    assert build.basis_of([{**page, "published": "2019-01-01"}], "price")[0] == "historical"
    assert build.basis_of([{**page, "kind": "guide"}], "price")[0] == "reported"
    assert build.basis_of([page], "price", "2026-06-01")[0] == "historical"
    older_guide = {**page, "kind": "guide", "published": "2024-03-01"}
    assert build.basis_of([older_guide], "price")[0] == "historical"
    assert build.basis_of([older_guide], "free")[0] == "reported"  # free entry changes less often
