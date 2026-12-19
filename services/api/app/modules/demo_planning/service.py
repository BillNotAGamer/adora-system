"""Grounded reference-only planning; operational Atelier eligibility is never bypassed."""

from collections import Counter
from typing import Literal

from pydantic import ValidationError

from app.modules.atelier.ai_provider import AIError, Provider
from app.modules.demo_planning import editorial
from app.modules.demo_planning.knowledge import Knowledge, distance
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


def batch_of(
    knowledge: Knowledge,
) -> Literal["coverage-20261126-final-v2", "adora-verified-attractions-v1"]:
    if knowledge.catalog_profile == "verified_attractions":
        return "adora-verified-attractions-v1"
    return "coverage-20261126-final-v2"


def candidates(knowledge: Knowledge, request: ReferenceRequest) -> dict[str, ReferencePlace]:
    return {
        key: p
        for key, p in knowledge.places.items()
        if p.cluster == request.cluster
        and (set(p.topics) | editorial.interests(p)) & set(request.interests)
    }


def propose(pool: dict[str, ReferencePlace], request: ReferenceRequest) -> ReferenceProposal:
    remaining = dict(sorted(pool.items()))
    areas = sorted({p.area for p in remaining.values()})
    stops = []
    per_day = {"slow": 2, "balanced": 3, "active": 4}[request.pace]
    categories: Counter[str] = Counter()
    for day in range(1, request.days + 1):
        if not areas:
            break
        area = areas[(day - 1) % len(areas)]
        chosen: list[ReferencePlace] = []
        length = 0.0
        for _ in range(per_day):
            options = [p for p in remaining.values() if p.area == area]
            options = editorial.ordered(options, chosen, categories)
            if not options:
                break
            point = options[0]
            delta = distance(chosen[-1], point) if chosen else 0
            if length + delta > request.max_daily_geodesic_km:
                break
            stops.append(ReferenceStop(reference_id=point.id, day=day))
            chosen.append(point)
            remaining.pop(point.id)
            categories[editorial.SELECTION.get(point.id, (point.taxonomy, (), 0))[0]] += 1
            length += delta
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
        proposal = propose(pool, request)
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
    if request.cluster == "danang-hoian":
        if request.days < 2 and not unsupported:
            status = "partial"
            warnings.append("One day cannot cover both areas with separate-day grouping.")
        warnings.append(
            "Da Nang and Hoi An stay on separate days; inter-area transport is unverified."
        )
    return ReferenceResult(
        status=status,
        request=request,
        batch=batch_of(knowledge),
        manifest_sha256=knowledge.manifest_sha256,
        considered=len(decisions),
        eligible=len(pool),
        rejection_counts=rejected,
        days=days,
        warnings=warnings,
    )
