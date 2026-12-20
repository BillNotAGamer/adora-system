"""Authoritative backend Personal Journey Workspace mutations and eligible activity alternatives."""

from __future__ import annotations

from typing import Any

from app.modules.admin.runtime_catalog import PublishedRuntimeOverlay
from app.modules.concierge.editorial_catalog import EDITORIAL_LABEL_REFINEMENTS
from app.modules.concierge.minimal_change import (
    UnavailableActivityError,
    drop_unlisted_stops,
    replan_canvas,
    replan_or_trim,
    suggestions_for_new_days,
)
from app.modules.concierge.schemas import (
    EligibleAlternativePlace,
    JourneyCanvasState,
    WorkspaceMutationRequest,
)
from app.modules.concierge.tools import (
    CLUSTER_ANCHOR_PREFERENCE,
    CLUSTER_LABELS,
    ConciergeToolRegistry,
    _build_smart_request,
    _transport_options_with_overlay,
)
from app.modules.demo_planning import editorial, visiting
from app.modules.demo_planning.itinerary import ItineraryConflict
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.scheduling import visit_minutes
from app.modules.demo_planning.schemas import ReferencePlace

DEFAULT_SUMMARY = "cập nhật lịch trình trong Không gian hành trình"


class WorkspaceValidationError(ValueError):
    """Raised when a requested Workspace mutation is invalid or infeasible."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _active_stop_ids(canvas: JourneyCanvasState) -> set[str]:
    if canvas.composition is None:
        return set()
    return {v.place.id for d in canvas.composition.days for v in d.visits}


async def _edit_current_itinerary(
    working: JourneyCanvasState,
    body: WorkspaceMutationRequest,
    knowledge: Knowledge,
    overlay: PublishedRuntimeOverlay | None,
) -> None:
    """Apply the edit to the stops already on the canvas: nothing else is added or dropped."""
    assert working.composition is not None
    prefs = working.preferences
    buckets = [[visit.place for visit in day.visits] for day in working.composition.days]
    added: list[ReferencePlace] = []
    notes: list[str] = []

    if body.remove_activity_id is not None:
        buckets = [[p for p in bucket if p.id != body.remove_activity_id] for bucket in buckets]
    if body.restore_excluded_id is not None:
        restored = knowledge.places.get(body.restore_excluded_id)
        if restored is None or restored.cluster != prefs.destination_cluster:
            raise WorkspaceValidationError(
                "invalid_activity_id", "Điểm này không còn trong danh mục của điểm đến hiện tại."
            )
        if restored.id not in _active_stop_ids(working):
            added.append(restored)
    if body.replace_activity is not None:
        new_place = knowledge.places[body.replace_activity.new_id]
        old_id = body.replace_activity.old_id
        buckets = [[new_place if p.id == old_id else p for p in bucket] for bucket in buckets]
    if body.reorder_day is not None:
        index = body.reorder_day.day - 1
        by_id = {p.id: p for p in buckets[index]}
        buckets[index] = [by_id[i] for i in body.reorder_day.ordered_place_ids]

    if not body.model_fields_set - {"expected_revision"}:
        # Asked only to bring the itinerary up to date: what is no longer listed goes, by name.
        buckets, gone = drop_unlisted_stops(buckets, knowledge)
        if gone:
            if not any(buckets):
                raise WorkspaceValidationError(
                    "activity_unavailable",
                    "Danh mục mới không còn điểm nào trong lịch trình này. "
                    "Bản cũ vẫn được giữ để xem; hãy tạo lịch trình mới cho nơi bạn muốn đi.",
                )
            notes.append(
                f"Danh mục mới không còn {', '.join(gone)} nên ADORA đã bỏ khỏi lịch trình."
            )

    ideas = [] if added else await suggestions_for_new_days(working, knowledge, body.days)
    draft = working.model_copy(deep=True)
    try:
        try:
            plan = replan_canvas(
                draft, knowledge, prefs=prefs, buckets=buckets, added=added + ideas, overlay=overlay
            )
        except ItineraryConflict:
            plan, _dropped = replan_or_trim(
                draft,
                knowledge,
                prefs=prefs,
                buckets=buckets,
                added=added,
                overlay=overlay,
                may_trim=not working.confirmed_selections_locked
                and body.replace_activity is None
                and body.reorder_day is None,
            )
    except ItineraryConflict as conflict:
        raise WorkspaceValidationError("schedule_infeasible", conflict.report.message_vi) from None
    except UnavailableActivityError as gone:
        raise WorkspaceValidationError("activity_unavailable", gone.message_vi) from None
    if body.reorder_day is not None and [p.id for p in plan.buckets[body.reorder_day.day - 1]] != (
        body.reorder_day.ordered_place_ids
    ):
        raise WorkspaceValidationError(
            "schedule_infeasible",
            f"Thứ tự này không vừa khung giờ ngày {body.reorder_day.day}; "
            "thứ tự cũ được giữ nguyên.",
        )
    if notes:
        draft.planning_coverage_note = " ".join(
            filter(None, [draft.planning_coverage_note, *notes])
        )
    for field in JourneyCanvasState.model_fields:
        setattr(working, field, getattr(draft, field))


def list_eligible_alternatives(
    canvas: JourneyCanvasState,
    knowledge: Knowledge,
    *,
    limit: int = 12,
) -> list[EligibleAlternativePlace]:
    """Return grounded, eligible replacement activities for the active planning cluster."""
    cluster = canvas.preferences.destination_cluster
    if not cluster:
        return []
    scheduled = _active_stop_ids(canvas)
    candidates = [
        place
        for place in knowledge.places.values()
        if place.cluster == cluster and place.id not in scheduled
    ]
    candidates.sort(
        key=lambda p: (
            -editorial.SELECTION.get(p.id, ("", (), 0))[2],
            0 if p.quality == "R2" else 1,
            p.name,
        )
    )
    out: list[EligibleAlternativePlace] = []
    for place in candidates[:limit]:
        refined = EDITORIAL_LABEL_REFINEMENTS.get(place.id)
        record = visiting.info(place.id)
        out.append(
            EligibleAlternativePlace(
                id=place.id,
                display_name=refined[0] if refined else place.name,
                source_name=place.name,
                area=place.area,
                taxonomy=place.taxonomy,
                topics=list(place.topics),
                quality=place.quality,
                estimated_visit_minutes=visit_minutes(place),
                latitude=place.latitude,
                longitude=place.longitude,
                editorial_note=refined[1] if refined else None,
                price_vi=record and visiting.price_headline(record),
                hours_vi=record and visiting.hours_headline(record),
            )
        )
    return out


async def apply_workspace_mutation(
    canvas: JourneyCanvasState,
    body: WorkspaceMutationRequest,
    knowledge: Knowledge,
    *,
    overlay: PublishedRuntimeOverlay | None = None,
) -> tuple[JourneyCanvasState, str]:
    """Validate and apply a structured Workspace edit via authoritative backend composition."""
    working = canvas.model_copy(deep=True)
    prefs = working.preferences
    updated_sections: list[str] = []
    summary_parts: list[str] = []

    if (
        body.destination_cluster is not None
        and body.destination_cluster != prefs.destination_cluster
    ):
        prefs.destination_cluster = body.destination_cluster
        prefs.destination_id = CLUSTER_ANCHOR_PREFERENCE[body.destination_cluster]
        prefs.destination_name = CLUSTER_LABELS[body.destination_cluster]
        prefs.requested_unsupported_destination = None
        prefs.excluded_ids = []
        prefs.transport_id = None
        updated_sections.extend(["destination", "preferences", "transport", "itinerary"])
        summary_parts.append(f"chuyển điểm đến sang {prefs.destination_name}")

    if not prefs.destination_cluster:
        raise WorkspaceValidationError(
            "destination_required",
            "Vui lòng chọn cụm điểm đến hỗ trợ (Đà Lạt, Hà Nội hoặc Đà Nẵng – Hội An).",
        )

    if body.origin is not None and body.origin != prefs.origin:
        prefs.origin = body.origin
        prefs.transport_id = None
        updated_sections.extend(["preferences", "transport", "itinerary", "budget"])
        summary_parts.append(f"đổi điểm xuất phát sang {body.origin}")

    if body.start_date is not None and body.start_date != prefs.start_date:
        prefs.start_date = body.start_date
        updated_sections.extend(["preferences", "transport", "itinerary"])
        summary_parts.append(f"đổi ngày khởi hành sang {body.start_date}")

    if body.days is not None and body.days != prefs.days:
        prefs.days = body.days
        prefs.duration_kind = "multi_day"  # the Workspace offers 2 to 7 days
        prefs.half_day_time_budget_minutes = None
        updated_sections.extend(["preferences", "itinerary", "budget"])
        summary_parts.append(f"đổi thời lượng thành {body.days} ngày")

    if body.travelers is not None and body.travelers != prefs.travelers:
        prefs.travelers = body.travelers
        updated_sections.extend(["preferences", "budget"])
        summary_parts.append(f"đổi số khách thành {body.travelers} người")

    if body.child_ages is not None and body.child_ages != prefs.child_ages:
        if len(body.child_ages) >= (prefs.travelers or 2):
            raise WorkspaceValidationError(
                "invalid_child_ages",
                "Số trẻ em phải ít hơn tổng số khách, vì đoàn cần ít nhất một người lớn.",
            )
        prefs.child_ages = body.child_ages
        updated_sections.extend(["preferences", "budget"])
        summary_parts.append(f"cập nhật {len(body.child_ages)} trẻ em đi cùng")

    if body.pace is not None and body.pace != prefs.pace:
        prefs.pace = body.pace
        updated_sections.extend(["preferences", "itinerary"])
        summary_parts.append(f"đổi nhịp đi sang {body.pace}")

    if body.budget is not None and body.budget != prefs.budget:
        prefs.budget = body.budget
        updated_sections.extend(["preferences", "budget"])
        summary_parts.append(f"đổi mức ngân sách ưu tiên sang {body.budget}")

    if body.avoid_flight is not None:
        prefs.avoid_flight = body.avoid_flight
        if body.avoid_flight:
            prefs.transport_id = None
            prefs.preferred_transport_mode = "coach"
        updated_sections.extend(["preferences", "transport", "itinerary", "budget"])

    if body.preferred_transport_mode is not None:
        prefs.preferred_transport_mode = body.preferred_transport_mode
        prefs.transport_id = None
        if body.preferred_transport_mode == "flight":
            prefs.avoid_flight = False
        updated_sections.extend(["preferences", "transport", "itinerary", "budget"])
        summary_parts.append(f"chọn phương thức {body.preferred_transport_mode}")

    if body.mobility is not None and body.mobility != prefs.mobility:
        prefs.mobility = body.mobility
        updated_sections.extend(["preferences", "itinerary", "budget"])
        summary_parts.append(f"đổi xe nội vùng sang {body.mobility}")

    if body.transport_id is not None:
        cluster = prefs.destination_cluster
        dest_id = prefs.destination_id or CLUSTER_ANCHOR_PREFERENCE[cluster]
        probe_req = _build_smart_request(prefs, dest_id, include_transport=False)
        valid_options = _transport_options_with_overlay(
            probe_req, cluster, overlay, trip_days=prefs.days
        )
        matched = next((o for o in valid_options if o.id == body.transport_id), None)
        if matched is None:
            raise WorkspaceValidationError(
                "invalid_transport_option",
                "Phương án di chuyển được chọn không khớp với chặng hiện tại.",
            )
        prefs.transport_id = matched.id
        prefs.preferred_transport_mode = matched.mode
        prefs.avoid_flight = matched.mode != "flight"
        updated_sections.extend(["transport", "itinerary", "budget"])
        summary_parts.append(f"chọn phương án {matched.carrier} ({matched.mode})")

    active_ids = _active_stop_ids(working)
    if body.remove_activity_id is not None:
        if body.remove_activity_id not in active_ids:
            raise WorkspaceValidationError(
                "invalid_activity_id",
                "Điểm tham quan cần bỏ không tồn tại trong lịch trình hiện tại.",
            )
        if body.remove_activity_id not in prefs.excluded_ids:
            prefs.excluded_ids.append(body.remove_activity_id)
        updated_sections.extend(["itinerary", "preferences"])
        summary_parts.append("bỏ 1 điểm tham quan khỏi lịch trình")

    if body.restore_excluded_id is not None:
        prefs.excluded_ids = [x for x in prefs.excluded_ids if x != body.restore_excluded_id]
        updated_sections.extend(["itinerary", "preferences"])
        summary_parts.append("khôi phục 1 điểm đã bỏ")

    if body.replace_activity is not None:
        if working.composition is None or working.composition.composition is None:
            raise WorkspaceValidationError(
                "itinerary_required", "Chưa có lịch trình đã ghép để thay thế hoạt động."
            )
        old_id = body.replace_activity.old_id
        new_id = body.replace_activity.new_id
        if old_id not in active_ids:
            raise WorkspaceValidationError(
                "invalid_activity_id",
                "Hoạt động cần thay thế không thuộc lịch trình hiện tại.",
            )
        new_place = knowledge.places.get(new_id)
        if new_place is None or new_place.cluster != prefs.destination_cluster:
            raise WorkspaceValidationError(
                "invalid_replacement_activity",
                "Điểm thay thế không thuộc tập nguồn đủ điều kiện của cụm điểm đến này.",
            )
        if new_id in active_ids:
            raise WorkspaceValidationError(
                "duplicate_activity",
                "Điểm thay thế này đã có trong lịch trình của bạn.",
            )
        if old_id not in prefs.excluded_ids:
            prefs.excluded_ids.append(old_id)
        updated_sections.extend(["itinerary", "handoff"])
        summary_parts.append(f"thay thế 1 điểm sang {new_place.name}")

    if body.reorder_day is not None:
        if working.composition is None or working.composition.composition is None:
            raise WorkspaceValidationError(
                "itinerary_required", "Chưa có lịch trình đã ghép để sắp xếp lại thứ tự."
            )
        day_no = body.reorder_day.day
        if not (1 <= day_no <= len(working.composition.days)):
            raise WorkspaceValidationError("invalid_day", "Số thứ tự ngày không hợp lệ.")
        day_idx = day_no - 1
        target_day = working.composition.days[day_idx]
        existing_map = {v.place.id: v for v in target_day.visits}
        requested_ids = body.reorder_day.ordered_place_ids
        if len(requested_ids) != len(existing_map) or set(requested_ids) != set(existing_map):
            raise WorkspaceValidationError(
                "invalid_reorder_permutation",
                "Danh sách sắp xếp phải khớp chính xác các điểm tham quan hiện có trong ngày.",
            )
        updated_sections.extend(["itinerary", "handoff"])
        summary_parts.append(f"sắp xếp lại thứ tự điểm ngày {day_no}")

    if (
        working.composition is not None
        and working.composition.composition is not None
        and working.composition.request.cluster == prefs.destination_cluster
        and any(day.visits for day in working.composition.days)
    ):
        await _edit_current_itinerary(working, body, knowledge, overlay)
        working.updated_sections = list(dict.fromkeys(updated_sections))
        return working, "; ".join(
            summary_parts
        ) or "cập nhật lịch trình trong Không gian hành trình"

    registry = ConciergeToolRegistry(knowledge, overlay=overlay)
    compose_args: dict[str, Any] = {
        "destination_id_or_cluster": prefs.destination_cluster,
        "origin": prefs.origin or "SGN",
        "start_date": prefs.start_date,
        "days": max(2, prefs.days or 3),
        "interests": prefs.interests or ["nature", "culture"],
        "budget": prefs.budget,  # an unstated budget stays unstated
        "pace": prefs.pace or "balanced",
        "travelers": prefs.travelers or 2,
        "transport_id": prefs.transport_id,
        "preferred_transport_mode": prefs.preferred_transport_mode,
        "avoid_flight": prefs.avoid_flight,
        "mobility": prefs.mobility,
    }
    tool_out, _, recomposed = await registry.execute("compose_itinerary", compose_args, working)
    if not tool_out.ok or recomposed.composition is None:
        raise WorkspaceValidationError(
            tool_out.error_code or "composition_failed",
            "Không thể ghép lại lịch trình với tổ hợp tiêu chí này; hãy thử điều chỉnh lại.",
        )

    from app.modules.concierge.trip_semantics import enrich_canvas_semantics

    enrich_canvas_semantics(
        recomposed,
        strict_total_days_requested=recomposed.preferences.strict_total_days,
    )
    merged_sections = [*recomposed.updated_sections, *updated_sections]
    recomposed.updated_sections = list(dict.fromkeys(merged_sections))
    return recomposed, "; ".join(summary_parts) or DEFAULT_SUMMARY
