"""Deterministic internal discovery and simulated composition; no live AI or supplier I/O."""

import hashlib
import json
import math
from collections import Counter
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal, cast
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException

from app.modules.demo_planning import editorial
from app.modules.demo_planning.knowledge import Knowledge, canonical_sha256
from app.modules.demo_planning.router import get_knowledge
from app.modules.demo_planning.schemas import (
    Interest,
    ReferenceProposal,
    ReferenceRequest,
    ReferenceResult,
    ReferenceStop,
    ReferenceVisit,
)
from app.modules.demo_planning.service import candidates, plan, validate_proposal
from app.modules.demo_planning.smart_schemas import (
    AccommodationArea,
    Composition,
    HubReference,
    LocalLeg,
    ScheduleDay,
    SmartRequest,
    TimedStop,
    TransportOption,
)

FOLDER = Path(__file__).resolve().parents[5] / "data/demo05"
ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
CLUSTER_HUB = {"hanoi": "HAN", "dalat": "DLI", "danang-hoian": "DAD"}
INTENTS = {
    "relaxation": "Unhurried places and rest; editorial nature affinity",
    "nature": "Outdoor/natural landscape references",
    "culture": "Museum and cultural identity references",
    "discovery": "Open exploration of eligible references",
    "adventure": "Outdoor interest only; no safety/activity certification",
    "family": "Group-aware pacing only; child suitability unverified",
    "wellness": "Rest/relaxation only; never medical treatment",
    "entertainment": "Exploratory interest; actual events unknown",
    "food": "Cultural exploration; no restaurant/menu claim",
    "romantic": "Pacing preference; no operator promise",
}
INTENT_LABELS = {
    "relaxation": "thư giãn",
    "nature": "thiên nhiên",
    "culture": "văn hóa",
    "discovery": "khám phá",
    "adventure": "hoạt động ngoài trời",
    "family": "gia đình",
    "wellness": "nghỉ dưỡng",
    "entertainment": "giải trí",
    "food": "ẩm thực",
    "romantic": "lãng mạn",
}


def artifact(name: str) -> tuple[dict[str, Any], str]:
    raw = (FOLDER / name).read_bytes()
    if len(raw) > 600_000:
        raise ValueError("compact_fixture_limit")
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def discovery(knowledge: Knowledge) -> dict[str, Any]:
    data, digest = artifact("discovery.json")
    entries = data["entries"]
    units = {p["code"] for p in data["provinces"]}
    review, _ = artifact("discovery-review.json")
    if len(units) != 34 or len({p["id"] for p in entries}) != len(entries):
        raise ValueError("discovery_identity_or_province")

    province_by_cluster = {"hanoi": "VN01", "dalat": "VN68", "danang-hoian": "VN48"}
    geonames_entries: list[dict[str, Any]] = []
    for entry in entries:
        if entry["id"].startswith("geonames:"):
            canonical = json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            if (
                hashlib.sha256(canonical.encode()).hexdigest()
                != review["entry_digests"].get(entry["id"])
                or entry["province_code"] not in units
                or entry["cluster"] != "discovery-only"
                or entry["planning_eligible"] is not False
                or entry["public_publication_eligible"] is not False
                or entry["snapshot"] != review["source_sha256"]
            ):
                raise ValueError("discovery_not_reviewed")
            geonames_entries.append(entry)
            continue

        if knowledge.catalog_profile != "academic_preview":
            # The committed pilot rows come from ODbL-1.0 sources; public profiles omit them.
            continue

        point = knowledge.places.get(entry["id"])
        if (
            point is None
            or point.latitude != entry["latitude"]
            or point.longitude != entry["longitude"]
            or entry["province_code"] not in units
            or entry["province_code"] != province_by_cluster[point.cluster]
            or entry["cluster"] != point.cluster
            or entry["name"] != point.name
            or entry["snapshot"] != knowledge.manifest_sha256
            or entry["public_publication_eligible"] is not False
        ):
            raise ValueError("discovery_not_grounded")

    if knowledge.catalog_profile == "verified_attractions":
        attractions = [
            {
                "entity_type": place.taxonomy,
                "type": place.taxonomy,
                "type_label_vi": place.category_label,
                "id": place.id,
                "name": place.name,
                "cluster": place.cluster,
                "province_code": province_by_cluster[place.cluster],
                "latitude": place.latitude,
                "longitude": place.longitude,
                "source_url": place.source_url,
                "snapshot": knowledge.manifest_sha256,
                "geometry_method": place.geometry_method,
                "licenses": list(place.licenses),
                "provider_lineage": [e.dataset for e in place.evidence],
                "quality": place.quality,
                "intent_tags": list(place.topics),
                "editorial_summary": place.summary,
                "uncertainty": (
                    "ADORA đã đối chiếu tên, vị trí và loại hình. "
                    "Giờ mở cửa và giá vé bạn nên xem lại trước khi đi."
                ),
                "planning_eligible": True,
                "independent_entity_verification": True,
                "internal_only": False,
                "public_publication_eligible": True,
            }
            for place in sorted(
                knowledge.places.values(),
                key=lambda p: (p.cluster, -editorial.SELECTION[p.id][2], p.id),
            )
        ]
        verified_entries = attractions + geonames_entries
        counts = Counter(entry["province_code"] for entry in verified_entries)
        verified_payload = {
            **data,
            "target": len(verified_entries),
            "verified_source_identity_entries": len(verified_entries),
            "entries": verified_entries,
            "provinces": [
                {
                    **province,
                    "entry_count": counts[province["code"]],
                    "shortfall": max(0, 5 - counts[province["code"]]),
                    "shortfall_reason": (
                        None
                        if counts[province["code"]] >= 5
                        else province.get("shortfall_reason")
                    ),
                }
                for province in data["provinces"]
            ],
            "catalog_profile": "verified_attractions",
        }
        return {
            **verified_payload,
            "sha256": canonical_sha256(verified_payload),
            "intents": INTENTS,
            "mode": "deterministic-preview",
        }

    if knowledge.catalog_profile == "public_unrestricted":
        public_cluster_entries: list[dict[str, Any]] = []
        for cluster_key in ("hanoi", "dalat", "danang-hoian"):
            cluster_pool = sorted(
                (
                    p
                    for p in knowledge.places.values()
                    if p.cluster == cluster_key and "ODbL-1.0" not in p.licenses
                ),
                key=lambda p: (0 if p.quality == "R2" else 1, p.name, p.id),
            )[:5]
            for p in cluster_pool:
                lineage = (
                    list(p.evidence[0].provider_fields)
                    if p.evidence and p.evidence[0].provider_fields
                    else ["Overture Maps (CDLA-Permissive-2.0)"]
                )
                public_cluster_entries.append(
                    {
                        "entity_type": p.taxonomy,
                        "type": p.taxonomy,
                        "id": p.id,
                        "name": p.name,
                        "cluster": p.cluster,
                        "province_code": province_by_cluster[p.cluster],
                        "latitude": p.latitude,
                        "longitude": p.longitude,
                        "source_url": p.source_url,
                        "snapshot": knowledge.manifest_sha256,
                        "geometry_method": p.geometry_method,
                        "licenses": list(p.licenses),
                        "provider_lineage": lineage,
                        "quality": p.quality,
                        "intent_tags": list(p.topics),
                        "uncertainty": (
                            "Nguồn: Overture Maps (CDLA-Permissive-2.0). "
                            "Giờ mở cửa và giá vé chưa được xác thực."
                        ),
                        "planning_eligible": False,
                        "independent_entity_verification": False,
                        "internal_only": True,
                        "public_publication_eligible": False,
                    }
                )
        public_entries = public_cluster_entries + geonames_entries
        updated_provinces: list[dict[str, Any]] = []
        for prov in data["provinces"]:
            cnt = sum(1 for e in public_entries if e["province_code"] == prov["code"])
            shortfall = max(0, 5 - cnt)
            reason = (
                "Dữ liệu theo giấy phép ODbL-1.0 đang chờ thẩm định nên chưa hiển thị; "
                f"hiện có {cnt} địa điểm tham chiếu từ Overture Maps."
                if shortfall > 0
                else prov.get("shortfall_reason")
            )
            updated_provinces.append(
                {**prov, "entry_count": cnt, "shortfall": shortfall, "shortfall_reason": reason}
            )
        public_payload = {
            **data,
            "target": len(public_entries),
            "verified_source_identity_entries": len(public_entries),
            "entries": public_entries,
            "provinces": updated_provinces,
            "catalog_profile": "public_unrestricted",
        }
        public_digest = hashlib.sha256(
            json.dumps(public_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return {
            **public_payload,
            "sha256": public_digest,
            "intents": INTENTS,
            "mode": "deterministic-preview",
        }

    if data["verified_source_identity_entries"] != len(entries) or any(
        p["entry_count"] != sum(e["province_code"] == p["code"] for e in entries)
        or p["shortfall"] != 5 - p["entry_count"]
        for p in data["provinces"]
    ):
        raise ValueError("discovery_coverage_accounting")
    return {**data, "sha256": digest, "intents": INTENTS, "mode": "deterministic-preview"}


def reference_request(body: SmartRequest, cluster: str) -> ReferenceRequest:
    interests: list[Interest] = []
    for intent in body.intents:
        topic: Interest = (
            "nature"
            if intent in {"nature", "relaxation", "wellness", "adventure"}
            else "culture"
            if intent in {"culture", "food"}
            else "discovery"
        )
        if topic not in interests:
            interests.append(topic)
    return ReferenceRequest(
        cluster=cast(Any, cluster),
        days=body.days,
        interests=interests,
        pace=body.pace,
        travelers=body.travelers,
    )


def transport_options(body: SmartRequest, hub: str, reverse: bool = False) -> list[TransportOption]:
    data, _ = artifact("transport.json")
    start, end = (hub, body.origin) if reverse else (body.origin, hub)
    trip_date = date.fromisoformat(body.start_date) + timedelta(
        days=body.days - 1 if reverse else 0
    )
    routes = [r for r in data["routes"] if r["origin"] == start and r["destination"] == end]
    if start == end:
        routes = [
            {
                "id": f"local-{start}",
                "origin": start,
                "destination": end,
                "mode": "local",
                "minutes": 0,
                "fare_vnd": 0,
                "carrier": "No intercity carrier",
                "departure_minute": 480,
                "door_buffer_minutes": 0,
            }
        ]
    options = []
    for route in routes:
        minute = 1080 if reverse else route["departure_minute"]
        departure = datetime.combine(trip_date, datetime.min.time(), ZONE) + timedelta(
            minutes=minute
        )
        arrival = departure + timedelta(minutes=route["minutes"])
        options.append(
            TransportOption(
                id=route["id"],
                mode=route["mode"],
                carrier=route["carrier"],
                origin_hub="ourairports:"
                + {"HAN": "VVNB", "SGN": "VVTS", "DAD": "VVDN", "DLI": "VVDL"}[start],
                destination_hub="ourairports:"
                + {"HAN": "VVNB", "SGN": "VVTS", "DAD": "VVDN", "DLI": "VVDL"}[end],
                departure=departure.isoformat(),
                arrival=arrival.isoformat(),
                estimated_minutes=route["minutes"],
                estimated_door_to_door_minutes=route["minutes"] + route["door_buffer_minutes"],
                illustrative_fare_vnd=route["fare_vnd"],
                version=data["version"],
                explanation=(
                    "Giờ và giá do ADORA mô phỏng; vị trí sân bay theo dữ liệu nguồn. "
                    "Chưa xác nhận chuyến hay ghế. DEMO — NOT VALID FOR TRAVEL."
                ),
            )
        )
    return sorted(
        options,
        key=lambda o: (
            (o.illustrative_fare_vnd if body.budget == "low" else o.estimated_door_to_door_minutes),
            o.id,
        ),
    )


def recommendations(
    body: SmartRequest, knowledge: Knowledge, *, weights: dict[str, int] | None = None
) -> dict[str, Any]:
    data = discovery(knowledge)
    ranked = []
    for entry in data["entries"]:
        matched = sorted(set(entry["intent_tags"]) & set(body.intents))
        hub = CLUSTER_HUB.get(entry["cluster"])
        options = transport_options(body, hub) if hub else []
        depth = sum(p.cluster == entry["cluster"] for p in knowledge.places.values())
        affinity = sum(weights.get(i, 0) * 0.4 for i in matched) if weights else len(matched) * 40
        score = affinity + min(depth, 30) + (20 if options else -100)
        score -= (
            15
            if body.days == 2 and options and options[0].estimated_door_to_door_minutes > 480
            else 0
        )
        if body.pace == "slow" and "relaxation" in entry["intent_tags"]:
            score += 5
        ranked.append(
            {
                "entry": entry,
                "score": score,
                "options": [option.model_dump(mode="json") for option in options],
                "reasons": [
                    "Khớp sở thích: "
                    + (", ".join(INTENT_LABELS[i] for i in matched) or "chỉ để khám phá"),
                    f"{depth} địa điểm tham chiếu trong khu vực"
                    if hub
                    else "Chỉ để khám phá; chưa có lịch trình hay tuyến đi",
                    "Có tuyến đi mô phỏng" if options else "Chưa có tuyến trực tiếp mô phỏng",
                    "Ngân sách chỉ so chi phí di chuyển minh họa; chi phí khác chưa xác định",
                    f"Nhóm {body.travelers} người: số xe tính theo nhóm; chưa xác minh sức chứa",
                ],
            }
        )
    return {
        "ranked": sorted(ranked, key=lambda row: (-row["score"], row["entry"]["id"])),
        "catalog": data,
    }


async def compose(
    body: SmartRequest,
    knowledge: Knowledge,
    proposal: ReferenceProposal | None = None,
    *,
    without_transport: bool = False,
) -> ReferenceResult:
    """Compose a reference journey.

    `without_transport` leaves the journey unconnected instead of taking the first modeled option.
    """
    data = discovery(knowledge)
    identity = hashlib.sha256(
        (
            data["sha256"]
            + artifact("transport.json")[1]
            + artifact("hubs.json")[1]
            + editorial.digest()
        ).encode()
    ).hexdigest()
    if body.configuration_sha256 is not None and body.configuration_sha256 != identity:
        raise ValueError("composition_configuration_changed")
    body = body.model_copy(update={"configuration_sha256": identity})
    selected = next((e for e in data["entries"] if e["id"] == body.destination_id), None)
    if selected is None:
        raise ValueError("unknown_destination_identity")
    if selected["cluster"] not in CLUSTER_HUB:
        raise ValueError("discovery_only_destination_no_planning_coverage")
    request = reference_request(body, selected["cluster"])
    area_label = editorial.AREAS[selected["cluster"]][1]
    area_reference = editorial.area_reference(selected["cluster"], knowledge)
    if area_reference is None:
        raise ValueError("editorial_area_reference_unavailable")
    # Never let excluded references or a user label become model instructions.
    if any(i not in knowledge.places for i in body.excluded_ids) or len(
        set(body.excluded_ids)
    ) != len(body.excluded_ids):
        raise ValueError("invalid_excluded_identity")
    # `replace` keeps the catalogue version, which the saved journey is checked against.
    filtered = replace(
        knowledge,
        places={i: p for i, p in knowledge.places.items() if i not in body.excluded_ids},
    )
    result = await plan(filtered, request, authored_proposal=proposal)
    options = transport_options(body, CLUSTER_HUB[selected["cluster"]])
    inbound = (
        next((o for o in options if o.id == body.transport_id), None)
        if body.transport_id
        else options[0]
        if options and not without_transport
        else None
    )
    if body.transport_id and inbound is None:
        raise ValueError("unmodeled_transport_choice")
    outbound_options = transport_options(body, CLUSTER_HUB[selected["cluster"]], reverse=True)
    outbound = next((o for o in outbound_options if inbound and o.mode == inbound.mode), None)
    warnings = [
        "Provisional time fit, not operational feasibility: opening hours, "
        "access, traffic, accommodation and seat availability remain unknown.",
        "All travel durations/fares are authored assumptions; geodesic grouping "
        "is not a road route or driving time.",
        "Internal reference research only; no R3 promotion, live AI or public "
        "publication clearance.",
        "Flight/coach cards are DEMO — NOT VALID FOR TRAVEL.",
    ]
    if inbound is None or outbound is None:
        warnings.append(
            "Traveler declined every modeled connection; none was selected on their behalf."
            if without_transport and options
            else "No modeled direct round-trip connection; "
            "no flight or connecting service was invented."
        )
    schedules = []
    legs = []
    per_vehicle = 120000 if body.mobility == "car" else 180000
    vehicles = math.ceil(body.travelers / (4 if body.mobility == "car" else 8))
    previous_area = None
    for day in result.days:
        low, high = body.day_start_minute, body.day_end_minute
        if day.day == 1 and inbound:
            arrived = datetime.fromisoformat(inbound.arrival)
            delta = (arrived.date() - date.fromisoformat(body.start_date)).days
            low = max(low, delta * 1440 + arrived.hour * 60 + arrived.minute + 135)
        if day.day == body.days and outbound:
            high = min(high, 16 * 60)  # Authored 2h departure/airport allowance.
        if previous_area and day.area != previous_area:
            low += 90
            legs.append(
                LocalLeg(
                    day=day.day,
                    kind="inter-area transfer",
                    from_reference=previous_area,
                    to_reference=day.area,
                    estimated_minutes=90,
                    illustrative_cost_vnd=per_vehicle * 2 * vehicles,
                )
            )
        cursor = low
        slots = []
        retained: list[ReferenceVisit] = []
        for visit in day.visits:
            travel = 35
            rest = 60 if not retained else 0
            cursor += travel + rest
            if cursor + visit.estimated_visit_minutes > high or not inbound or not outbound:
                break
            slots.append(
                TimedStop(reference_id=visit.place.id, start_minute=cursor, end_minute=cursor + 60)
            )
            legs.append(
                LocalLeg(
                    day=day.day,
                    kind="accommodation-area to activity"
                    if not retained
                    else "between activity references",
                    from_reference=area_reference.id if not retained else retained[-1].place.id,
                    to_reference=visit.place.id,
                    estimated_minutes=travel,
                    illustrative_cost_vnd=per_vehicle * vehicles,
                )
            )
            retained.append(visit)
            cursor += 60
        day.visits = retained
        schedules.append(
            ScheduleDay(
                day=day.day,
                date=(
                    date.fromisoformat(body.start_date) + timedelta(days=day.day - 1)
                ).isoformat(),
                area=day.area,
                free_from_minute=low,
                free_until_minute=high,
                rest_minutes=60,
                visits=slots,
            )
        )
        previous_area = day.area
    if inbound:
        legs.append(
            LocalLeg(
                day=1,
                kind="arrival transfer",
                from_reference=inbound.destination_hub,
                to_reference=area_reference.id,
                estimated_minutes=75,
                illustrative_cost_vnd=per_vehicle * 2 * vehicles,
            )
        )
    if outbound:
        legs.append(
            LocalLeg(
                day=body.days,
                kind="departure transfer",
                from_reference=area_reference.id,
                to_reference=outbound.origin_hub,
                estimated_minutes=75,
                illustrative_cost_vnd=per_vehicle * 2 * vehicles,
            )
        )
    count = sum(len(d.visits) for d in result.days)
    expected = body.days * {"slow": 2, "balanced": 3, "active": 4}[body.pace]
    status: Literal["complete", "partial", "unsupported"] = (
        "unsupported"
        if not inbound or not outbound or body.day_end_minute <= body.day_start_minute
        else "complete"
        if count == expected
        else "partial"
    )
    if outbound and datetime.fromisoformat(outbound.arrival).date() > (
        date.fromisoformat(body.start_date) + timedelta(days=body.days - 1)
    ):
        status = "partial"
        warnings.append(
            "Return arrives after the requested last day. Extra travel time/night is "
            "not hidden inside the requested stay; select a faster option or extend dates."
        )
    if status != "complete":
        warnings.append(
            "Requested activity capacity/time constraints not met. Empty time is "
            "retained, not filled with invented places."
        )
    result.status = status
    validate_proposal(
        ReferenceProposal(
            stops=[
                ReferenceStop(reference_id=v.place.id, day=d.day)
                for d in result.days
                for v in d.visits
            ]
        ),
        candidates(filtered, request),
        request,
    )
    _, transport_hash = artifact("transport.json")
    result.composition = Composition(
        hubs=[
            HubReference.model_validate(h)
            for h in artifact("hubs.json")[0]["hubs"]
            if any(h["id"] in {o.origin_hub, o.destination_hub} for o in options)
        ],
        request=body,
        discovery_version=data["version"],
        discovery_sha256=data["sha256"],
        transport_version="demo05-transport-v1",
        transport_sha256=transport_hash,
        status=status,
        inbound=inbound,
        outbound=outbound,
        options=options,
        days=schedules,
        local_legs=legs,
        accommodation=AccommodationArea(
            label=area_label + " — gợi ý địa lý biên tập, cần tự xác nhận mức phù hợp; "
            "không phải khách sạn hay nguồn phòng",
            anchor_source_id=area_reference.id,
            latitude=area_reference.latitude,
            longitude=area_reference.longitude,
        ),
        estimated_transport_subtotal_vnd=sum(x.illustrative_cost_vnd for x in legs)
        + sum(x.illustrative_fare_vnd * body.travelers for x in [inbound, outbound] if x),
        warnings=warnings,
    )
    result.warnings = warnings + result.warnings
    return result


router = APIRouter(prefix="/smart-travel", tags=["smart-travel"])
Known = Annotated[Knowledge, Depends(get_knowledge)]


@router.get("/discovery")
def catalog(knowledge: Known) -> dict[str, Any]:
    return discovery(knowledge)


@router.post("/recommend")
def recommend(body: SmartRequest, knowledge: Known) -> dict[str, Any]:
    return recommendations(body, knowledge)


@router.post("/compose", response_model=ReferenceResult)
async def composition(body: SmartRequest, knowledge: Known) -> ReferenceResult:
    try:
        from app.modules.demo_planning.journeys import receipt

        result = await compose(body, knowledge)
        result.generation_receipt = receipt(result)
        return result
    except ValueError:
        raise HTTPException(422, "Unsupported reference composition") from None


from app.modules.demo_planning.intent_schemas import IntentRecommendation  # noqa: E402


@router.post("/intent-recommend")
async def intent_recommend(body: IntentRecommendation, knowledge: Known) -> dict[str, Any]:
    from app.core.config import get_settings
    from app.modules.demo_planning.intent import recommend

    return await recommend(body, knowledge, get_settings())
