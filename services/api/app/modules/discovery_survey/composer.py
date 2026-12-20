"""Activity listing, duration conflict checks, and confirmed Journey Composer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal, cast, get_args
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.runtime_catalog import load_published_runtime_overlay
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
from app.modules.demo_planning import scheduling
from app.modules.demo_planning.itinerary import (
    ItineraryConflict,
    StopPlan,
    build_result,
    choose_connection,
    cost_summary,
    modeled_options,
    plan_stops,
    return_connection,
    transport_gap_note,
)
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.regions import REGIONS
from app.modules.demo_planning.scheduling import HALF_DAY_MINUTES as HALF_DAY_TIME_BUDGET_MINUTES
from app.modules.demo_planning.scheduling import visit_minutes as _visit_minutes
from app.modules.demo_planning.schemas import ReferencePlace, ReferenceResult
from app.modules.demo_planning.smart_schemas import (
    AccommodationArea,
    Intent,
    SmartRequest,
    TransportOption,
)
from app.modules.discovery_survey.matching import CLUSTER_TO_DEST_ID, budget_tier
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
        slots = min(3, scheduling.stops_per_day(pace))
        return 1, slots, slots, HALF_DAY_TIME_BUDGET_MINUTES
    if profile.duration_kind == "one_day" and override_days is None:
        per_day = scheduling.stops_per_day(pace)
        return 1, per_day, per_day, ONE_DAY_TIME_BUDGET_MINUTES

    days = max(1, min(7, override_days if override_days is not None else profile.days))
    per_day = scheduling.stops_per_day(pace)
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
                "Điểm đến này mới có trong danh mục khám phá, chưa đủ hoạt động "
                "để xếp lịch trình chi tiết.",
                "ADORA không tự thêm hoạt động hay điểm tham quan chưa được kiểm tra.",
            ],
        )

    meta = PILOT_CLUSTER_METADATA[cluster]
    _days, _per_day, max_slots, avail_mins = _capacity_for_profile(profile)
    max_days = REGIONS[cluster].max_days

    photos = (await load_published_runtime_overlay(session)).media_by_activity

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
        ed_note = refined[1] if refined else p.summary
        photo = next(iter(photos.get(p.id, [])), None)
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
                media_url=photo["thumbnail_url"] if photo else None,
                media_alt=photo["alt_text"] if photo else None,
                media_credit=photo["attribution_text"] if photo else None,
                media_source_url=photo["source_url"] if photo else None,
                media_license_url=photo["license_url"] if photo else None,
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
            *(
                [
                    f"Khu vực này hiện có đủ địa điểm đã kiểm tra cho tối đa {max_days} ngày; "
                    "những ngày còn lại sẽ để trống."
                ]
                if _days > max_days
                else []
            ),
            "Thời lượng tham quan là ước tính lập kế hoạch, không phải lịch mở cửa thực tế.",
            "Giá vé vào cửa và tình trạng hoạt động tại từng điểm chưa được xác thực.",
        ],
    )


@dataclass
class _TripSetup:
    """Everything the shared scheduler needs, resolved once from the survey profile."""

    request: SmartRequest
    days: int
    half_day: bool
    options: list[TransportOption]
    inbound: TransportOption | None
    outbound: TransportOption | None
    max_per_day: int | None


def _allowed_intents(normalized_intents: list[str]) -> list[Intent]:
    allowed = set(get_args(Intent))
    kept = [cast(Intent, i) for i in dict.fromkeys(normalized_intents) if i in allowed]
    return kept[:5] or ["discovery"]


def _trip_setup(
    cluster: str,
    places: list[ReferencePlace],
    profile: TravelProfile,
    *,
    normalized_intents: list[str],
    preferred_transport_mode: Literal["flight", "coach", "local"] | None,
    mobility: Literal["car", "minibus"] | None,
    override_days: int | None,
    override_pace: Literal["slow", "balanced", "active"] | None,
) -> _TripSetup:
    days, _per_day, _slots, _minutes = _capacity_for_profile(
        profile, override_days=override_days, override_pace=override_pace
    )
    tier = budget_tier(profile)
    request = SmartRequest(
        destination_id=places[0].id,
        origin=profile.departure_origin,
        start_date=profile.start_date
        or (datetime.now(VN_ZONE).date() + timedelta(days=14)).isoformat(),
        days=max(2, days),  # SmartRequest starts at 2 days; `days` stays the real trip length
        intents=_allowed_intents(normalized_intents),
        budget=tier or "balanced",
        pace=override_pace or profile.pace,
        travelers=profile.travelers,
        mobility=mobility or ("car" if profile.travelers <= 4 else "minibus"),
        day_start_minute=scheduling.DEFAULT_DAY_START_MINUTE,
        day_end_minute=scheduling.DEFAULT_DAY_END_MINUTE,
    )
    options = modeled_options(request, cluster, trip_days=days)
    inbound = choose_connection(
        options,
        preferred_mode=preferred_transport_mode,
        avoid_flight=profile.avoid_flight and preferred_transport_mode != "flight",
        budget=tier,
    )
    return _TripSetup(
        request=request,
        days=days,
        half_day=profile.duration_kind == "half_day" and override_days is None,
        options=options,
        inbound=inbound,
        outbound=return_connection(
            inbound,
            modeled_options(request, cluster, trip_days=days, reverse=True),
            start_date=request.start_date,
            trip_days=days,
        ),
        max_per_day=3 if profile.mobility_preferences != "standard" else None,
    )


def _fit(
    knowledge: Knowledge, cluster: str, places: list[ReferencePlace], setup: _TripSetup
) -> StopPlan:
    return plan_stops(
        knowledge,
        cluster=cluster,
        places=places,
        request=setup.request,
        days=setup.days,
        inbound=setup.inbound,
        outbound=setup.outbound,
        half_day=setup.half_day,
        max_per_day=setup.max_per_day,
    )


def validate_confirmed_selection(
    knowledge: Knowledge,
    *,
    destination_id: str | None,
    selected_activity_ids: list[str],
    profile: TravelProfile,
    override_days: int | None = None,
    override_pace: Literal["slow", "balanced", "active"] | None = None,
    preferred_transport_mode: Literal["flight", "coach", "local"] | None = None,
) -> tuple[str, list[ReferencePlace], CompositionConflictReport]:
    """Check the chosen stops against the same schedule the composer will build.

    Never drops a chosen activity: a conflict explains itself and offers the smallest changes
    that really fit.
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
                "Điểm đến này mới ở phạm vi khám phá và chưa đủ dữ liệu hoạt động để ghép lịch "
                "trình chi tiết. Vui lòng chọn một khu vực ADORA đã hỗ trợ lịch trình."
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
                detail=f"Mã hoạt động không tồn tại trong dữ liệu: {aid}",
            )
        if place.cluster != cluster:
            raise HTTPException(
                status_code=422,
                detail=f"Hoạt động {place.name} không thuộc điểm đến đã chọn ({cluster}).",
            )
        deduped_ids.append(aid)
        places.append(place)

    _days, _per_day, max_slots, _available = _capacity_for_profile(
        profile, override_days=override_days, override_pace=override_pace
    )
    setup = _trip_setup(
        cluster,
        places,
        profile,
        normalized_intents=[],
        preferred_transport_mode=preferred_transport_mode,
        mobility=None,
        override_days=override_days,
        override_pace=override_pace,
    )
    try:
        plan = _fit(knowledge, cluster, places, setup)
    except ItineraryConflict as conflict:
        report = conflict.report
        return (
            cluster,
            places,
            CompositionConflictReport(
                has_conflict=True,
                conflict_codes=report.codes,
                message_vi=report.message_vi,
                selected_count=len(places),
                max_slots_for_profile=max_slots,
                estimated_total_minutes=report.needed_minutes,
                available_minutes=report.available_minutes,
                overflow_activity_ids=report.overflow_ids,
                alternatives=report.alternatives,
            ),
        )
    return (
        cluster,
        places,
        CompositionConflictReport(
            has_conflict=False,
            selected_count=len(places),
            max_slots_for_profile=max_slots,
            estimated_total_minutes=sum(
                day.stops[-1].end_minute - window.low
                for day, window in zip(plan.timed, plan.windows, strict=True)
                if day.stops
            ),
            available_minutes=sum(window.open_minutes for window in plan.windows),
        ),
    )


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
    setup = _trip_setup(
        cluster,
        confirmed_places,
        profile,
        normalized_intents=normalized_intents,
        preferred_transport_mode=preferred_transport_mode,
        mobility=mobility,
        override_days=override_days,
        override_pace=override_pace,
    )
    plan = _fit(knowledge, cluster, confirmed_places, setup)
    request = setup.request
    inbound = plan.inbound
    in_opts = setup.options
    effective_days = plan.days
    is_half_day = plan.half_day
    effective_duration_kind: Literal["half_day", "one_day", "multi_day"] = (
        "half_day" if is_half_day else ("one_day" if effective_days == 1 else "multi_day")
    )
    area_anchor = plan.stops[0]
    accom = AccommodationArea(
        label=(
            f"{core_editorial.AREAS[cluster][1]} — gợi ý khu vực địa lý biên tập, chưa xác thực "
            "khách sạn hay tình trạng phòng thực tế"
        ),
        anchor_source_id=area_anchor.id,
        latitude=area_anchor.latitude,
        longitude=area_anchor.longitude,
    )
    gap_note = (
        transport_gap_note(
            request.origin,
            cluster,
            in_opts,
            preferred_mode=preferred_transport_mode,
            avoid_flight=profile.avoid_flight,
        )
        if inbound is None
        else None
    )
    ref_result = build_result(
        knowledge,
        cluster=cluster,
        plan=plan,
        request=request,
        options=in_opts,
        accommodation=accom,
        warnings=[
            *([gap_note] if gap_note else []),
            "Lịch trình được tạo sau khi bạn xác nhận điểm đến và danh sách hoạt động "
            "từ cơ sở dữ liệu ADORA.",
            "Chi phí vận chuyển và di chuyển nội vùng là ước tính mô phỏng; giá "
            "phòng, vé vào cửa và ăn uống chưa xác thực.",
        ],
    )
    comp = ref_result.composition
    assert comp is not None
    costs = cost_summary(comp, half_day=is_half_day)
    est_subtotal = costs.total_vnd
    local_mobility_mode = request.mobility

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
        transport_summary=inbound.carrier if inbound else "Chưa có tuyến phù hợp",
        min_fare_vnd=inbound.illustrative_fare_vnd if inbound else None,
        min_minutes=inbound.estimated_door_to_door_minutes if inbound else None,
        story=meta["story"],
    )

    prefs = TravelPreferences(
        origin=request.origin,
        destination_cluster=cluster,
        destination_name=meta["name"],
        days=effective_days,
        duration_kind=effective_duration_kind,
        half_day_time_budget_minutes=HALF_DAY_TIME_BUDGET_MINUTES if is_half_day else None,
        start_date=request.start_date,
        interests=list(request.intents),
        budget=budget_tier(profile),
        pace=request.pace,
        travelers=profile.travelers,
        avoid_flight=profile.avoid_flight,
        preferred_transport_mode=inbound.mode if inbound else preferred_transport_mode,
        transport_id=inbound.id if inbound else None,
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
                amount_vnd=costs.intercity_vnd if inbound else None,
                basis="Mô phỏng tuyến vận chuyển ADORA" if inbound else "Chưa có tuyến phù hợp",
                status="simulated" if inbound else "unknown",
            ),
            BudgetEstimateItem(
                label=(
                    "Di chuyển nội vùng nửa ngày "
                    f"({'xe 4 chỗ' if local_mobility_mode == 'car' else 'xe nhóm'})"
                    if is_half_day
                    else "Di chuyển nội vùng "
                    f"({'xe 4 chỗ' if local_mobility_mode == 'car' else 'xe nhóm'})"
                ),
                amount_vnd=costs.local_vnd,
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
                basis="Chưa có giá xác minh",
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
            + (f" {gap_note}" if gap_note else "")
        ),
        can_save_journey=True,
        save_preview=SaveJourneyPreview(
            suggested_title=f"Hành trình {meta['name']} {duration_title_suffix}",
            cluster=cluster,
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
