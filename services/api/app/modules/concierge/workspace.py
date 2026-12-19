"""Authoritative backend Personal Journey Workspace mutations and eligible activity alternatives."""

from __future__ import annotations

from typing import Any

from app.modules.admin.runtime_catalog import PublishedRuntimeOverlay
from app.modules.concierge.editorial_catalog import EDITORIAL_LABEL_REFINEMENTS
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
    _select_transport_option,
    _transport_options_with_overlay,
)
from app.modules.demo_planning import editorial
from app.modules.demo_planning.journeys import receipt as build_receipt
from app.modules.demo_planning.knowledge import Knowledge, distance
from app.modules.demo_planning.schemas import ReferenceDay, ReferenceVisit
from app.modules.demo_planning.smart_schemas import ScheduleDay, TimedStop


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


def _recompute_day_schedule(
    day_index: int,
    day_visits: list[ReferenceVisit],
    existing_schedule_day: ScheduleDay,
    mobility: str,
) -> tuple[list[ReferenceVisit], ScheduleDay]:
    """Recompute geodesic gaps and timed stop windows within the day's feasible free window."""
    day_start = existing_schedule_day.free_from_minute
    day_end_limit = existing_schedule_day.free_until_minute
    speed_kmh = 26.0 if mobility == "car" else 22.0
    cursor = day_start
    timed_stops: list[TimedStop] = []
    updated_visits: list[ReferenceVisit] = []
    total_rest = 0

    for idx, visit in enumerate(day_visits):
        geo_km: float | None = None
        if idx > 0:
            prev_place = day_visits[idx - 1].place
            geo_km = round(distance(prev_place, visit.place), 2)
            transfer_min = max(12, min(90, int(round((geo_km / speed_kmh) * 60)) + 10))
            cursor += transfer_min
        end_min = cursor + visit.estimated_visit_minutes
        if end_min > day_end_limit:
            raise WorkspaceValidationError(
                "schedule_infeasible",
                "Thứ tự hoặc điểm thay thế mới vượt khung giờ khả thi trong ngày; "
                "hãy giảm nhịp độ hoặc chọn điểm gần hơn.",
            )
        timed_stops.append(
            TimedStop(
                reference_id=visit.place.id,
                start_minute=cursor,
                end_minute=end_min,
            )
        )
        updated_visits.append(
            ReferenceVisit(
                place=visit.place,
                estimated_visit_minutes=visit.estimated_visit_minutes,
                geodesic_from_previous_km=geo_km,
            )
        )
        if idx + 1 < len(day_visits):
            cursor = end_min + 20
            total_rest += 20

    return (
        updated_visits,
        ScheduleDay(
            day=day_index + 1,
            date=existing_schedule_day.date,
            area=existing_schedule_day.area,
            free_from_minute=day_start,
            free_until_minute=day_end_limit,
            rest_minutes=max(total_rest, existing_schedule_day.rest_minutes),
            visits=timed_stops,
        ),
    )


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
        out.append(
            EligibleAlternativePlace(
                id=place.id,
                display_name=refined[0] if refined else place.name,
                source_name=place.name,
                area=place.area,
                taxonomy=place.taxonomy,
                topics=list(place.topics),
                quality=place.quality,
                estimated_visit_minutes=90 if place.taxonomy == "museum" else 75,
                latitude=place.latitude,
                longitude=place.longitude,
                editorial_note=refined[1] if refined else None,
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
        updated_sections.extend(["preferences", "itinerary", "budget"])
        summary_parts.append(f"đổi thời lượng thành {body.days} ngày")

    if body.travelers is not None and body.travelers != prefs.travelers:
        prefs.travelers = body.travelers
        updated_sections.extend(["preferences", "budget"])
        summary_parts.append(f"đổi số khách thành {body.travelers} người")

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
        valid_options = _transport_options_with_overlay(probe_req, cluster, overlay)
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

    if body.restore_excluded_id is not None and body.restore_excluded_id in prefs.excluded_ids:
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
        new_days: list[ReferenceDay] = []
        new_sched_days: list[ScheduleDay] = []
        for idx, day_obj in enumerate(working.composition.days):
            replaced_visits: list[ReferenceVisit] = []
            touched = False
            for visit in day_obj.visits:
                if visit.place.id == old_id:
                    touched = True
                    replaced_visits.append(
                        ReferenceVisit(
                            place=new_place,
                            estimated_visit_minutes=90 if new_place.taxonomy == "museum" else 75,
                            geodesic_from_previous_km=None,
                        )
                    )
                else:
                    replaced_visits.append(visit)
            sched_day = working.composition.composition.days[idx]
            if touched:
                norm_visits, norm_sched = _recompute_day_schedule(
                    idx, replaced_visits, sched_day, prefs.mobility
                )
                new_days.append(
                    ReferenceDay(day=day_obj.day, area=day_obj.area, visits=norm_visits)
                )
                new_sched_days.append(norm_sched)
            else:
                new_days.append(
                    ReferenceDay(day=day_obj.day, area=day_obj.area, visits=replaced_visits)
                )
                new_sched_days.append(sched_day)

        working.composition.days = new_days
        working.composition.composition.days = new_sched_days
        working.composition.generation_receipt = build_receipt(working.composition)
        if old_id not in prefs.excluded_ids:
            prefs.excluded_ids.append(old_id)
        updated_sections.extend(["itinerary", "handoff"])
        summary_parts.append(f"thay thế 1 điểm sang {new_place.name}")
        from app.modules.concierge.trip_semantics import enrich_canvas_semantics

        enrich_canvas_semantics(
            working,
            strict_total_days_requested=working.preferences.strict_total_days,
        )
        working.updated_sections = list(dict.fromkeys(updated_sections))
        return working, "; ".join(summary_parts)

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
        reordered_visits = [existing_map[pid] for pid in requested_ids]
        norm_visits, new_sched = _recompute_day_schedule(
            day_idx,
            reordered_visits,
            working.composition.composition.days[day_idx],
            prefs.mobility,
        )
        working.composition.days[day_idx] = ReferenceDay(
            day=target_day.day, area=target_day.area, visits=norm_visits
        )
        working.composition.composition.days[day_idx] = new_sched
        working.composition.generation_receipt = build_receipt(working.composition)
        updated_sections.extend(["itinerary", "handoff"])
        summary_parts.append(f"sắp xếp lại thứ tự điểm ngày {day_no}")
        from app.modules.concierge.trip_semantics import enrich_canvas_semantics

        enrich_canvas_semantics(
            working,
            strict_total_days_requested=working.preferences.strict_total_days,
        )
        working.updated_sections = list(dict.fromkeys(updated_sections))
        return working, "; ".join(summary_parts)

    registry = ConciergeToolRegistry(knowledge, overlay=overlay)
    compose_args: dict[str, Any] = {
        "destination_id_or_cluster": prefs.destination_cluster,
        "origin": prefs.origin or "SGN",
        "start_date": prefs.start_date,
        "days": prefs.days or 3,
        "interests": prefs.interests or ["nature", "culture"],
        "budget": prefs.budget or "balanced",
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

    if prefs.transport_id and recomposed.transport_options:
        recomposed.selected_transport = _select_transport_option(
            recomposed.transport_options, recomposed.preferences
        )

    from app.modules.concierge.trip_semantics import enrich_canvas_semantics

    enrich_canvas_semantics(
        recomposed,
        strict_total_days_requested=recomposed.preferences.strict_total_days,
    )
    merged_sections = [*recomposed.updated_sections, *updated_sections]
    recomposed.updated_sections = list(dict.fromkeys(merged_sections))
    return recomposed, "; ".join(summary_parts) or "cập nhật lịch trình trong Không gian hành trình"
