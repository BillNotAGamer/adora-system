"""Grounded reference-only planning; operational Atelier eligibility is never bypassed."""

from collections import Counter
from typing import Literal

from pydantic import ValidationError

from app.modules.atelier.ai_provider import AIError, Provider
from app.modules.demo_planning import editorial, scheduling
from app.modules.demo_planning.knowledge import Knowledge, distance
from app.modules.demo_planning.regions import REGIONS
from app.modules.demo_planning.scheduling import visit_minutes
from app.modules.demo_planning.schemas import (
    ReferenceDay,
    ReferencePlace,
    ReferenceProposal,
    ReferenceRequest,
    ReferenceResult,
    ReferenceStop,
    ReferenceVisit,
)

DISCLAIMER = (
    "Reference-only deterministic preview, not live AI. Source identities and coordinates are "
    "not guarantees of opening hours, access, availability or feasibility. "
    "Confirm details directly. "
    "No bookable prices; all costs remain unknown. Internal research use only."
)


class PreviewError(ValueError):
    pass


def candidates(knowledge: Knowledge, request: ReferenceRequest) -> dict[str, ReferencePlace]:
    return {
        key: p
        for key, p in knowledge.places.items()
        if p.cluster == request.cluster
        and (set(p.topics) | editorial.interests(p)) & set(request.interests)
    }


# One long visit, such as a mountain or a tunnel complex, is a full day on its own.
FULL_DAY_VISIT_MINUTES = 240
# Above 1, so the area with the most sights keeps its lead before a small neighbour gets a day.
AREA_WEIGHT = 1.3


def _is_full(chosen: list[ReferencePlace], per_day: int) -> bool:
    return (
        len(chosen) >= min(2, per_day)
        or sum(visit_minutes(p) for p in chosen) >= FULL_DAY_VISIT_MINUTES
    )


def _fill_day(
    options: list[ReferencePlace],
    per_day: int,
    max_km: float,
    centre: scheduling.Point | None,
    used: Counter[str],
    inter_area: int,
) -> list[ReferencePlace]:
    """The best-ranked stops that fit one day by distance and by opening time of the day.

    Starts from the best sight that has another one within reach, so a lone far-away sight does
    not take a whole day while the rest of the area waits.
    """
    window = scheduling.DayWindow(
        day=1, low=scheduling.DEFAULT_DAY_START_MINUTE, high=scheduling.DEFAULT_DAY_END_MINUTE
    )
    ranked = editorial.ordered(options, [], used)
    fallback: list[ReferencePlace] = []
    for first in ranked:
        chosen = [first]
        length = 0.0
        while len(chosen) < per_day:
            reachable = [
                p
                for p in options
                if p not in chosen
                and length + distance(chosen[-1], p) <= max_km
                and scheduling.time_day([*chosen, p], window, centre, inter_area=inter_area)
                is not None
            ]
            if not reachable:
                break
            point = editorial.ordered(reachable, chosen, used)[0]
            length += distance(chosen[-1], point)
            chosen.append(point)
        if _is_full(chosen, per_day):
            return chosen
        fallback = fallback or chosen
    return fallback


def propose(
    pool: dict[str, ReferencePlace],
    request: ReferenceRequest,
    centres: dict[str, scheduling.Point] | None = None,
) -> ReferenceProposal:
    """Day-by-day stops: consecutive days stay in one area, each filled before the next one."""
    remaining = dict(sorted(pool.items()))
    if centres is None:
        centres = scheduling.area_centres(remaining.values(), request.cluster)
    per_day = scheduling.stops_per_day(request.pace)
    categories: Counter[str] = Counter()
    planned: dict[str, list[list[ReferencePlace]]] = {}
    sights = Counter(p.area for p in pool.values())
    came_from = ""
    for area in REGIONS[request.cluster].areas:
        days = planned.setdefault(area.key, [])
        while len(days) < request.days:
            options = [p for p in remaining.values() if p.area == area.key]
            if not options:
                break
            chosen = _fill_day(
                options,
                per_day,
                request.max_daily_geodesic_km,
                centres.get(area.key),
                categories,
                # The first day in a new area starts with the ride there.
                scheduling.area_change_minutes(came_from, area.key, centres)
                if came_from and not days
                else 0,
            )
            days.append(chosen)
            for place in chosen:
                remaining.pop(place.id)
                category = editorial.SELECTION.get(place.id, (place.taxonomy, (), 0))[0]
                categories[category] += 1

        came_from = area.key if days else came_from

    # Share the days out: full days first, and every area gets a turn before one area dominates.
    shares = dict.fromkeys(planned, 0)
    for _ in range(request.days):
        open_areas = [a for a, days in planned.items() if shares[a] < len(days)]
        if not open_areas:
            break
        shares[
            max(
                open_areas,
                key=lambda a: (
                    _is_full(planned[a][shares[a]], per_day),
                    sights[a] ** AREA_WEIGHT / (shares[a] + 1),
                ),
            )
        ] += 1
    stops: list[ReferenceStop] = []
    day = 0
    for area_key, share in shares.items():
        for chosen in planned[area_key][:share]:
            day += 1
            stops.extend(ReferenceStop(reference_id=place.id, day=day) for place in chosen)
    return ReferenceProposal(stops=stops)


def validate_proposal(
    proposal: ReferenceProposal, pool: dict[str, ReferencePlace], request: ReferenceRequest
) -> None:
    seen: set[str] = set()
    day_points: dict[int, list[ReferencePlace]] = {}
    for stop in proposal.stops:
        if stop.reference_id not in pool or stop.reference_id in seen or stop.day > request.days:
            raise PreviewError("invalid_source_grounding_or_duplicate")
        seen.add(stop.reference_id)
        day_points.setdefault(stop.day, []).append(pool[stop.reference_id])
    cap = {"slow": 2, "balanced": 3, "active": 4}[request.pace]
    for points in day_points.values():
        if len(points) > cap or len({p.area for p in points}) != 1:
            raise PreviewError("invalid_day_grouping")
        total = sum(distance(a, b) for a, b in zip(points, points[1:], strict=False))
        if total > request.max_daily_geodesic_km:
            raise PreviewError("geographic_constraint_unsatisfied")


async def plan(
    knowledge: Knowledge,
    request: ReferenceRequest,
    provider: Provider | None = None,
    *,
    authored_proposal: ReferenceProposal | None = None,
) -> ReferenceResult:
    pool = candidates(knowledge, request)
    warnings = [
        DISCLAIMER,
        "Visit durations are planning estimates, not verified operator schedules. "
        "Geodesic grouping distance is not road distance or travel time.",
        "Accessibility, activity intensity and group capacity are unverified.",
    ]
    decisions = [d for d in knowledge.decisions if d.cluster == request.cluster]
    rejected = dict(Counter(reason for d in decisions for reason in d.reasons))
    if request.notes.strip():
        warnings.append(
            "Free-text notes were retained but not interpreted by this deterministic preview."
        )
    unsupported = request.require_verified_access or request.require_verified_budget
    if unsupported:
        warnings.append(
            "Verified access or a guaranteed budget cannot be satisfied from these sources."
        )
        proposal = ReferenceProposal(stops=[])
    elif authored_proposal is not None:
        proposal = authored_proposal
    elif provider is None:
        proposal = propose(
            pool,
            request,
            scheduling.area_centres(knowledge.places.values(), request.cluster),
        )
    else:
        # Model-ready dependency seam only. HTTP route never installs a live provider.
        # No source names, prose, URLs, raw tags or user notes reach the proposal model.
        payload = {
            "synthetic_only": False,
            "days": request.days,
            "candidates": [
                {
                    "id": p.id,
                    "area": p.area,
                    "topics": p.topics,
                    "latitude": p.latitude,
                    "longitude": p.longitude,
                }
                for p in pool.values()
            ],
        }
        try:
            model, _usage = await provider.request("reference_plan", payload)
            proposal = ReferenceProposal.model_validate_json(model.model_dump_json())
        except AIError:
            raise PreviewError("provider_unavailable") from None
        except (ValidationError, ValueError):
            raise PreviewError("invalid_provider_structure") from None
    if not unsupported:
        validate_proposal(proposal, pool, request)
    days = []
    for number in range(1, request.days + 1):
        points = [pool[s.reference_id] for s in proposal.stops if s.day == number]
        visits = [
            ReferenceVisit(
                place=p,
                estimated_visit_minutes=visit_minutes(p),
                geodesic_from_previous_km=round(distance(points[i - 1], p), 3) if i else None,
            )
            for i, p in enumerate(points)
        ]
        days.append(
            ReferenceDay(day=number, area=points[0].area if points else "unresolved", visits=visits)
        )
    expected = request.days * {"slow": 2, "balanced": 3, "active": 4}[request.pace]
    status: Literal["complete", "partial", "unsupported"] = (
        "unsupported"
        if unsupported
        else "complete"
        if len(proposal.stops) == expected
        else "partial"
    )
    if status == "partial":
        warnings.append(
            "Insufficient matching or geographically compatible references for all slots; "
            "empty slots/days are left empty, not invented."
        )
    area_count = len(REGIONS[request.cluster].areas)
    if area_count > 1:
        if request.days < area_count and not unsupported:
            status = "partial"
            warnings.append("These days cannot cover every area with separate-day grouping.")
        warnings.append("Areas stay on separate days; inter-area transport is unverified.")
    return ReferenceResult(
        status=status,
        request=request,
        batch=knowledge.batch,
        manifest_sha256=knowledge.manifest_sha256,
        considered=len(decisions),
        eligible=len(pool),
        rejection_counts=rejected,
        days=days,
        warnings=warnings,
    )
