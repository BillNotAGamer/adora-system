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

from typing import Literal, cast

from app.modules.admin.runtime_catalog import PublishedRuntimeOverlay
from app.modules.concierge.dates import format_date_vi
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
    TravelPreferences,
)
from app.modules.concierge.ticket_facts import cost_disclaimer, cost_items
from app.modules.concierge.trip_semantics import compute_trip_span_semantics
from app.modules.demo_planning.itinerary import (
    CITY_VI,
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
from app.modules.demo_planning.knowledge import Knowledge, distance
from app.modules.demo_planning.scheduling import HALF_DAY_MINUTES, stops_per_day
from app.modules.demo_planning.schemas import ReferencePlace
from app.modules.demo_planning.smart import compose
from app.modules.demo_planning.smart_schemas import SmartRequest
from app.modules.service_commerce.selection_contract import build_commercial_selection


class UnavailableActivityError(ValueError):
    """The itinerary holds stops the current catalogue no longer lists."""

    def __init__(self, names: list[str]) -> None:
        self.message_vi = (
            f"Danh mục hiện tại không còn {', '.join(names)}. Lịch trình của bạn đang được giữ "
            "nguyên; hãy cập nhật lịch trình theo danh mục mới rồi chỉnh tiếp."
        )
        super().__init__(self.message_vi)


SAME_PLACE_KM = 2.0


def current_listing(place: ReferencePlace, knowledge: Knowledge) -> ReferencePlace | None:
    """The same real place in the catalogue now loaded, even when it was given a new id."""
    listed = knowledge.places.get(place.id)
    if listed is not None:
        return listed
    name = place.name.strip().casefold()
    matches = [
        p
        for p in knowledge.places.values()
        if p.cluster == place.cluster
        and name in {n.strip().casefold() for n in (p.name, *p.aliases)}
        and distance(p, place) <= SAME_PLACE_KM
    ]
    return min(matches, key=lambda p: distance(p, place), default=None)


def drop_unlisted_stops(
    buckets: list[list[ReferencePlace]], knowledge: Knowledge
) -> tuple[list[list[ReferencePlace]], list[str]]:
    """Stops the current catalogue still lists, and the names of those it does not."""
    kept = [[p for p in bucket if current_listing(p, knowledge)] for bucket in buckets]
    gone = [
        _display_name(p) for bucket in buckets for p in bucket if not current_listing(p, knowledge)
    ]
    return kept, gone


def _display_name(place: ReferencePlace) -> str:
    refined = EDITORIAL_LABEL_REFINEMENTS.get(place.id)
    return refined[0] if refined else place.name


def format_vnd(amount: int) -> str:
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
            f"Ước tính di chuyển mô phỏng thay đổi {sign}{format_vnd(abs(cost_delta))} "
            f"(từ {format_vnd(cost_before or 0)} sang {format_vnd(cost_after or 0)})."
        )
    elif cost_before is not None and cost_after is not None:
        budget_implications.append(
            f"Ước tính di chuyển mô phỏng giữ nguyên ở mức {format_vnd(cost_after)}."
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
            f"Ước tính di chuyển: {sign}{format_vnd(abs(diff.estimated_cost_delta_vnd))}"
        )
    return bullets or ["Điều chỉnh cấu trúc hành trình theo yêu cầu"]


def itinerary_state(canvas: JourneyCanvasState) -> tuple[object, ...] | None:
    """What an itinerary consists of; equal states mean nothing was changed."""
    if canvas.composition is None or canvas.composition.composition is None:
        return None
    composition = canvas.composition.composition
    request = composition.request
    return (
        [[v.place.id for v in day.visits] for day in canvas.composition.days],
        [day.model_dump(mode="json") for day in composition.days],
        (request.origin, request.start_date, request.travelers, request.pace, request.mobility),
        request.child_ages,
        composition.inbound.id if composition.inbound else None,
        composition.outbound.id if composition.outbound else None,
        canvas.preferences.budget,
        canvas.preferences.duration_kind,
    )


def describe_changes(before: JourneyCanvasState, after: JourneyCanvasState) -> list[str]:
    """The real difference between two versions of an itinerary, in Vietnamese."""
    lines: list[str] = []
    old = before.composition.composition if before.composition else None
    new = after.composition.composition if after.composition else None
    if old is not None and new is not None:
        was, now = old.request, new.request
        if was.travelers != now.travelers:
            lines.append(f"Số người: {was.travelers} → {now.travelers}")
        if was.child_ages != now.child_ages:
            ages = ", ".join(str(age) for age in now.child_ages)
            lines.append(f"Trẻ em đi cùng: {f'{ages} tuổi' if ages else 'không có'}")
        if was.start_date != now.start_date:
            lines.append(
                f"Ngày đi: {format_date_vi(was.start_date)} → {format_date_vi(now.start_date)}"
            )
        if was.origin != now.origin:
            lines.append(f"Nơi xuất phát: {CITY_VI[was.origin]} → {CITY_VI[now.origin]}")
        if was.mobility != now.mobility:
            lines.append(
                "Xe tại điểm đến: " + ("xe 4 chỗ" if now.mobility == "car" else "xe 8 chỗ")
            )
    if after.preferences.budget and before.preferences.budget != after.preferences.budget:
        tiers = {"low": "tiết kiệm", "balanced": "cân bằng", "comfortable": "thoải mái"}
        lines.append(f"Mức ngân sách: {tiers[after.preferences.budget]}")
    return [*lines, *summarize_diff_vi(build_proposal_before_after_diff(before, after))]


def replan_canvas(
    canvas: JourneyCanvasState,
    knowledge: Knowledge,
    *,
    prefs: TravelPreferences,
    buckets: list[list[ReferencePlace]],
    added: list[ReferencePlace],
    overlay: PublishedRuntimeOverlay | None = None,
) -> StopPlan:
    """Re-time and re-price exactly these stops under `prefs`, then store them on the canvas.

    Raises `ItineraryConflict` or `UnavailableActivityError` and leaves the canvas untouched when
    the stops cannot all be kept.
    """
    from app.modules.concierge.tools import (
        _compute_unresolved_decisions,
        _transport_options_with_overlay,
        children_within,
    )

    assert canvas.composition is not None and canvas.composition.composition is not None
    assert prefs.destination_cluster is not None
    old_comp = canvas.composition.composition
    cluster = prefs.destination_cluster
    meta = PILOT_CLUSTER_METADATA[cluster]

    _, missing = drop_unlisted_stops([*buckets, added], knowledge)
    if missing:
        raise UnavailableActivityError(missing)
    buckets = [
        [p for p in (current_listing(old, knowledge) for old in bucket) if p] for bucket in buckets
    ]
    added = [p for p in (current_listing(old, knowledge) for old in added) if p]

    days = prefs.days or len(buckets)
    half_day = prefs.duration_kind == "half_day"
    request = SmartRequest(
        origin=prefs.origin or old_comp.request.origin,
        destination_id=old_comp.request.destination_id,
        start_date=prefs.start_date or old_comp.request.start_date,
        days=max(2, days),  # SmartRequest starts at 2 days; `days` stays the real trip length
        intents=list(old_comp.request.intents),
        budget=prefs.budget or old_comp.request.budget,
        pace=prefs.pace or old_comp.request.pace,
        travelers=prefs.travelers or old_comp.request.travelers,
        child_ages=children_within(prefs.child_ages, prefs.travelers or old_comp.request.travelers),
        mobility=prefs.mobility,
        day_start_minute=old_comp.request.day_start_minute,
        day_end_minute=old_comp.request.day_end_minute,
        excluded_ids=[i for i in prefs.excluded_ids if i in knowledge.places][:28],
    )
    options = _transport_options_with_overlay(request, cluster, overlay, trip_days=days)
    inbound = choose_connection(
        options,
        transport_id=prefs.transport_id,
        preferred_mode=prefs.preferred_transport_mode,
        avoid_flight=prefs.avoid_flight,
        budget=prefs.budget,
    )
    plan = plan_stops(
        knowledge,
        cluster=cluster,
        places=[*(p for b in buckets for p in b), *added],
        request=request,
        days=days,
        inbound=inbound,
        outbound=return_connection(
            inbound,
            modeled_options(request, cluster, trip_days=days, reverse=True),
            start_date=request.start_date,
            trip_days=days,
        ),
        half_day=half_day,
        # A shorter trip has to be laid out again; a longer one just gains open days.
        keep_buckets=[*buckets, *([] for _ in range(days - len(buckets)))]
        if days >= len(buckets)
        else None,
        added=added,
        dates_moved=request.start_date != old_comp.request.start_date,
    )

    gap_note = (
        transport_gap_note(
            request.origin,
            cluster,
            options,
            preferred_mode=prefs.preferred_transport_mode,
            avoid_flight=prefs.avoid_flight,
        )
        if inbound is None
        else None
    )
    result = build_result(
        knowledge,
        cluster=cluster,
        plan=plan,
        request=request,
        options=options,
        accommodation=old_comp.accommodation,
        warnings=[
            *([gap_note] if gap_note else []),
            "Điều chỉnh này giữ nguyên các hoạt động bạn đã chọn từ dữ liệu ADORA.",
            "Chi phí di chuyển là ước tính mô phỏng; giá phòng và ăn uống chưa xác minh.",
        ],
    )
    composition = result.composition
    assert composition is not None
    costs = cost_summary(composition, half_day=half_day)

    prefs.days = days
    prefs.transport_id = inbound.id if inbound else None
    canvas.preferences = prefs
    canvas.transport_options = options
    canvas.selected_transport = inbound
    canvas.composition = result
    canvas.planning_coverage_note = gap_note
    canvas.trip_span = compute_trip_span_semantics(
        composition,
        strict_total_days_requested=prefs.strict_total_days,
        duration_kind=prefs.duration_kind or ("one_day" if days == 1 else "multi_day"),
    )
    canvas.budget_estimate = BudgetEstimate(
        estimated_transport_subtotal_vnd=costs.total_vnd,
        disclaimer=cost_disclaimer(composition.tickets),
        items=[
            BudgetEstimateItem(
                label=f"Di chuyển liên tỉnh khứ hồi ({request.travelers} khách)",
                amount_vnd=costs.intercity_vnd if inbound else None,
                basis="Ước tính tuyến vận chuyển mô phỏng ADORA"
                if inbound
                else "Chưa có tuyến phù hợp",
                status="simulated" if inbound else "unknown",
            ),
            BudgetEstimateItem(
                label=f"Di chuyển nội vùng ({'nửa ngày' if half_day else f'{days} ngày'})",
                amount_vnd=costs.local_vnd,
                basis="Ước tính nội vùng theo số chặng",
                status="estimated",
            ),
            *cost_items(composition.tickets),
        ],
    )
    canvas.can_save_journey = bool(plan.stops)
    canvas.save_preview = (
        SaveJourneyPreview(
            suggested_title=(
                f"Hành trình {meta['name']} · {_duration_label(days, prefs.duration_kind)}"
            ),
            cluster=cluster,
            days=days,
            stop_count=len(plan.stops),
            has_valid_receipt=True,
            mode="deterministic-preview",
            manifest_sha256=knowledge.manifest_sha256,
        )
        if plan.stops
        else None
    )
    refresh_commercial_selection(canvas)
    canvas.unresolved_decisions = _compute_unresolved_decisions(canvas)
    return plan


def replan_or_trim(
    canvas: JourneyCanvasState,
    knowledge: Knowledge,
    *,
    prefs: TravelPreferences,
    buckets: list[list[ReferencePlace]],
    added: list[ReferencePlace],
    overlay: PublishedRuntimeOverlay | None = None,
    may_trim: bool,
) -> tuple[StopPlan, list[str]]:
    """`replan_canvas`, letting go of ADORA's own suggestions when the new trip is too short.

    `may_trim` is only for drafts the traveler never confirmed: their stops were ADORA's proposal.
    The names that were let go are returned so the change is always said out loud.
    """
    buckets = [[current_listing(p, knowledge) or p for p in bucket] for bucket in buckets]
    try:
        plan = replan_canvas(
            canvas, knowledge, prefs=prefs, buckets=buckets, added=added, overlay=overlay
        )
        return plan, []
    except ItineraryConflict as conflict:
        trim = next(
            (o for o in conflict.report.alternatives if o["action"] == "trim_selection"), None
        )
        if not may_trim or added or trim is None:
            raise
    kept = set(trim["keep_activity_ids"])
    dropped = [_display_name(p) for bucket in buckets for p in bucket if p.id not in kept]
    plan = replan_canvas(
        canvas,
        knowledge,
        prefs=prefs,
        buckets=[[p for p in bucket if p.id in kept] for bucket in buckets],
        added=[],
        overlay=overlay,
    )
    note = f"ADORA đã bớt {len(dropped)} điểm gợi ý không còn vừa giờ: {', '.join(dropped)}."
    canvas.planning_coverage_note = " ".join(filter(None, [canvas.planning_coverage_note, note]))
    return plan, dropped


async def suggestions_for_new_days(
    canvas: JourneyCanvasState, knowledge: Knowledge, new_days: int | None
) -> list[ReferencePlace]:
    """Stops to propose for days added to a draft the traveler has not confirmed yet."""
    if (
        canvas.confirmed_selections_locked
        or canvas.composition is None
        or canvas.composition.composition is None
        or new_days is None
        or new_days <= len(canvas.composition.days)
    ):
        return []
    request = canvas.composition.composition.request
    # The whole request is recomposed for ideas only; the stops already on the canvas stay put.
    try:
        fresh = await compose(
            request.model_copy(
                update={
                    "days": new_days,
                    "transport_id": None,
                    "configuration_sha256": None,
                    "excluded_ids": [
                        i for i in canvas.preferences.excluded_ids if i in knowledge.places
                    ],
                }
            ),
            knowledge,
            without_transport=True,
            schedule_without_transport=True,
        )
    except ValueError:
        return []  # an older draft may start from an id the catalogue no longer has
    current = {v.place.id for day in canvas.composition.days for v in day.visits}
    room = stops_per_day(request.pace) * (new_days - len(canvas.composition.days))
    ideas = [v.place for day in fresh.days for v in day.visits if v.place.id not in current]
    return ideas[: min(6, room)]


def refresh_commercial_selection(canvas: JourneyCanvasState) -> None:
    """Keep the commercial contract describing the itinerary the canvas now holds."""
    prefs = canvas.preferences
    if (
        canvas.composition is None
        or canvas.composition.composition is None
        or not prefs.destination_cluster
    ):
        return
    travelers = canvas.composition.composition.request.travelers
    companions: Literal["solo", "couple", "family", "friends"] = (
        "solo" if travelers == 1 else "couple"
    )
    if canvas.commercial_selection:
        stated = (canvas.commercial_selection.get("travelers") or {}).get("companions")
        if stated in {"solo", "couple", "family", "friends"}:
            companions = cast(Literal["solo", "couple", "family", "friends"], stated)
    days = len(canvas.composition.days)
    kind = prefs.duration_kind
    if kind is None or (kind == "multi_day") != (days > 1):
        kind = "one_day" if days == 1 else "multi_day"
    canvas.commercial_selection = build_commercial_selection(
        destination_id=f"cluster:{prefs.destination_cluster}",
        destination_name=PILOT_CLUSTER_METADATA[prefs.destination_cluster]["name"],
        duration_kind=kind,
        days=days,
        travelers=travelers,
        companions=companions,
        composition_dict=canvas.composition.model_dump(mode="json"),
    ).model_dump(mode="json")


def not_applied(message_vi: str, conflict: ItineraryConflict | None) -> ToolExecutionOutput:
    """A change that does not fit is reported as not applied, with the smallest way out."""
    code = "schedule_infeasible" if conflict else "activity_unavailable"
    return ToolExecutionOutput(
        ok=False,
        tool_name="modify_itinerary",
        summary=message_vi,
        error_code=code,
        model_signal={
            "ok": False,
            "applied": False,
            "error": code,
            "smallest_adjustments": [
                {
                    key: option[key]
                    for key in ("action", "suggested_days", "suggested_pace", "keep_count")
                    if key in option
                }
                for option in (conflict.report.alternatives if conflict else [])
            ],
        },
    )


def apply_minimal_change_modification(
    args: ModifyItineraryInput,
    canvas: JourneyCanvasState,
    knowledge: Knowledge,
    updated: set[str],
    *,
    overlay: PublishedRuntimeOverlay | None = None,
) -> ToolExecutionOutput:
    """Apply a minimal-change modification to the current itinerary.

    Preserves the customer's exact selected activity list unless the customer explicitly requests
    additions, removals, replacements, or full regeneration. A change that cannot keep every stop
    leaves the canvas as it was.
    """
    comp_result = canvas.composition
    if (
        comp_result is None
        or comp_result.composition is None
        or not canvas.preferences.destination_cluster
    ):
        return ToolExecutionOutput(
            ok=False,
            tool_name="modify_itinerary",
            summary="Chưa có lịch trình đã xác nhận để điều chỉnh.",
            error_code="no_active_itinerary",
            model_signal={"ok": False, "error": "no_active_itinerary"},
        )

    prefs = canvas.preferences.model_copy(deep=True)
    cluster = canvas.preferences.destination_cluster
    meta = PILOT_CLUSTER_METADATA[cluster]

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
                    "Điểm thay thế không thuộc điểm đến hiện tại hoặc không tồn tại trong dữ liệu."
                ),
                error_code="invalid_replacement_activity",
                model_signal={"ok": False, "error": "invalid_replacement_activity"},
            )
        if any(p.id == new_place.id for bucket in day_buckets for p in bucket):
            return ToolExecutionOutput(
                ok=False,
                tool_name="modify_itinerary",
                summary="Điểm thay thế này đã có trong lịch trình của bạn.",
                error_code="duplicate_activity",
                model_signal={"ok": False, "error": "duplicate_activity"},
            )
        replaced = False
        for bucket in day_buckets:
            for idx, place in enumerate(bucket):
                if place.id == args.replace_activity_old_id:
                    bucket[idx] = new_place
                    replaced = True
                    if place.id not in prefs.excluded_ids:
                        prefs.excluded_ids.append(place.id)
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
    added: list[ReferencePlace] = []
    existing_ids = {p.id for b in day_buckets for p in b}
    for aid in args.add_activity_ids:
        added_place = knowledge.places.get(aid)
        if added_place is None or added_place.cluster != cluster or aid in existing_ids:
            continue
        added.append(added_place)
        existing_ids.add(aid)
        prefs.excluded_ids = [i for i in prefs.excluded_ids if i != aid]

    # 6. Apply preference/duration/transport updates cleanly
    old_days = len(day_buckets)
    new_days = args.days if args.days is not None else (prefs.days or old_days)
    if args.duration_kind == "half_day":
        new_days = 1
        prefs.duration_kind = "half_day"
        prefs.half_day_time_budget_minutes = HALF_DAY_MINUTES
    elif args.duration_kind == "one_day":
        new_days = 1
        prefs.duration_kind = "one_day"
        prefs.half_day_time_budget_minutes = None
    elif args.duration_kind == "multi_day" or new_days >= 2:
        prefs.duration_kind = "multi_day"
        prefs.half_day_time_budget_minutes = None
    elif prefs.duration_kind in {None, "multi_day"}:
        prefs.duration_kind = "one_day"

    prefs.days = new_days
    if args.budget is not None:
        prefs.budget = args.budget
    if args.pace is not None:
        prefs.pace = args.pace
    if args.travelers is not None:
        prefs.travelers = args.travelers
    if args.child_ages is not None:
        prefs.child_ages = args.child_ages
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

    for item in args.add_interests:
        if item not in prefs.interests and len(prefs.interests) < 5:
            prefs.interests.append(item)

    # 7. Re-time and re-price the same stops; never drop, add or lengthen anything silently
    try:
        plan, dropped = replan_or_trim(
            canvas,
            knowledge,
            prefs=prefs,
            buckets=day_buckets,
            added=added,
            overlay=overlay,
            may_trim=not canvas.confirmed_selections_locked
            and not args.replace_activity_old_id
            and not args.reorder_place_ids,
        )
    except ItineraryConflict as conflict:
        return not_applied(conflict.report.message_vi, conflict)
    except UnavailableActivityError as gone:
        return not_applied(gone.message_vi, None)
    updated.update({"preferences", "transport", "itinerary", "budget"})

    stop_refs = [p.id for p in plan.stops]
    summary = (
        f"Đã chỉnh hành trình {meta['name']} ({_duration_label(new_days, prefs.duration_kind)}), "
        f"giữ {len(stop_refs) - len(added)} điểm hiện có"
        + (f", thêm {len(added)} điểm" if added else "")
        + (f", bỏ {len(removed_ids)} điểm" if removed_ids else "")
        + "."
        + (f" {canvas.planning_coverage_note}" if canvas.planning_coverage_note else "")
    )
    return ToolExecutionOutput(
        ok=True,
        tool_name="modify_itinerary",
        summary=summary,
        grounded_refs=stop_refs,
        model_signal={
            "ok": True,
            "applied": True,
            "minimal_change": True,
            "cluster": cluster,
            "days": new_days,
            "duration_kind": prefs.duration_kind,
            "stop_count": len(stop_refs),
            "added_count": len(added),
            "removed_count": len(removed_ids),
            "suggestions_dropped_to_fit": len(dropped),
            "transport_selected": canvas.selected_transport is not None,
            "estimated_transport_subtotal_vnd": (
                canvas.budget_estimate.estimated_transport_subtotal_vnd
                if canvas.budget_estimate
                else None
            ),
        },
    )
