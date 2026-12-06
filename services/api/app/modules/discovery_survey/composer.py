"""Activity listing, duration conflict checks, and confirmed Journey Composer."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Any, Literal, cast
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import CmsMediaAsset
from app.modules.concierge.editorial_catalog import (
    EDITORIAL_LABEL_REFINEMENTS,
    PILOT_CLUSTER_METADATA,
)
from app.modules.concierge.schemas import (
    BudgetEstimate,
    BudgetEstimateItem,
    DestinationCard,
    JourneyCanvasState,
    SaveJourneyPreview,
    TravelPreferences,
)
from app.modules.concierge.trip_semantics import compute_trip_span_semantics
from app.modules.demo_planning import editorial as core_editorial
from app.modules.demo_planning.journeys import receipt as sign_generation_receipt
from app.modules.demo_planning.knowledge import Knowledge, distance
from app.modules.demo_planning.schemas import (
    ReferenceDay,
    ReferencePlace,
    ReferenceRequest,
    ReferenceResult,
    ReferenceVisit,
)
from app.modules.demo_planning.smart import CLUSTER_HUB, artifact, discovery, transport_options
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
from app.modules.discovery_survey.matching import CLUSTER_TO_DEST_ID
from app.modules.discovery_survey.schemas import (
    ActivityListResponse,
    CompositionConflictReport,
    EligibleActivity,
    TravelProfile,
)
from app.modules.discovery_survey.taxonomy import (
    area_label_vi,
    classify_place_categories,
    taxonomy_label_vi,
)
from app.modules.service_commerce.selection_contract import (
    CommercialSelectionContract,
    build_commercial_selection,
)

VN_ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DEST_ID_TO_CLUSTER = {v: k for k, v in CLUSTER_TO_DEST_ID.items()}

ESTIMATED_VISIT_MINUTES_BY_TAXONOMY: dict[str, int] = {
    "museum": 75,
    "history_museum": 75,
    "historic_site": 60,
    "theme_park": 150,
    "amusement_park": 120,
    "zoo": 120,
    "park": 60,
    "viewpoint": 45,
    "beach": 90,
    "monument": 45,
    "attraction": 60,
    "osm_explicit_tag_policy_v1": 60,
}


def _visit_minutes(place: ReferencePlace) -> int:
    return ESTIMATED_VISIT_MINUTES_BY_TAXONOMY.get(place.taxonomy, 60)


HALF_DAY_TIME_BUDGET_MINUTES = 240  # Explicit 4-hour half-day budget (visit + travel + buffers)
HALF_DAY_BUFFER_PER_STOP_MINUTES = 15
ONE_DAY_TIME_BUDGET_MINUTES = 480


def _capacity_for_profile(
    profile: TravelProfile,
    *,
    override_days: int | None = None,
    override_pace: Literal["slow", "balanced", "active"] | None = None,
) -> tuple[int, int, int, int]:
    """Return (days, per_day_slots, max_total_slots, available_total_minutes)."""
    pace = override_pace or profile.pace
    if profile.mobility_preferences != "standard" and pace == "active":
        pace = "balanced"

    if profile.duration_kind == "half_day" and override_days is None:
        return 1, 3, 3, HALF_DAY_TIME_BUDGET_MINUTES
    if profile.duration_kind == "one_day" and override_days is None:
        per_day = {"slow": 2, "balanced": 3, "active": 4}[pace]
        return 1, per_day, per_day, ONE_DAY_TIME_BUDGET_MINUTES

    days = max(1, min(7, override_days if override_days is not None else profile.days))
    per_day = {"slow": 2, "balanced": 3, "active": 4}[pace]
    return days, per_day, days * per_day, days * ONE_DAY_TIME_BUDGET_MINUTES


async def list_eligible_activities_for_destination(
    session: AsyncSession,
    knowledge: Knowledge,
    *,
    survey_id: Any,
    destination_id: str,
    profile: TravelProfile,
    preferred_categories: list[str],
    selected_activity_ids: list[str],
) -> ActivityListResponse:
    """Return real verified database activity references for a selected destination."""
    cluster = DEST_ID_TO_CLUSTER.get(destination_id)
    if cluster is None:
        return ActivityListResponse(
            survey_id=survey_id,
            destination_id=destination_id,
            destination_name=destination_id,
            cluster="discovery-only",
            itinerary_ready=False,
            max_recommended_activities=0,
            available_visit_minutes=0,
            activities=[],
            selected_activity_ids=[],
            data_limitations=[
                "Điểm đến này thuộc phạm vi khám phá địa lý toàn quốc và chưa đủ chiều "
                "sâu hoạt động để ghép lịch trình chi tiết.",
                "ADORA không tự tạo hoạt động hay điểm tham quan không có nguồn.",
            ],
        )

    meta = PILOT_CLUSTER_METADATA[cluster]
    _days, _per_day, max_slots, avail_mins = _capacity_for_profile(profile)

    media_rows = (
        await session.scalars(
            select(CmsMediaAsset).where(
                CmsMediaAsset.status == "published",
                CmsMediaAsset.allowed_scope == "customer_presentation",
                CmsMediaAsset.processing_status == "ready",
                CmsMediaAsset.entity_type == "poi",
            )
        )
    ).all()
    poi_media: dict[str, str] = {}
    for row in media_rows:
        if row.entity_id and row.entity_id not in poi_media:
            poi_media[row.entity_id] = (
                f"/api/customer/concierge?action=media&id={row.id}&variant=card&v={row.version_no}"
            )

    pool = [p for p in knowledge.places.values() if p.cluster == cluster]
    pref_cat_set = set(preferred_categories)

    def _sort_key(p: ReferencePlace) -> tuple[int, int, int, str]:
        cats = classify_place_categories(p)
        cat_hits = len(set(cats) & pref_cat_set)
        has_editorial = 1 if p.id in core_editorial.SELECTION else 0
        is_r2 = 1 if p.quality == "R2" else 0
        return (-cat_hits, -has_editorial, -is_r2, p.name)

    pool.sort(key=_sort_key)

    items: list[EligibleActivity] = []
    for p in pool:
        refined = EDITORIAL_LABEL_REFINEMENTS.get(p.id)
        display_name = refined[0] if refined else p.name
        ed_note = refined[1] if refined else None
        items.append(
            EligibleActivity(
                entity_id=p.id,
                display_name=display_name,
                source_name=p.name,
                cluster=p.cluster,
                area=p.area,
                area_label_vi=area_label_vi(p.area, p.cluster),
                taxonomy=p.taxonomy,
                taxonomy_label_vi=taxonomy_label_vi(p),
                category_codes=classify_place_categories(p),
                topics=list(p.topics),
                quality=p.quality,
                estimated_visit_minutes=_visit_minutes(p),
                latitude=p.latitude,
                longitude=p.longitude,
                editorial_note=ed_note,
                source_url=p.source_url,
                licenses=list(p.licenses),
                media_url=poi_media.get(p.id),
            )
        )

    return ActivityListResponse(
        survey_id=survey_id,
        destination_id=destination_id,
        destination_name=meta["name"],
        cluster=cluster,
        itinerary_ready=True,
        max_recommended_activities=max_slots,
        available_visit_minutes=avail_mins,
        activities=items,
        selected_activity_ids=[aid for aid in selected_activity_ids if aid in knowledge.places],
        data_limitations=[
            "Thời lượng tham quan là ước tính lập kế hoạch, không phải lịch mở cửa thực tế.",
            "Giá vé vào cửa và tình trạng hoạt động tại từng điểm chưa được xác thực.",
        ],
    )


def validate_confirmed_selection(
    knowledge: Knowledge,
    *,
    destination_id: str | None,
    selected_activity_ids: list[str],
    profile: TravelProfile,
    override_days: int | None = None,
    override_pace: Literal["slow", "balanced", "active"] | None = None,
) -> tuple[str, list[ReferencePlace], CompositionConflictReport]:
    """Validate destination eligibility, entity IDs, duration capacity, and area feasibility.

    NEVER silently drops a customer-selected activity; reports conflicts and concrete alternatives.
    """
    if not destination_id:
        raise HTTPException(
            status_code=422, detail="Vui lòng chọn điểm đến trước khi ghép lịch trình."
        )
    cluster = DEST_ID_TO_CLUSTER.get(destination_id)
    if cluster is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "Điểm đến này chỉ thuộc phạm vi khám phá địa lý toàn quốc và chưa đủ dữ "
                "liệu hoạt động"
                "để ghép lịch trình chi tiết. Vui lòng chọn một trong 3 cụm hỗ trợ (Hà "
                "Nội, Đà Lạt, Đà Nẵng – Hội An)."
            ),
        )
    if not selected_activity_ids:
        raise HTTPException(
            status_code=422,
            detail="Vui lòng chọn ít nhất 1 hoạt động từ cơ sở dữ liệu trước khi xác nhận.",
        )

    deduped_ids: list[str] = []
    places: list[ReferencePlace] = []
    for aid in selected_activity_ids:
        if aid in deduped_ids:
            continue
        place = knowledge.places.get(aid)
        if place is None:
            raise HTTPException(
                status_code=422,
                detail=f"Mã hoạt động không tồn tại trong cơ sở dữ liệu tham chiếu: {aid}",
            )
        if place.cluster != cluster:
            raise HTTPException(
                status_code=422,
                detail=f"Hoạt động {place.name} không thuộc điểm đến đã chọn ({cluster}).",
            )
        deduped_ids.append(aid)
        places.append(place)

    days, per_day, max_slots, available_minutes = _capacity_for_profile(
        profile, override_days=override_days, override_pace=override_pace
    )

    visit_minutes = sum(_visit_minutes(p) for p in places)
    # Geospatial inter-stop travel minutes + entry/rest buffers (J-02 time-budget invariant)
    transfer_minutes = 0
    for idx in range(1, len(places)):
        km = distance(places[idx - 1], places[idx])
        transfer_minutes += max(12, min(45, math.ceil((km / 25.0) * 60 + 8)))
    buffer_minutes = len(places) * HALF_DAY_BUFFER_PER_STOP_MINUTES
    estimated_total = visit_minutes + transfer_minutes + buffer_minutes

    conflict_codes: list[str] = []
    alternatives: list[dict[str, Any]] = []
    overflow_ids: list[str] = []
    is_half_day = profile.duration_kind == "half_day" and override_days is None

    if len(places) > max_slots or estimated_total > available_minutes:
        conflict_codes.append(
            "half_day_time_budget_exceeded" if is_half_day else "duration_capacity_exceeded"
        )
        overflow_ids = (
            [p.id for p in places[max_slots:]] if len(places) > max_slots else [places[-1].id]
        )
        if is_half_day:
            alternatives.append(
                {
                    "action": "extend_days",
                    "suggested_days": 2,
                    "label_vi": f"Mở rộng lên 2 ngày để giữ trọn {len(places)} điểm đã chọn",
                }
            )
            keep_fit = max(1, len(places) - 1)
            alternatives.append(
                {
                    "action": "trim_selection",
                    "keep_count": keep_fit,
                    "label_vi": (
                        f"Giữ {keep_fit} điểm để vừa khung nửa ngày "
                        f"({HALF_DAY_TIME_BUDGET_MINUTES} phút / 4 giờ)"
                    ),
                }
            )
        else:
            needed_days = min(7, max(days + 1, (len(places) + per_day - 1) // per_day))
            if needed_days > days:
                alternatives.append(
                    {
                        "action": "extend_days",
                        "suggested_days": needed_days,
                        "label_vi": (
                            f"Tăng thời lượng lên {needed_days} ngày để giữ trọn "
                            f"{len(places)} điểm đã chọn"
                        ),
                    }
                )
            if (override_pace or profile.pace) != "active":
                alternatives.append(
                    {
                        "action": "switch_pace_active",
                        "suggested_pace": "active",
                        "label_vi": "Chuyển sang nhịp năng động (tối đa 4 điểm/ngày)",
                    }
                )
            keep_n = min(max_slots, max(1, len(places) - 1))
            drop_n = max(1, len(places) - keep_n)
            alternatives.append(
                {
                    "action": "trim_selection",
                    "keep_count": keep_n,
                    "label_vi": f"Bỏ bớt {drop_n} hoạt động để vừa lịch trình hiện tại",
                }
            )

    areas = {p.area for p in places}
    if cluster == "danang-hoian" and days < 2 and len(areas) > 1:
        conflict_codes.append("combined_area_requires_two_days")
        alternatives.append(
            {
                "action": "extend_days",
                "suggested_days": 2,
                "label_vi": "Tăng lên ít nhất 2 ngày để tách riêng ngày Đà Nẵng và ngày Hội An",
            }
        )

    if conflict_codes:
        if is_half_day:
            msg = (
                f"Bạn đã chọn {len(places)} hoạt động (ước tính ~{estimated_total} phút gồm "
                f"{visit_minutes} phút tham quan, {transfer_minutes} phút di chuyển và "
                f"{buffer_minutes} phút đệm), vượt khung nửa ngày ({available_minutes} phút / "
                "4 giờ). ADORA giữ nguyên lựa chọn của bạn — hãy bỏ bớt hoạt động hoặc mở rộng "
                "thời lượng."
            )
        else:
            msg = (
                f"Bạn đã chọn {len(places)} hoạt động (~{estimated_total} phút gồm tham quan, "
                f"di chuyển và đệm nghỉ), vượt sức chứa hợp lý của lịch trình hiện tại "
                f"({max_slots} điểm / ~{available_minutes} phút). "
                "ADORA không tự ý xóa điểm bạn đã chọn — vui lòng chọn phương án điều chỉnh."
            )
        return (
            cluster,
            places,
            CompositionConflictReport(
                has_conflict=True,
                conflict_codes=conflict_codes,
                message_vi=msg,
                selected_count=len(places),
                max_slots_for_profile=max_slots,
                estimated_total_minutes=estimated_total,
                available_minutes=available_minutes,
                overflow_activity_ids=overflow_ids,
                alternatives=alternatives,
            ),
        )

    return (
        cluster,
        places,
        CompositionConflictReport(
            has_conflict=False,
            selected_count=len(places),
            max_slots_for_profile=max_slots,
            estimated_total_minutes=estimated_total,
            available_minutes=available_minutes,
        ),
    )


def _order_geographically(places: list[ReferencePlace]) -> list[ReferencePlace]:
    if len(places) <= 2:
        return list(places)
    remaining = list(places)
    ordered = [remaining.pop(0)]
    while remaining:
        last = ordered[-1]
        nearest_idx = min(range(len(remaining)), key=lambda i: distance(last, remaining[i]))
        ordered.append(remaining.pop(nearest_idx))
    return ordered


def compose_confirmed_itinerary(
    knowledge: Knowledge,
    *,
    cluster: str,
    confirmed_places: list[ReferencePlace],
    profile: TravelProfile,
    normalized_intents: list[str],
    preferred_transport_mode: Literal["flight", "coach", "local"] | None = None,
    mobility: Literal["car", "minibus"] | None = None,
    override_days: int | None = None,
    override_pace: Literal["slow", "balanced", "active"] | None = None,
) -> tuple[ReferenceResult, JourneyCanvasState, CommercialSelectionContract]:
    """Build canonical ReferenceResult, JourneyCanvasState, and CommercialSelectionContract."""
    days_count, per_day, _max_slots, _avail_mins = _capacity_for_profile(
        profile, override_days=override_days, override_pace=override_pace
    )
    pace: Literal["slow", "balanced", "active"] = override_pace or profile.pace
    trip_start = (
        profile.start_date or (datetime.now(VN_ZONE).date() + timedelta(days=14)).isoformat()
    )
    start_dt = date.fromisoformat(trip_start)

    by_area: dict[str, list[ReferencePlace]] = {}
    for p in confirmed_places:
        by_area.setdefault(p.area, []).append(p)
    area_queues = {area: _order_geographically(pts) for area, pts in sorted(by_area.items())}

    day_buckets: list[tuple[str, list[ReferencePlace]]] = []
    for area, pts in area_queues.items():
        for idx in range(0, len(pts), per_day):
            day_buckets.append((area, pts[idx : idx + per_day]))

    default_area = next(iter(area_queues.keys()))
    while len(day_buckets) < days_count:
        day_buckets.append((default_area, []))
    effective_days = len(day_buckets)

    # Canonical ReferenceDay / ReferenceResult
    ref_days: list[ReferenceDay] = []
    for d_idx, (area, pts) in enumerate(day_buckets, start=1):
        visits = [
            ReferenceVisit(
                place=p,
                estimated_visit_minutes=_visit_minutes(p),
                geodesic_from_previous_km=round(distance(pts[i - 1], p), 3) if i else None,
            )
            for i, p in enumerate(pts)
        ]
        ref_days.append(ReferenceDay(day=d_idx, area=area, visits=visits))

    ref_req = ReferenceRequest(
        cluster=cluster,  # type: ignore[arg-type]
        days=effective_days,
        interests=["discovery"],
        pace=pace,
        travelers=profile.travelers,
        max_daily_geodesic_km=30,
    )

    # Canonical transport options & SmartRequest
    disc = discovery(knowledge)
    hub_code = CLUSTER_HUB[cluster]
    origin_for_smart: Literal["SGN", "HAN", "DAD"] = (
        "HAN"
        if profile.departure_origin == "HAN"
        else "DAD"
        if profile.departure_origin == "DAD"
        else "SGN"
    )
    budget_tier: Literal["low", "balanced", "comfortable"] = (
        "low"
        if (profile.total_budget_vnd and profile.total_budget_vnd < 6_000_000)
        else "comfortable"
        if (profile.total_budget_vnd and profile.total_budget_vnd >= 15_000_000)
        else "balanced"
    )
    local_mobility_mode: Literal["car", "minibus"] = mobility or (
        "car" if profile.travelers <= 4 else "minibus"
    )
    allowed_smart_intents = [
        i
        for i in normalized_intents
        if i
        in {
            "relaxation",
            "nature",
            "culture",
            "discovery",
            "adventure",
            "family",
            "wellness",
            "entertainment",
            "food",
            "romantic",
        }
    ][:5] or ["discovery"]

    # SmartRequest enforces days >= 2 for its schema; keep effective_days for ScheduleDays!
    smart_req = SmartRequest(
        destination_id=confirmed_places[0].id,
        origin=origin_for_smart,
        start_date=trip_start,
        days=max(2, effective_days),
        intents=allowed_smart_intents,  # type: ignore[arg-type]
        budget=budget_tier,
        pace=pace,
        travelers=profile.travelers,
        mobility=local_mobility_mode,
    )

    if profile.departure_origin == hub_code:
        icao = {"HAN": "VVNB", "SGN": "VVTS", "DAD": "VVDN", "DLI": "VVDL"}[hub_code]
        local_opt = TransportOption(
            id=f"local-{hub_code}",
            mode="local",
            carrier="Di chuyển nội vùng (cùng thành phố xuất phát)",
            origin_hub=f"ourairports:{icao}",
            destination_hub=f"ourairports:{icao}",
            departure=(
                datetime.combine(start_dt, datetime.min.time(), VN_ZONE) + timedelta(hours=8)
            ).isoformat(),
            arrival=(
                datetime.combine(start_dt, datetime.min.time(), VN_ZONE) + timedelta(hours=8)
            ).isoformat(),
            estimated_minutes=0,
            estimated_door_to_door_minutes=20,
            illustrative_fare_vnd=0,
            version="demo05-transport-v1",
            explanation="Xuất phát cùng địa phương; không phát sinh vé vận chuyển liên tỉnh.",
        )
        in_opts = [local_opt]
        out_opts = [local_opt]
    else:
        in_opts = transport_options(smart_req, hub_code, reverse=False)
        out_opts = transport_options(smart_req, hub_code, reverse=True)

    def _pick_transport(opts: list[TransportOption]) -> TransportOption | None:
        if not opts:
            return None
        if preferred_transport_mode:
            for o in opts:
                if o.mode == preferred_transport_mode:
                    return o
        if profile.avoid_flight:
            non_flight = [o for o in opts if o.mode != "flight"]
            if non_flight:
                return non_flight[0]
        return opts[0]

    inbound = _pick_transport(in_opts)
    outbound = next(
        (o for o in out_opts if inbound and o.mode == inbound.mode), None
    ) or _pick_transport(out_opts)

    # Build ScheduleDay + LocalLeg exactly matching smart_schemas.py
    is_half_day = profile.duration_kind == "half_day" and override_days is None
    effective_duration_kind: Literal["half_day", "one_day", "multi_day"] = (
        "half_day" if is_half_day else ("one_day" if effective_days == 1 else "multi_day")
    )
    area_anchor = confirmed_places[0]
    area_label = core_editorial.AREAS[cluster][0]
    per_vehicle = (
        85_000
        if is_half_day and local_mobility_mode == "car"
        else (130_000 if is_half_day else (120_000 if local_mobility_mode == "car" else 180_000))
    )
    vehicles = math.ceil(profile.travelers / (4 if local_mobility_mode == "car" else 8))

    schedules: list[ScheduleDay] = []
    legs: list[LocalLeg] = []
    for d_idx, (area, pts) in enumerate(day_buckets, start=1):
        day_date = start_dt + timedelta(days=d_idx - 1)
        start_min = 510  # 08:30
        end_min = 750 if (profile.duration_kind == "half_day" and override_days is None) else 1080
        cursor = start_min
        timed_visits: list[TimedStop] = []
        prev: ReferencePlace | None = None
        for p in pts:
            travel = 25 if prev is None else max(15, int(round(distance(prev, p) * 4.5)) + 10)
            legs.append(
                LocalLeg(
                    day=d_idx,
                    kind="accommodation-area to activity"
                    if prev is None
                    else "between activity references",
                    from_reference=area_anchor.id if prev is None else prev.id,
                    to_reference=p.id,
                    estimated_minutes=travel,
                    illustrative_cost_vnd=per_vehicle * vehicles,
                )
            )
            cursor += travel
            dur = _visit_minutes(p)
            timed_visits.append(
                TimedStop(
                    reference_id=p.id,
                    start_minute=cursor,
                    end_minute=cursor + dur,
                )
            )
            cursor += dur + 15
            prev = p

        schedules.append(
            ScheduleDay(
                day=d_idx,
                date=day_date.isoformat(),
                area=area,
                free_from_minute=start_min,
                free_until_minute=end_min,
                rest_minutes=0 if profile.duration_kind == "half_day" else 60,
                visits=timed_visits,
            )
        )

    hubs_raw, _ = artifact("hubs.json")
    _, transport_hash = artifact("transport.json")
    hub_refs = [
        HubReference.model_validate(h)
        for h in hubs_raw["hubs"]
        if any(h["id"] in {o.origin_hub, o.destination_hub} for o in in_opts)
    ]

    intercity_vnd = (
        (inbound.illustrative_fare_vnd if inbound else 0)
        + (outbound.illustrative_fare_vnd if outbound else 0)
    ) * profile.travelers
    local_vnd = sum(leg.illustrative_cost_vnd for leg in legs)
    if is_half_day:
        half_day_local_cap = (350_000 if local_mobility_mode == "car" else 550_000) * vehicles
        local_vnd = min(local_vnd, half_day_local_cap)
    est_subtotal = intercity_vnd + local_vnd

    accom = AccommodationArea(
        label=(
            f"{area_label} — gợi ý khu vực địa lý biên tập, chưa xác thực khách sạn "
            "hay tình trạng phòng thực tế"
        ),
        anchor_source_id=area_anchor.id,
        latitude=area_anchor.latitude,
        longitude=area_anchor.longitude,
    )

    comp = Composition(
        hubs=hub_refs,
        request=smart_req,
        discovery_version=disc["version"],
        discovery_sha256=disc["sha256"],
        transport_version="demo05-transport-v1",
        transport_sha256=transport_hash,
        status="complete",
        inbound=inbound,
        outbound=outbound,
        options=in_opts,
        days=schedules,
        local_legs=legs,
        accommodation=accom,
        estimated_transport_subtotal_vnd=est_subtotal,
        warnings=[
            "Lịch trình được tạo sau khi bạn xác nhận điểm đến và danh sách hoạt động "
            "từ cơ sở dữ liệu ADORA.",
            "Chi phí vận chuyển và di chuyển nội vùng là ước tính mô phỏng; giá "
            "phòng, vé vào cửa và ăn uống chưa xác thực.",
        ],
    )

    ref_result = ReferenceResult(
        status="complete",
        request=ref_req,
        manifest_sha256=knowledge.manifest_sha256,
        considered=len(confirmed_places),
        eligible=len(confirmed_places),
        rejection_counts={},
        days=ref_days,
        warnings=list(comp.warnings),
        composition=comp,
    )
    ref_result.generation_receipt = sign_generation_receipt(ref_result)

    meta = PILOT_CLUSTER_METADATA[cluster]
    selected_card = DestinationCard(
        id=CLUSTER_TO_DEST_ID[cluster],
        name=meta["name"],
        province_code=meta["province_code"],
        province_name=meta["province_name"],
        cluster=cluster,
        planning_eligible=True,
        intent_tags=list(meta.get("intents") or ["discovery"]),
        score=95.0,
        reasons=["Điểm đến và danh sách hoạt động đã được khách hàng xác nhận từ khảo sát ADORA."],
        transport_summary=inbound.carrier if inbound else "Nội vùng",
        min_fare_vnd=inbound.illustrative_fare_vnd if inbound else 0,
        min_minutes=inbound.estimated_door_to_door_minutes if inbound else 20,
        story=meta["story"],
    )

    prefs = TravelPreferences(
        origin=origin_for_smart,
        destination_cluster=cast(Literal["hanoi", "dalat", "danang-hoian"], cluster),
        destination_name=meta["name"],
        days=effective_days,
        duration_kind=effective_duration_kind,
        half_day_time_budget_minutes=HALF_DAY_TIME_BUDGET_MINUTES if is_half_day else None,
        start_date=trip_start,
        interests=cast(Any, allowed_smart_intents),
        budget=budget_tier,
        pace=pace,
        travelers=profile.travelers,
        avoid_flight=profile.avoid_flight,
        preferred_transport_mode=inbound.mode if inbound else None,
        mobility=local_mobility_mode,
    )

    budget_est = BudgetEstimate(
        estimated_transport_subtotal_vnd=est_subtotal,
        disclaimer=(
            "Chỉ gồm ước tính mô phỏng vận chuyển liên tỉnh và di chuyển nội vùng. "
            "Lưu trú, vé tham quan và ăn uống chưa có báo giá xác thực."
        ),
        items=[
            BudgetEstimateItem(
                label=f"Vận chuyển liên tỉnh khứ hồi ({profile.travelers} khách)",
                amount_vnd=intercity_vnd,
                basis="Mô phỏng tuyến vận chuyển ADORA",
                status="simulated",
            ),
            BudgetEstimateItem(
                label=(
                    "Di chuyển nội vùng nửa ngày "
                    f"({'xe 4 chỗ' if local_mobility_mode == 'car' else 'xe nhóm'})"
                    if is_half_day
                    else "Di chuyển nội vùng "
                    f"({'xe 4 chỗ' if local_mobility_mode == 'car' else 'xe nhóm'})"
                ),
                amount_vnd=local_vnd,
                basis=(
                    "Ước tính nội vùng theo khung nửa ngày (tối đa 4 giờ)"
                    if is_half_day
                    else "Ước tính nội vùng theo số chặng"
                ),
                status="estimated",
            ),
            BudgetEstimateItem(
                label="Lưu trú, vé vào cửa & ăn uống",
                amount_vnd=None,
                basis="Chưa có nguồn giá xác thực",
                status="unknown",
            ),
        ],
    )

    trip_span = compute_trip_span_semantics(
        comp,
        duration_kind=effective_duration_kind,
        time_budget_minutes=(
            HALF_DAY_TIME_BUDGET_MINUTES
            if is_half_day
            else (ONE_DAY_TIME_BUDGET_MINUTES if effective_duration_kind == "one_day" else None)
        ),
    )
    duration_title_suffix = (
        "nửa ngày"
        if is_half_day
        else ("1 ngày" if effective_duration_kind == "one_day" else f"{effective_days} ngày")
    )
    canvas = JourneyCanvasState(
        selected_destination=selected_card,
        recommendations=[selected_card],
        preferences=prefs,
        transport_options=in_opts,
        selected_transport=inbound,
        accommodation_area=accom,
        composition=ref_result,
        trip_span=trip_span,
        budget_estimate=budget_est,
        unresolved_decisions=(
            ["Kiểm tra giờ mở cửa và giá vé thực tế của từng điểm trước khi khởi hành."]
            if is_half_day
            else [
                "Kiểm tra giờ mở cửa và giá vé thực tế của từng điểm trước khi khởi hành.",
                "Tự chọn cơ sở lưu trú phù hợp tại khu vực gợi ý.",
            ]
        ),
        planning_coverage_note=(
            f"Đã giữ nguyên {len(confirmed_places)} hoạt động bạn xác nhận tại {meta['name']} "
            f"({duration_title_suffix}). Mọi đề xuất thay đổi từ trợ lý đều cần bạn duyệt trước."
        ),
        can_save_journey=True,
        save_preview=SaveJourneyPreview(
            suggested_title=f"Hành trình {meta['name']} {duration_title_suffix}",
            cluster=cast(Literal["hanoi", "dalat", "danang-hoian"], cluster),
            days=effective_days,
            stop_count=len(confirmed_places),
            has_valid_receipt=True,
            mode="deterministic-preview",
            manifest_sha256=knowledge.manifest_sha256,
        ),
        updated_sections=["destination", "itinerary", "transport", "accommodation", "budget"],
    )

    commercial_sel = build_commercial_selection(
        destination_id=CLUSTER_TO_DEST_ID[cluster],
        destination_name=meta["name"],
        duration_kind=effective_duration_kind,
        days=effective_days,
        travelers=profile.travelers,
        companions=profile.companions,
        composition_dict=ref_result.model_dump(mode="json"),
    )
    return ref_result, canvas, commercial_sel
