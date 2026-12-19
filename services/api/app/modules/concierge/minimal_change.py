"""J-01 Minimal-Change Concierge Modification & Structured Before/After Diff Engine.

Enforces ADORA V2.1-04 customer-control guarantees on confirmed journeys:
- Changing duration (e.g., 3 -> 4 days) preserves the customer's selected activities verbatim
  instead of regenerating a 12-stop itinerary.
- Reordering preserves exact activity identities.
- Replacing one activity changes only the intended entity_id.
- Adding or removing activities explicitly discloses every addition/removal.
- Transport changes compute real travel-time and simulated-cost deltas without fabricating
  unknown accommodation, meal, or ticket costs.
- Full itinerary regeneration happens ONLY when explicitly requested (`full_regeneration=True`).
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Literal, cast
from zoneinfo import ZoneInfo

from app.modules.admin.runtime_catalog import PublishedRuntimeOverlay
from app.modules.concierge.editorial_catalog import (
    EDITORIAL_LABEL_REFINEMENTS,
    PILOT_CLUSTER_METADATA,
)
from app.modules.concierge.schemas import (
    BudgetEstimate,
    BudgetEstimateItem,
    JourneyCanvasState,
    ModifyItineraryInput,
    ProposalActivityRef,
    ProposalBeforeAfterDiff,
    SaveJourneyPreview,
    ToolExecutionOutput,
)
from app.modules.concierge.trip_semantics import compute_trip_span_semantics
from app.modules.demo_planning.journeys import receipt as sign_generation_receipt
from app.modules.demo_planning.knowledge import Knowledge, distance
from app.modules.demo_planning.schemas import (
    ReferenceDay,
    ReferencePlace,
    ReferenceResult,
    ReferenceVisit,
)
from app.modules.demo_planning.smart import (
    CLUSTER_HUB,
    artifact,
    discovery,
    reference_request,
    transport_options,
)
from app.modules.demo_planning.smart_schemas import (
    Composition,
    HubReference,
    LocalLeg,
    ScheduleDay,
    SmartRequest,
    TimedStop,
    TransportOption,
)
from app.modules.service_commerce.selection_contract import build_commercial_selection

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

HALF_DAY_TIME_BUDGET_MINUTES = 240
ONE_DAY_TIME_BUDGET_MINUTES = 480


def _display_name(place: ReferencePlace) -> str:
    refined = EDITORIAL_LABEL_REFINEMENTS.get(place.id)
    return refined[0] if refined else place.name


def _visit_minutes(place: ReferencePlace) -> int:
    return ESTIMATED_VISIT_MINUTES_BY_TAXONOMY.get(place.taxonomy, 60)


def _format_vnd(amount: int) -> str:
    return f"{amount:,}\u00a0₫".replace(",", ".")


def _duration_label(
    days: int | None,
    duration_kind: Literal["half_day", "one_day", "multi_day"] | None,
) -> str:
    if duration_kind == "half_day":
        return "Nửa ngày"
    if duration_kind == "one_day" or days == 1:
        return "1 ngày"
    return f"{days or 2} ngày"


def _infer_duration_kind(
    canvas: JourneyCanvasState,
) -> Literal["half_day", "one_day", "multi_day"]:
    if canvas.preferences.duration_kind is not None:
        return canvas.preferences.duration_kind
    if canvas.trip_span and canvas.trip_span.duration_kind is not None:
        return canvas.trip_span.duration_kind
    if canvas.commercial_selection and canvas.commercial_selection.get("duration_kind") in {
        "half_day",
        "one_day",
        "multi_day",
    }:
        return cast(
            Literal["half_day", "one_day", "multi_day"],
            canvas.commercial_selection["duration_kind"],
        )
    days = canvas.preferences.days or (canvas.composition.request.days if canvas.composition else 2)
    return "one_day" if days == 1 else "multi_day"


def _extract_stops(canvas: JourneyCanvasState) -> list[tuple[int, str, str]]:
    """Return ordered list of (day_number, entity_id, display_name)."""
    if canvas.composition is None:
        return []
    out: list[tuple[int, str, str]] = []
    for day_obj in canvas.composition.days:
        for visit in day_obj.visits:
            refined = EDITORIAL_LABEL_REFINEMENTS.get(visit.place.id)
            name = refined[0] if refined else visit.place.name
            out.append((day_obj.day, visit.place.id, name))
    return out


def build_proposal_before_after_diff(
    prior_canvas: JourneyCanvasState,
    proposed_canvas: JourneyCanvasState,
    *,
    full_regeneration_requested: bool = False,
) -> ProposalBeforeAfterDiff:
    """Compute an exact, source-grounded before/after diff for a PendingItineraryProposal."""
    prior_days = prior_canvas.preferences.days or (
        prior_canvas.composition.request.days if prior_canvas.composition else None
    )
    new_days = proposed_canvas.preferences.days or (
        proposed_canvas.composition.request.days if proposed_canvas.composition else None
    )
    prior_kind = _infer_duration_kind(prior_canvas)
    new_kind = _infer_duration_kind(proposed_canvas)

    prior_stops = _extract_stops(prior_canvas)
    new_stops = _extract_stops(proposed_canvas)

    prior_map: dict[str, tuple[int, str, int]] = {
        pid: (day, name, idx) for idx, (day, pid, name) in enumerate(prior_stops)
    }
    new_map: dict[str, tuple[int, str, int]] = {
        pid: (day, name, idx) for idx, (day, pid, name) in enumerate(new_stops)
    }

    added: list[ProposalActivityRef] = []
    removed: list[ProposalActivityRef] = []
    retained: list[ProposalActivityRef] = []
    reordered: list[ProposalActivityRef] = []

    for day, pid, name in new_stops:
        if pid not in prior_map:
            added.append(
                ProposalActivityRef(
                    entity_id=pid, display_name=name, day_before=None, day_after=day
                )
            )
        else:
            old_day, _, old_idx = prior_map[pid]
            new_idx = new_map[pid][2]
            ref = ProposalActivityRef(
                entity_id=pid, display_name=name, day_before=old_day, day_after=day
            )
            retained.append(ref)
            if old_day != day or old_idx != new_idx:
                reordered.append(ref)

    for day, pid, name in prior_stops:
        if pid not in new_map:
            removed.append(
                ProposalActivityRef(
                    entity_id=pid, display_name=name, day_before=day, day_after=None
                )
            )

    prior_tr = prior_canvas.selected_transport
    new_tr = proposed_canvas.selected_transport
    transport_change_vi: str | None = None
    transport_time_delta: int | None = None
    if (prior_tr.id if prior_tr else None) != (new_tr.id if new_tr else None):
        old_lbl = f"{prior_tr.carrier} ({prior_tr.mode})" if prior_tr else "Chưa chọn"
        new_lbl = f"{new_tr.carrier} ({new_tr.mode})" if new_tr else "Chưa chọn"
        transport_change_vi = f"{old_lbl} → {new_lbl}"
        if prior_tr and new_tr:
            transport_time_delta = int(new_tr.estimated_door_to_door_minutes) - int(
                prior_tr.estimated_door_to_door_minutes
            )

    cost_before = (
        prior_canvas.budget_estimate.estimated_transport_subtotal_vnd
        if prior_canvas.budget_estimate
        else None
    )
    cost_after = (
        proposed_canvas.budget_estimate.estimated_transport_subtotal_vnd
        if proposed_canvas.budget_estimate
        else None
    )
    cost_delta = (
        cost_after - cost_before if cost_before is not None and cost_after is not None else None
    )

    budget_implications: list[str] = []
    if cost_delta is not None and cost_delta != 0:
        sign = "+" if cost_delta > 0 else "-"
        budget_implications.append(
            f"Ước tính di chuyển mô phỏng thay đổi {sign}{_format_vnd(abs(cost_delta))} "
            f"(từ {_format_vnd(cost_before or 0)} sang {_format_vnd(cost_after or 0)})."
        )
    elif cost_before is not None and cost_after is not None:
        budget_implications.append(
            f"Ước tính di chuyển mô phỏng giữ nguyên ở mức {_format_vnd(cost_after)}."
        )
    else:
        budget_implications.append(
            "Chưa đủ dữ liệu báo giá để tính chênh lệch số học; "
            "không ước đoán chi phí chưa xác minh."
        )

    if prior_days != new_days and new_days is not None and prior_days is not None:
        if new_days > prior_days:
            budget_implications.append(
                f"Tăng từ {prior_days} lên {new_days} ngày sẽ phát sinh thêm đêm lưu trú "
                "và chi phí ăn uống thực tế (chưa có giá xác minh)."
            )
        elif new_days < prior_days:
            budget_implications.append(
                f"Rút ngắn xuống {_duration_label(new_days, new_kind)} "
                "giúp giảm số đêm lưu trú thực tế."
            )

    unresolved: list[str] = []
    if proposed_canvas.composition:
        empty_days = [d.day for d in proposed_canvas.composition.days if not d.visits]
        if empty_days:
            day_str = ", ".join(f"Ngày {d}" for d in empty_days)
            unresolved.append(
                f"{day_str} hiện để mở để giữ nguyên đúng các điểm bạn đã chọn; "
                "bạn có thể bổ sung hoạt động bất kỳ lúc nào."
            )
    if proposed_canvas.trip_span and proposed_canvas.trip_span.strict_duration_conflict:
        unresolved.append(
            "Phương tiện về qua đêm có thể vượt số ngày lịch; "
            "cân nhắc chuyển sang máy bay mô phỏng."
        )

    return ProposalBeforeAfterDiff(
        duration_before_days=prior_days,
        duration_after_days=new_days,
        duration_kind_before=prior_kind,
        duration_kind_after=new_kind,
        duration_label_before_vi=_duration_label(prior_days, prior_kind),
        duration_label_after_vi=_duration_label(new_days, new_kind),
        pace_before=prior_canvas.preferences.pace,
        pace_after=proposed_canvas.preferences.pace,
        added_activities=added,
        removed_activities=removed,
        retained_activities=retained,
        reordered_activities=reordered,
        transport_change_vi=transport_change_vi,
        transport_time_delta_minutes=transport_time_delta,
        estimated_cost_before_vnd=cost_before,
        estimated_cost_after_vnd=cost_after,
        estimated_cost_delta_vnd=cost_delta,
        budget_implications_vi=budget_implications,
        unresolved_constraints_vi=unresolved,
        full_regeneration_requested=full_regeneration_requested,
    )


def summarize_diff_vi(diff: ProposalBeforeAfterDiff) -> list[str]:
    """Turn a structured ProposalBeforeAfterDiff into crisp Vietnamese bullet points."""
    bullets: list[str] = []
    if diff.duration_label_before_vi != diff.duration_label_after_vi:
        bullets.append(
            f"Thời lượng: {diff.duration_label_before_vi} → {diff.duration_label_after_vi}"
        )
    if diff.pace_before != diff.pace_after and diff.pace_after:
        pace_vi = {"slow": "Chậm rãi", "balanced": "Cân bằng", "active": "Năng động"}
        bullets.append(
            f"Nhịp độ: {pace_vi.get(diff.pace_before or '', diff.pace_before or 'Mặc định')} "
            f"→ {pace_vi.get(diff.pace_after, diff.pace_after)}"
        )
    if diff.transport_change_vi:
        delta_note = ""
        if diff.transport_time_delta_minutes:
            sign = "+" if diff.transport_time_delta_minutes > 0 else ""
            minutes = f"{sign}{diff.transport_time_delta_minutes}"
            delta_note = f" ({minutes} phút tổng thời gian di chuyển)"
        bullets.append(f"Di chuyển mô phỏng: {diff.transport_change_vi}{delta_note}")
    if diff.added_activities:
        names = ", ".join(a.display_name for a in diff.added_activities)
        bullets.append(f"Thêm {len(diff.added_activities)} điểm: {names}")
    if diff.removed_activities:
        names = ", ".join(a.display_name for a in diff.removed_activities)
        bullets.append(f"Bỏ {len(diff.removed_activities)} điểm: {names}")
    if not diff.added_activities and not diff.removed_activities:
        if diff.reordered_activities:
            bullets.append(
                f"Giữ nguyên {len(diff.retained_activities)} điểm đã chọn "
                "và sắp xếp lại lịch theo ngày"
            )
        elif diff.retained_activities:
            bullets.append(f"Giữ nguyên toàn bộ {len(diff.retained_activities)} điểm bạn đã chọn")
    if diff.estimated_cost_delta_vnd is not None and diff.estimated_cost_delta_vnd != 0:
        sign = "+" if diff.estimated_cost_delta_vnd > 0 else "-"
        bullets.append(
            f"Ước tính di chuyển: {sign}{_format_vnd(abs(diff.estimated_cost_delta_vnd))}"
        )
    return bullets or ["Điều chỉnh cấu trúc hành trình theo yêu cầu"]


def _select_transport(
    options: list[TransportOption],
    *,
    preferred_mode: str | None,
    transport_id: str | None,
    avoid_flight: bool,
    budget: str | None,
) -> TransportOption | None:
    if avoid_flight and preferred_mode == "local":  # planes and coaches both refused
        options = [o for o in options if o.mode == "local"]
    if not options:
        return None
    if transport_id:
        for opt in options:
            if opt.id == transport_id:
                return opt
    pool = [o for o in options if not (avoid_flight and o.mode == "flight")] or options
    if preferred_mode:
        by_mode = [o for o in pool if o.mode == preferred_mode]
        if by_mode:
            return by_mode[0]
    if budget == "low":
        return min(pool, key=lambda o: o.illustrative_fare_vnd)
    return pool[0]


def apply_minimal_change_modification(
    args: ModifyItineraryInput,
    canvas: JourneyCanvasState,
    knowledge: Knowledge,
    updated: set[str],
    *,
    overlay: PublishedRuntimeOverlay | None = None,
) -> ToolExecutionOutput:
    """Apply a minimal-change modification to a locked/confirmed itinerary.

    Preserves the customer's exact selected activity list unless the customer explicitly requests
    additions, removals, replacements, or full regeneration.
    """
    prefs = canvas.preferences
    comp_result = canvas.composition
    if comp_result is None or comp_result.composition is None or not prefs.destination_cluster:
        return ToolExecutionOutput(
            ok=False,
            tool_name="modify_itinerary",
            summary="Chưa có lịch trình đã xác nhận để điều chỉnh.",
            error_code="no_active_itinerary",
            model_signal={"ok": False, "error": "no_active_itinerary"},
        )

    cluster = prefs.destination_cluster
    meta = PILOT_CLUSTER_METADATA[cluster]
    old_comp = comp_result.composition

    # 1. Start from exact confirmed day buckets
    day_buckets: list[list[ReferencePlace]] = [
        [v.place for v in d.visits] for d in comp_result.days
    ]

    # 2. Apply explicit activity replacement (changes ONLY the intended stop)
    if args.replace_activity_old_id and args.replace_activity_new_id:
        new_place = knowledge.places.get(args.replace_activity_new_id)
        if new_place is None or new_place.cluster != cluster:
            return ToolExecutionOutput(
                ok=False,
                tool_name="modify_itinerary",
                summary=(
                    "Điểm thay thế không thuộc điểm đến hiện tại "
                    "hoặc không tồn tại trong dữ liệu."
                ),
                error_code="invalid_replacement_activity",
                model_signal={"ok": False, "error": "invalid_replacement_activity"},
            )
        replaced = False
        for bucket in day_buckets:
            for idx, place in enumerate(bucket):
                if place.id == args.replace_activity_old_id:
                    bucket[idx] = new_place
                    replaced = True
                    break
            if replaced:
                break
        if not replaced:
            return ToolExecutionOutput(
                ok=False,
                tool_name="modify_itinerary",
                summary="Không tìm thấy điểm cần thay thế trong lịch trình hiện tại.",
                error_code="replacement_target_not_found",
                model_signal={"ok": False, "error": "replacement_target_not_found"},
            )

    # 3. Apply explicit reordering within a single day (preserves exact identities)
    if args.reorder_day is not None and args.reorder_place_ids:
        d_idx = args.reorder_day - 1
        if 0 <= d_idx < len(day_buckets):
            existing = {p.id: p for p in day_buckets[d_idx]}
            if set(args.reorder_place_ids) == set(existing.keys()) and len(
                args.reorder_place_ids
            ) == len(existing):
                day_buckets[d_idx] = [existing[pid] for pid in args.reorder_place_ids]

    # 4. Apply explicit activity removal
    removed_ids: list[str] = []
    if args.remove_activity_id:
        for bucket in day_buckets:
            before_len = len(bucket)
            bucket[:] = [p for p in bucket if p.id != args.remove_activity_id]
            if len(bucket) < before_len:
                removed_ids.append(args.remove_activity_id)
                if args.remove_activity_id not in prefs.excluded_ids:
                    prefs.excluded_ids.append(args.remove_activity_id)
    elif args.remove_activity_on_day is not None or args.remove_activity_count > 0:
        count_to_remove = max(1, args.remove_activity_count)
        indices = (
            [args.remove_activity_on_day - 1]
            if args.remove_activity_on_day is not None
            and 0 < args.remove_activity_on_day <= len(day_buckets)
            else list(reversed(range(len(day_buckets))))
        )
        for idx in indices:
            while day_buckets[idx] and len(removed_ids) < count_to_remove:
                popped = day_buckets[idx].pop()
                removed_ids.append(popped.id)
                if popped.id not in prefs.excluded_ids:
                    prefs.excluded_ids.append(popped.id)

    # 5. Apply explicit activity additions (grounded entity_ids only)
    added_ids: list[str] = []
    existing_ids = {p.id for b in day_buckets for p in b}
    for aid in args.add_activity_ids:
        if aid in existing_ids:
            continue
        added_place = knowledge.places.get(aid)
        if added_place is not None and added_place.cluster == cluster:
            # Place on the least-loaded day bucket
            target_idx = min(range(len(day_buckets)), key=lambda i: len(day_buckets[i]))
            day_buckets[target_idx].append(added_place)
            existing_ids.add(aid)
            added_ids.append(aid)

    # 6. Apply preference/duration/transport updates cleanly
    old_days = len(day_buckets)
    new_days = args.days if args.days is not None else (prefs.days or old_days)
    if args.duration_kind == "half_day":
        new_days = 1
        prefs.duration_kind = "half_day"
        prefs.half_day_time_budget_minutes = HALF_DAY_TIME_BUDGET_MINUTES
    elif args.duration_kind == "one_day":
        new_days = 1
        prefs.duration_kind = "one_day"
        prefs.half_day_time_budget_minutes = None
    elif args.duration_kind == "multi_day" or new_days >= 2:
        prefs.duration_kind = "multi_day"
        prefs.half_day_time_budget_minutes = None
    elif prefs.duration_kind is None:
        prefs.duration_kind = _infer_duration_kind(canvas)

    prefs.days = new_days
    if args.budget is not None:
        prefs.budget = args.budget
    if args.pace is not None:
        prefs.pace = args.pace
    if args.travelers is not None:
        prefs.travelers = args.travelers
    if args.origin is not None:
        prefs.origin = args.origin
        prefs.transport_id = None
    if args.start_date is not None:
        prefs.start_date = args.start_date
    if args.avoid_flight is not None:
        prefs.avoid_flight = args.avoid_flight
        prefs.transport_id = None
    if args.preferred_transport_mode is not None:
        prefs.preferred_transport_mode = args.preferred_transport_mode
        prefs.transport_id = None
    if args.transport_id is not None:
        prefs.transport_id = args.transport_id
    if args.mobility is not None:
        prefs.mobility = args.mobility

    # 7. Adjust day buckets WITHOUT inventing any new stops!
    if new_days > len(day_buckets):
        # Preserve all existing days & activities verbatim; append open day slots
        while len(day_buckets) < new_days:
            day_buckets.append([])
    elif new_days < len(day_buckets):
        # Consolidate all retained stops into the remaining days (never silently dropping!)
        retained_all = [p for b in day_buckets for p in b]
        day_buckets = [[] for _ in range(new_days)]
        for idx, p in enumerate(retained_all):
            day_buckets[idx % new_days].append(p)

    # 8. Rebuild grounded ReferenceDays, ScheduleDays, LocalLegs, Transport & Commercial Contract
    origin_code = prefs.origin or old_comp.request.origin
    start_iso = prefs.start_date or old_comp.request.start_date
    start_dt = date.fromisoformat(start_iso)
    pace = prefs.pace or old_comp.request.pace
    travelers = prefs.travelers or old_comp.request.travelers
    mobility = prefs.mobility
    is_half_day = prefs.duration_kind == "half_day"

    smart_req = SmartRequest(
        origin=origin_code,
        destination_id=old_comp.request.destination_id,
        start_date=start_iso,
        days=new_days,
        intents=list(old_comp.request.intents),
        budget=prefs.budget or old_comp.request.budget,
        pace=pace,
        travelers=travelers,
        transport_id=prefs.transport_id,
        mobility=mobility,
        excluded_ids=list(prefs.excluded_ids[:28]),
    )
    hub_code = CLUSTER_HUB[cluster]
    if origin_code == hub_code:
        local_opt = TransportOption(
            id=f"local-{origin_code.lower()}-{cluster}",
            mode="local",
            carrier="Di chuyển nội vùng (tại chỗ)",
            origin_hub=f"hub:{origin_code.lower()}",
            destination_hub=f"hub:{hub_code.lower()}",
            departure=(
                datetime.combine(start_dt, datetime.min.time(), ZoneInfo("Asia/Ho_Chi_Minh"))
                + timedelta(hours=8)
            ).isoformat(),
            arrival=(
                datetime.combine(start_dt, datetime.min.time(), ZoneInfo("Asia/Ho_Chi_Minh"))
                + timedelta(hours=8)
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
        if overlay is not None:
            from app.modules.concierge.tools import _transport_options_with_overlay

            in_opts = _transport_options_with_overlay(smart_req, cluster, overlay)

    inbound = _select_transport(
        in_opts,
        preferred_mode=prefs.preferred_transport_mode,
        transport_id=prefs.transport_id,
        avoid_flight=prefs.avoid_flight,
        budget=prefs.budget,
    )
    outbound: TransportOption | None = None
    if inbound is not None:
        prefs.transport_id = inbound.id
        outbound = next((o for o in out_opts if o.mode == inbound.mode), None) or _select_transport(
            out_opts,
            preferred_mode=inbound.mode,
            transport_id=None,
            avoid_flight=prefs.avoid_flight,
            budget=prefs.budget,
        )

    vehicles = max(1, math.ceil(travelers / (4 if mobility == "car" else 8)))
    per_vehicle_leg = 90_000 if is_half_day else (140_000 if mobility == "car" else 220_000)

    all_retained = [p for b in day_buckets for p in b]
    area_anchor = (
        all_retained[0]
        if all_retained
        else next(p for p in knowledge.places.values() if p.cluster == cluster)
    )
    ref_days: list[ReferenceDay] = []
    schedules: list[ScheduleDay] = []
    legs: list[LocalLeg] = []

    for d_idx, bucket in enumerate(day_buckets, start=1):
        day_date = start_dt + timedelta(days=d_idx - 1)
        area = bucket[0].area if bucket else cluster
        ref_visits = [
            ReferenceVisit(
                place=p,
                estimated_visit_minutes=_visit_minutes(p),
                geodesic_from_previous_km=(
                    round(distance(bucket[v_idx - 1], p), 3) if v_idx > 0 else None
                ),
            )
            for v_idx, p in enumerate(bucket)
        ]
        ref_days.append(ReferenceDay(day=d_idx, area=area, visits=ref_visits))

        start_min = 8 * 60 + 30
        end_min = 12 * 60 + 30 if is_half_day else 17 * 60 + 30
        cursor = start_min
        timed_visits: list[TimedStop] = []
        prev_p: ReferencePlace | None = None
        for p in bucket:
            km = 2.0 if prev_p is None else distance(prev_p, p)
            travel = max(12, min(40, math.ceil((km / 25.0) * 60 + 8)))
            legs.append(
                LocalLeg(
                    day=d_idx,
                    kind="accommodation-area to activity"
                    if prev_p is None
                    else "between activity references",
                    from_reference=area_anchor.id if prev_p is None else prev_p.id,
                    to_reference=p.id,
                    estimated_minutes=travel,
                    illustrative_cost_vnd=per_vehicle_leg * vehicles,
                )
            )
            cursor += travel
            dur = _visit_minutes(p)
            timed_visits.append(
                TimedStop(reference_id=p.id, start_minute=cursor, end_minute=cursor + dur)
            )
            cursor += dur + 15
            prev_p = p

        schedules.append(
            ScheduleDay(
                day=d_idx,
                date=day_date.isoformat(),
                area=area,
                free_from_minute=start_min,
                free_until_minute=end_min,
                rest_minutes=0 if is_half_day else 60,
                visits=timed_visits,
            )
        )

    hubs_raw, _ = artifact("hubs.json")
    _, transport_hash = artifact("transport.json")
    disc = discovery(knowledge)
    hub_refs = [
        HubReference.model_validate(h)
        for h in hubs_raw["hubs"]
        if any(h["id"] in {o.origin_hub, o.destination_hub} for o in in_opts)
    ]

    intercity_vnd = (
        (inbound.illustrative_fare_vnd if inbound else 0)
        + (outbound.illustrative_fare_vnd if outbound else 0)
    ) * travelers
    local_vnd = sum(leg.illustrative_cost_vnd for leg in legs)
    if is_half_day:
        half_day_cap = (350_000 if mobility == "car" else 550_000) * vehicles
        local_vnd = min(local_vnd, half_day_cap)
    est_subtotal = intercity_vnd + local_vnd

    new_comp = Composition(
        hubs=hub_refs,
        request=smart_req,
        discovery_version=disc["version"],
        discovery_sha256=disc["sha256"],
        transport_version=old_comp.transport_version,
        transport_sha256=transport_hash,
        status="complete",
        inbound=inbound,
        outbound=outbound,
        options=in_opts,
        days=schedules,
        local_legs=legs,
        accommodation=old_comp.accommodation,
        estimated_transport_subtotal_vnd=est_subtotal,
        warnings=[
            "Đề xuất điều chỉnh tối thiểu giữ nguyên các hoạt động bạn đã chọn từ dữ liệu ADORA.",
            "Chi phí di chuyển là ước tính mô phỏng; "
            "giá phòng, vé vào cửa và ăn uống chưa xác minh.",
        ],
    )
    ref_req = reference_request(smart_req, cluster)
    new_result = ReferenceResult(
        status="complete",
        request=ref_req,
        manifest_sha256=knowledge.manifest_sha256,
        considered=len(all_retained),
        eligible=len(all_retained),
        rejection_counts={},
        days=ref_days,
        warnings=list(new_comp.warnings),
        composition=new_comp,
    )
    new_result.generation_receipt = sign_generation_receipt(new_result)

    canvas.transport_options = in_opts
    canvas.selected_transport = inbound
    canvas.composition = new_result
    canvas.trip_span = compute_trip_span_semantics(
        new_comp,
        strict_total_days_requested=prefs.strict_total_days,
        duration_kind=prefs.duration_kind,
        time_budget_minutes=HALF_DAY_TIME_BUDGET_MINUTES if is_half_day else None,
    )
    canvas.budget_estimate = BudgetEstimate(
        estimated_transport_subtotal_vnd=est_subtotal,
        disclaimer=(
            "Chỉ gồm ước tính mô phỏng vận chuyển và di chuyển nội vùng. "
            "Lưu trú, vé tham quan và ăn uống chưa có báo giá."
        ),
        items=[
            BudgetEstimateItem(
                label=f"Di chuyển liên tỉnh khứ hồi ({travelers} khách)",
                amount_vnd=intercity_vnd,
                basis="Ước tính tuyến vận chuyển mô phỏng ADORA",
                status="simulated",
            ),
            BudgetEstimateItem(
                label=f"Di chuyển nội vùng ({'nửa ngày' if is_half_day else f'{new_days} ngày'})",
                amount_vnd=local_vnd,
                basis="Ước tính nội vùng theo số chặng",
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
    title_span = _duration_label(new_days, prefs.duration_kind)
    canvas.can_save_journey = bool(all_retained)
    canvas.save_preview = SaveJourneyPreview(
        suggested_title=f"Hành trình {meta['name']} · {title_span}",
        cluster=cluster,
        days=new_days,
        stop_count=len(all_retained),
        has_valid_receipt=True,
        mode="deterministic-preview",
        manifest_sha256=knowledge.manifest_sha256,
    )

    companions_val: Literal["solo", "couple", "family", "friends"] = (
        "solo" if travelers == 1 else "couple"
    )
    if canvas.commercial_selection and isinstance(canvas.commercial_selection, dict):
        tr_spec = canvas.commercial_selection.get("travelers") or {}
        if tr_spec.get("companions") in {"solo", "couple", "family", "friends"}:
            companions_val = cast(
                Literal["solo", "couple", "family", "friends"], tr_spec["companions"]
            )

    final_dur_kind: Literal["half_day", "one_day", "multi_day"] = (
        prefs.duration_kind
        if prefs.duration_kind is not None
        else ("one_day" if new_days == 1 else "multi_day")
    )
    updated_commercial = build_commercial_selection(
        destination_id=f"cluster:{cluster}",
        destination_name=meta["name"],
        duration_kind=final_dur_kind,
        days=new_days,
        travelers=travelers,
        companions=companions_val,
        composition_dict=new_result.model_dump(mode="json"),
    )
    canvas.commercial_selection = updated_commercial.model_dump(mode="json")
    updated.update({"preferences", "transport", "itinerary", "budget"})

    stop_refs = [p.id for p in all_retained]
    summary = (
        f"Đã tạo đề xuất điều chỉnh tối thiểu cho hành trình {meta['name']} ({title_span}), "
        f"giữ nguyên {len(stop_refs)} hoạt động bạn đã chọn."
    )
    return ToolExecutionOutput(
        ok=True,
        tool_name="modify_itinerary",
        summary=summary,
        grounded_refs=stop_refs,
        model_signal={
            "ok": True,
            "minimal_change": True,
            "cluster": cluster,
            "days": new_days,
            "duration_kind": prefs.duration_kind,
            "stop_count": len(stop_refs),
            "added_count": len(added_ids),
            "removed_count": len(removed_ids),
            "estimated_transport_subtotal_vnd": est_subtotal,
        },
    )
