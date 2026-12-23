"""TEST ONLY — SYNTHETIC DATA; no tourism facts, network or model calls."""

from datetime import date
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.modules.atelier.pricing import (
    MAX_VND,
    PriceRequest,
    PricingProfile,
    Tier,
    price,
)
from app.modules.atelier.validator import Candidate, Leg, Proposal, Stop, validate_itinerary

D1, D2, P1, P2 = (UUID(int=i) for i in (10, 20, 101, 102))


def profile(destination: UUID = D1, tier: Tier = "balanced", rate: int = 101) -> PricingProfile:
    return PricingProfile(
        destination_id=destination,
        tier=tier,
        version=1,
        provenance="TEST ONLY — SYNTHETIC DATA",
        nightly_room_vnd=rate,
        daily_vehicle_vnd=rate,
        daily_food_per_person_vnd=rate,
        daily_activity_per_person_vnd=rate,
    )


@pytest.mark.parametrize("travelers", range(1, 13))
@pytest.mark.parametrize("days", range(1, 8))
@pytest.mark.parametrize("tier", ["lean", "balanced", "curated"])
def test_pricing_integer_invariants(travelers: int, days: int, tier: Tier) -> None:
    result = price(
        PriceRequest(destination_id=D1, travelers=travelers, days=days, tier=tier),
        profile(tier=tier),
    )
    assert result.total_vnd == sum(
        item.amount_vnd for item in result.items if item.amount_vnd is not None
    )
    assert result.per_person_vnd == (result.total_vnd + travelers - 1) // travelers
    assert result.items[0].amount_vnd == (days - 1) * ((travelers + 1) // 2) * 101
    assert result.items[1].amount_vnd == days * ((travelers + 3) // 4) * 101
    assert all(type(item.amount_vnd) is int for item in result.items)


def test_free_unknown_and_rounding() -> None:
    request = PriceRequest(
        destination_id=D1, travelers=3, days=1, tier="balanced", activity_costs_per_person=(0,)
    )
    result = price(request, profile())
    assert result.items[0].amount_vnd == result.items[3].amount_vnd == 0
    assert result.items[-1].amount_vnd == 33  # ceil((101+303)*800/10000)
    unknown = price(request.model_copy(update={"activity_costs_per_person": (None,)}), profile())
    assert unknown.total_vnd is None and unknown.per_person_vnd is None
    assert not unknown.complete and unknown.items[3].amount_vnd is None


@pytest.mark.parametrize(
    "field,value",
    [("travelers", 0), ("travelers", 13), ("days", 0), ("days", 8), ("travelers", True)],
)
def test_invalid_request(field: str, value: object) -> None:
    args: dict[str, object] = dict(destination_id=D1, travelers=1, days=1, tier="balanced")
    args[field] = value
    with pytest.raises(ValidationError):
        PriceRequest.model_validate(args)


def test_negative_overflow_and_refinement() -> None:
    with pytest.raises(ValidationError):
        PricingProfile.model_validate({**profile().model_dump(), "nightly_room_vnd": -1})
    request = PriceRequest(destination_id=D1, travelers=12, days=7, tier="balanced")
    with pytest.raises(ValueError):
        price(request, profile(rate=MAX_VND))
    with pytest.raises(ValueError):
        price(request.model_copy(update={"activity_costs_per_person": (-1,)}), profile())
    assert price(request, profile(rate=200)).total_vnd > price(request, profile(rate=100)).total_vnd
    with pytest.raises(ValueError):
        price(request, profile(D2))


def journey() -> Proposal:
    return Proposal(
        destination_id=D1,
        start_date=date(2026, 11, 25),
        days=1,
        travelers=2,
        pace="balanced",
        stops=(Stop(place_id=P1, day=1, start_minute=540, end_minute=600),),
    )


def candidate() -> Candidate:
    return Candidate(
        id=P1,
        destination_id=D1,
        active=True,
        intensity=1,
        opening_hours={2: ((480, 1080),)},
        accessibility="accessible",
    )


def codes(proposal: Proposal, records: dict[UUID, Candidate]) -> set[str]:
    request = PriceRequest(destination_id=D1, travelers=2, days=1, tier="balanced")
    return {
        i.code
        for i in validate_itinerary(proposal, records, price(request, profile()), {}).violations
    }


@pytest.mark.parametrize(
    "change,expected",
    [
        ({"active": False}, "CATALOG_GROUNDING"),
        ({"destination_id": D2}, "DESTINATION"),
        ({"opening_hours": {2: ()}}, "VENUE_CLOSED"),
        ({"opening_hours": None}, "HOURS_UNKNOWN"),
        ({"max_group": 1}, "GROUP_CAPACITY"),
        ({"minimum_minutes": 100}, "VISIT_DURATION"),
    ],
)
def test_candidate_rules(change: dict[str, object], expected: str) -> None:
    assert expected in codes(journey(), {P1: candidate().model_copy(update=change)})


def test_valid_unknown_and_restrictions() -> None:
    request = PriceRequest(destination_id=D1, travelers=2, days=1, tier="balanced")
    valid = validate_itinerary(journey(), {P1: candidate()}, price(request, profile()), {})
    assert valid.valid and not valid.violations
    assert "CATALOG_GROUNDING" in codes(journey(), {})
    assert "USER_RESTRICTION" in codes(
        journey().model_copy(update={"excluded_places": frozenset({P1})}), {P1: candidate()}
    )
    accessible = journey().model_copy(update={"require_accessible": True})
    assert "ACCESSIBILITY" in codes(
        accessible, {P1: candidate().model_copy(update={"accessibility": "excluded"})}
    )
    assert "ACCESS_UNKNOWN" in codes(
        accessible, {P1: candidate().model_copy(update={"accessibility": "unknown"})}
    )
    assert "INTENSITY" in codes(
        journey().model_copy(update={"pace": "slow"}),
        {P1: candidate().model_copy(update={"intensity": 3})},
    )


def test_days_overlap_duplicates_and_density() -> None:
    base = journey()
    stop = base.stops[0]
    repeated = base.model_copy(update={"stops": (stop, stop, stop, stop, stop, stop)})
    assert {"DUPLICATE_STOP", "TIME_ORDER", "DAILY_CAPACITY"} <= codes(repeated, {P1: candidate()})
    assert "DAY_COVERAGE" in codes(base.model_copy(update={"days": 2}), {P1: candidate()})
    invalid = stop.model_copy(update={"end_minute": 500})
    assert "TIME_WINDOW" in codes(base.model_copy(update={"stops": (invalid,)}), {P1: candidate()})


def test_spatial_and_budget_constraints() -> None:
    base = journey()
    other = Stop(place_id=P2, day=1, start_minute=610, end_minute=650)
    base = base.model_copy(update={"stops": (*base.stops, other), "budget_vnd": 1})
    records = {P1: candidate(), P2: candidate().model_copy(update={"id": P2})}
    request = PriceRequest(destination_id=D1, travelers=2, days=1, tier="balanced")
    result = validate_itinerary(
        base,
        records,
        price(request, profile()),
        {(P1, P2): Leg(geodesic_meters=80000, transfer_minutes=60, transfer_kind="verified_road")},
    )
    assert {"GEOGRAPHIC_SPAN", "TRANSFER_GAP", "BUDGET_EXCEEDED"} <= {
        i.code for i in result.violations
    }
    assert not result.valid
    unknown = price(request, profile().model_copy(update={"daily_food_per_person_vnd": None}))
    assert "BUDGET_UNKNOWN" in {
        i.code for i in validate_itinerary(base, records, unknown, {}).violations
    }


def test_two_destinations_different_coordinates_and_profiles() -> None:
    # Synthetic coordinate specimens; injected distances are not road routing.
    specimens = [(D1, ((0, 0), (0, 0.01)), 1113.0, 101), (D2, ((20, 20), (20, 20.005)), 523.0, 303)]
    totals = []
    for destination, coordinates, distance, rate in specimens:
        assert coordinates[0] != coordinates[1]
        p = journey().model_copy(
            update={
                "destination_id": destination,
                "stops": (
                    Stop(place_id=P1, day=1, start_minute=540, end_minute=600),
                    Stop(place_id=P2, day=1, start_minute=700, end_minute=760),
                ),
            }
        )
        catalog = {
            key: candidate().model_copy(update={"id": key, "destination_id": destination})
            for key in (P1, P2)
        }
        cost = price(
            PriceRequest(destination_id=destination, travelers=2, days=1, tier="balanced"),
            profile(destination, rate=rate),
        )
        result = validate_itinerary(p, catalog, cost, {(P1, P2): Leg(geodesic_meters=distance)})
        assert result.valid
        assert "TRANSFER_ESTIMATE" in {i.code for i in result.violations}
        totals.append(cost.total_vnd)
    assert totals[0] != totals[1]
