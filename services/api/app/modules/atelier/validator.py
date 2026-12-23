"""Grounded deterministic proposal checks. Catalog and measurements are trusted inputs."""

from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from pydantic import Field

from app.modules.atelier.pricing import Contract, PriceResult


class Candidate(Contract):
    id: UUID
    destination_id: UUID
    active: bool
    intensity: int = Field(ge=1, le=3)
    accessibility: Literal["accessible", "excluded", "unknown"] = "unknown"
    max_group: int | None = Field(default=None, ge=1)
    minimum_minutes: int = Field(default=15, ge=1, le=1440)
    # None = unknown/untrusted; missing weekday = unknown; empty windows = closed.
    opening_hours: dict[int, tuple[tuple[int, int], ...]] | None = None


class Stop(Contract):
    place_id: UUID
    day: int = Field(ge=1, le=7)
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(gt=0, le=1440)


class Proposal(Contract):
    destination_id: UUID
    start_date: date
    days: int = Field(ge=1, le=7)
    travelers: int = Field(ge=1, le=12)
    pace: Literal["slow", "balanced", "active"]
    stops: tuple[Stop, ...] = Field(max_length=49)
    require_accessible: bool = False
    excluded_places: frozenset[UUID] = frozenset()
    allow_repeats: bool = False
    budget_vnd: int | None = Field(default=None, ge=0, le=10**15)
    max_daily_geodesic_meters: int = Field(default=30000, ge=1, le=1000000)


class Leg(Contract):
    geodesic_meters: float = Field(ge=0, allow_inf_nan=False)
    transfer_minutes: int | None = Field(default=None, ge=0)
    transfer_kind: Literal["estimate", "verified_road"] = "estimate"


class Violation(Contract):
    code: str
    severity: Literal["error", "warning"]
    day: int | None = None
    place_id: UUID | None = None
    explanation: str
    corrective_action: str


class ValidationResult(Contract):
    valid: bool
    violations: tuple[Violation, ...]


def validate_itinerary(
    proposal: Proposal,
    catalog: dict[UUID, Candidate],
    pricing: PriceResult,
    legs: dict[tuple[UUID, UUID], Leg],
) -> ValidationResult:
    issues: list[Violation] = []

    def issue(
        code: str,
        why: str,
        action: str,
        stop: Stop | None = None,
        warning: bool = False,
        day: int | None = None,
    ) -> None:
        issues.append(
            Violation(
                code=code,
                severity="warning" if warning else "error",
                day=stop.day if stop else day,
                place_id=stop.place_id if stop else None,
                explanation=why,
                corrective_action=action,
            )
        )

    if {s.day for s in proposal.stops} != set(range(1, proposal.days + 1)):
        issue(
            "DAY_COVERAGE", "Day indexes must cover exactly the requested duration", "Repair days"
        )
    seen: set[UUID] = set()
    previous: Stop | None = None
    daily_counts: dict[int, int] = {}
    daily_distances: dict[int, float] = {}
    for stop in proposal.stops:
        candidate = catalog.get(stop.place_id)
        if candidate is None or candidate.id != stop.place_id or not candidate.active:
            issue(
                "CATALOG_GROUNDING",
                "Unknown or inactive catalog place",
                "Choose active candidate",
                stop,
            )
        else:
            if candidate.destination_id != proposal.destination_id:
                issue(
                    "DESTINATION", "Place is outside the journey destination", "Replace place", stop
                )
            if proposal.require_accessible:
                if candidate.accessibility == "excluded":
                    issue(
                        "ACCESSIBILITY",
                        "Place conflicts with confirmed access needs",
                        "Replace place",
                        stop,
                    )
                elif candidate.accessibility == "unknown":
                    issue(
                        "ACCESS_UNKNOWN",
                        "Accessibility is unverified",
                        "Confirm access",
                        stop,
                    )
            if proposal.pace == "slow" and candidate.intensity > 1:
                issue(
                    "INTENSITY",
                    "Activity exceeds slow-pace intensity",
                    "Choose gentler activity",
                    stop,
                )
            if candidate.max_group is not None and proposal.travelers > candidate.max_group:
                issue(
                    "GROUP_CAPACITY", "Group exceeds known capacity", "Choose suitable venue", stop
                )
            if stop.end_minute - stop.start_minute < candidate.minimum_minutes:
                issue(
                    "VISIT_DURATION",
                    "Visit is shorter than reference minimum",
                    "Allow more time",
                    stop,
                )
            weekday = (proposal.start_date + timedelta(days=stop.day - 1)).weekday()
            windows = (candidate.opening_hours or {}).get(weekday)
            if windows is None:
                issue(
                    "HOURS_UNKNOWN",
                    "Opening hours are unknown",
                    "Verify hours before travel",
                    stop,
                    True,
                )
            elif any(not 0 <= start < end <= 1440 for start, end in windows):
                issue(
                    "HOURS_INVALID", "Trusted hours input is malformed", "Repair source data", stop
                )
            elif not any(
                start <= stop.start_minute < stop.end_minute <= end for start, end in windows
            ):
                issue("VENUE_CLOSED", "Stop is outside known opening windows", "Reschedule", stop)
        if stop.place_id in proposal.excluded_places:
            issue("USER_RESTRICTION", "User explicitly excluded this place", "Remove stop", stop)
        if stop.place_id in seen and not proposal.allow_repeats:
            issue("DUPLICATE_STOP", "Repeated place is not allowed", "Remove duplicate", stop)
        seen.add(stop.place_id)
        if stop.end_minute <= stop.start_minute:
            issue("TIME_WINDOW", "End must follow start", "Repair time window", stop)
        daily_counts[stop.day] = daily_counts.get(stop.day, 0) + 1
        if previous:
            if stop.day < previous.day or (
                stop.day == previous.day and stop.start_minute < previous.end_minute
            ):
                issue("TIME_ORDER", "Days/times overlap or are out of order", "Reorder stops", stop)
            if stop.day == previous.day:
                leg = legs.get((previous.place_id, stop.place_id))
                if leg is None:
                    issue(
                        "SPATIAL_UNKNOWN",
                        "Spatial measurement unavailable",
                        "Measure candidate leg",
                        stop,
                        True,
                    )
                else:
                    daily_distances[stop.day] = (
                        daily_distances.get(stop.day, 0) + leg.geodesic_meters
                    )
                    if leg.transfer_kind != "verified_road":
                        issue(
                            "TRANSFER_ESTIMATE",
                            "Distance is geodesic, not driving distance; time is estimated",
                            "Confirm road routing before travel",
                            stop,
                            True,
                        )
                    if leg.transfer_minutes is not None and (
                        stop.start_minute - previous.end_minute < leg.transfer_minutes
                    ):
                        issue(
                            "TRANSFER_GAP",
                            "Transfer allowance is too short",
                            "Add transfer time",
                            stop,
                            leg.transfer_kind != "verified_road",
                        )
        previous = stop
    cap = {"slow": 3, "balanced": 5, "active": 7}[proposal.pace]
    for day, count in daily_counts.items():
        if count > cap:
            issue(
                "DAILY_CAPACITY", f"Day {day} exceeds pace capacity", "Reduce daily stops", day=day
            )
    for day, distance in daily_distances.items():
        if distance > proposal.max_daily_geodesic_meters:
            issue(
                "GEOGRAPHIC_SPAN",
                "Daily geodesic travel exceeds configured limit",
                "Cluster places",
                day=day,
            )
    if pricing.destination_id != proposal.destination_id:
        issue(
            "PRICING_DESTINATION", "Pricing belongs to another destination", "Recalculate pricing"
        )
    if pricing.travelers != proposal.travelers or pricing.days != proposal.days:
        issue(
            "PRICING_CONTEXT",
            "Pricing duration/group does not match proposal",
            "Recalculate pricing",
        )
    if proposal.budget_vnd is not None:
        if pricing.total_vnd is None:
            issue(
                "BUDGET_UNKNOWN",
                "Unknown prices prevent confirming the budget",
                "Resolve missing prices",
            )
        elif pricing.total_vnd > proposal.budget_vnd:
            issue(
                "BUDGET_EXCEEDED",
                "Illustrative total exceeds explicit budget",
                "Revise scope or budget",
            )
    elif not pricing.complete:
        issue("COST_UNKNOWN", "Some prices are unknown", "Resolve costs", warning=True)
    return ValidationResult(
        valid=not any(i.severity == "error" for i in issues), violations=tuple(issues)
    )
