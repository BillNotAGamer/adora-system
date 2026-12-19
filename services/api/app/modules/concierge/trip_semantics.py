"""V2-02C targeted semantics: overnight return clarity & modeled city coach hubs.

Preserves historical demo_planning transport fixtures and purchased snapshots intact
via a versioned presentation/analysis overlay.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from app.modules.concierge.dates import format_date_vi
from app.modules.concierge.schemas import JourneyCanvasState, TripSpanSemantics
from app.modules.demo_planning.smart_schemas import Composition

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
COACH_HUB_OVERLAY_VERSION = "adora-coach-hub-overlay-v1"

# Clearly labeled modeled city pickup/drop-off points for simulated coach routes.
# Never present airport codes/names (SGN/HAN/DAD/DLI) as verified coach terminals.
COACH_HUB_OVERLAY: dict[str, tuple[str, str]] = {
    "SGN": ("Điểm đón/trả nội đô TP. Hồ Chí Minh (mô phỏng)", "HCM-CITY"),
    "HAN": ("Điểm đón/trả nội đô Hà Nội (mô phỏng)", "HN-CITY"),
    "DAD": ("Điểm đón/trả nội đô Đà Nẵng (mô phỏng)", "DN-CITY"),
    "DLI": ("Điểm đón/trả trung tâm Đà Lạt (mô phỏng)", "DL-CITY"),
}

_HUB_ID_TO_CODE: dict[str, str] = {
    "hub:sgn": "SGN",
    "hub:han": "HAN",
    "hub:dad": "DAD",
    "hub:dli": "DLI",
}

_STRICT_DURATION_PATTERN = re.compile(
    r"\b(?:tron\s+trong|dung\s+\d+\s+ngay|toi\s+da\s+\d+\s+ngay|"
    r"khong\s+qua\s+ngay|ve\s+trong\s+ngay\s+thu|chi\s+co\s+dung\s+\d+\s+ngay|"
    r"strictly\s+\d+\s+days|total\s+trip\s+of\s+\d+\s+days)\b",
    re.IGNORECASE,
)


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower().replace("đ", "d"))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def detect_strict_duration_constraint(text: str) -> bool:
    """Return True if customer explicitly constrains total door-to-door calendar days."""
    return bool(_STRICT_DURATION_PATTERN.search(_norm(text)))


def format_transport_hub_label(
    hub_id: str,
    mode: str,
    *,
    hub_lookup: dict[str, tuple[str, str]] | None = None,
) -> tuple[str, str]:
    """Return (display_label, code_label) without showing airports as coach terminals."""
    code = _HUB_ID_TO_CODE.get(hub_id.lower())
    if code is None and hub_lookup and hub_id in hub_lookup:
        code = hub_lookup[hub_id][1]
    if mode == "coach":
        if code and code in COACH_HUB_OVERLAY:
            return COACH_HUB_OVERLAY[code]
        return ("Điểm đón/trả nội đô (mô phỏng)", "CITY-COACH")
    if hub_lookup and hub_id in hub_lookup:
        name, hub_code = hub_lookup[hub_id]
        return (f"{name} ({hub_code})", hub_code)
    return (hub_id, code or hub_id.upper())


def customer_day_area_label(area: str, day_number: int, has_visits: bool) -> str:
    """Replace raw technical `unresolved` state with natural Vietnamese explanation."""
    mapped = {
        "hanoi": "Hà Nội",
        "dalat": "Đà Lạt",
        "danang": "Đà Nẵng",
        "hoian": "Hội An",
        "danang-hoian": "Đà Nẵng – Hội An",
    }.get(area)
    if mapped:
        return mapped
    if area == "unresolved" or not has_visits:
        if day_number == 1:
            return "Ngày đến — chưa bố trí hoạt động tham quan do giới hạn thời gian di chuyển."
        return "Ngày trống — chưa bố trí hoạt động tham quan do giới hạn thời gian."
    return area


def compute_trip_span_semantics(
    composition: Composition | None,
    *,
    strict_total_days_requested: bool = False,
    duration_kind: Literal["half_day", "one_day", "multi_day"] | None = None,
    time_budget_minutes: int | None = None,
) -> TripSpanSemantics | None:
    """Compute explicit planned-vs-door-to-door calendar span and modeled coach hubs."""
    if composition is None:
        return None

    inferred_kind = duration_kind
    if inferred_kind is None:
        if (
            len(composition.days) == 1
            and (composition.days[0].free_until_minute - composition.days[0].free_from_minute)
            <= 270
        ):
            inferred_kind = "half_day"
        elif len(composition.days) == 1:
            inferred_kind = "one_day"
        else:
            inferred_kind = "multi_day"
    planned_days = 1 if inferred_kind in {"half_day", "one_day"} else int(composition.request.days)
    effective_time_budget = time_budget_minutes
    if effective_time_budget is None:
        if inferred_kind == "half_day":
            effective_time_budget = 240
        elif inferred_kind == "one_day":
            effective_time_budget = 480
    duration_label_vi = (
        "Nửa ngày"
        if inferred_kind == "half_day"
        else ("1 ngày" if inferred_kind == "one_day" else f"{planned_days} ngày")
    )
    dep_date = date.fromisoformat(composition.request.start_date)
    expected_end_date = dep_date + timedelta(days=max(0, planned_days - 1))

    hub_lookup = {hub.id: (hub.name, hub.code) for hub in composition.hubs}
    selected = composition.inbound or composition.outbound
    mode = selected.mode if selected else "local"

    inbound_origin_label = None
    inbound_dest_label = None
    outbound_origin_label = None
    outbound_dest_label = None

    if composition.inbound:
        inbound_origin_label = format_transport_hub_label(
            composition.inbound.origin_hub, mode, hub_lookup=hub_lookup
        )[0]
        inbound_dest_label = format_transport_hub_label(
            composition.inbound.destination_hub, mode, hub_lookup=hub_lookup
        )[0]
    if composition.outbound:
        outbound_origin_label = format_transport_hub_label(
            composition.outbound.origin_hub, mode, hub_lookup=hub_lookup
        )[0]
        outbound_dest_label = format_transport_hub_label(
            composition.outbound.destination_hub, mode, hub_lookup=hub_lookup
        )[0]

    has_overnight_inbound = False
    if composition.inbound:
        in_dep = datetime.fromisoformat(composition.inbound.departure).astimezone(VN_TZ)
        in_arr = datetime.fromisoformat(composition.inbound.arrival).astimezone(VN_TZ)
        has_overnight_inbound = in_arr.date() > in_dep.date()

    actual_return_date_iso: str | None = None
    actual_return_date_vi: str | None = None
    actual_return_time_vi: str | None = None
    has_overnight_return = False
    total_calendar_days = planned_days

    if composition.outbound:
        out_dep = datetime.fromisoformat(composition.outbound.departure).astimezone(VN_TZ)
        out_arr = datetime.fromisoformat(composition.outbound.arrival).astimezone(VN_TZ)
        actual_return_date_iso = out_arr.date().isoformat()
        actual_return_date_vi = format_date_vi(out_arr.date())
        actual_return_time_vi = out_arr.strftime("%H:%M")
        has_overnight_return = out_arr.date() > expected_end_date or out_arr.date() > out_dep.date()
        total_calendar_days = max(planned_days, (out_arr.date() - dep_date).days + 1)

    strict_conflict = bool(strict_total_days_requested and total_calendar_days > planned_days)

    note_parts: list[str] = []
    if has_overnight_return and actual_return_date_vi and actual_return_time_vi:
        note_parts.append(
            f"Lịch tại điểm đến là {planned_days} ngày, nhưng chuyến về chạy xuyên đêm và "
            f"trả khách lúc {actual_return_time_vi} ngày {actual_return_date_vi} "
            f"(tổng thời gian chuyến đi kéo dài {total_calendar_days} ngày theo lịch)."
        )
        if strict_conflict:
            note_parts.append(
                f"Lưu ý ràng buộc thời gian: phương án hiện tại vượt giới hạn trọn {planned_days} "
                "ngày theo lịch. Bạn có thể chuyển sang máy bay mô phỏng để về trong ngày cuối "
                "hoặc rút còn ít ngày tại điểm đến hơn."
            )
    elif has_overnight_inbound:
        note_parts.append(
            "Chặng đi dự kiến di chuyển qua đêm; ngày đầu tại điểm đến có thể ít điểm tham quan "
            "hơn do giới hạn thời gian di chuyển."
        )

    return TripSpanSemantics(
        planned_destination_days=planned_days,
        departure_date_iso=dep_date.isoformat(),
        departure_date_vi=format_date_vi(dep_date),
        planned_end_date_iso=expected_end_date.isoformat(),
        planned_end_date_vi=format_date_vi(expected_end_date),
        actual_return_date_iso=actual_return_date_iso,
        actual_return_date_vi=actual_return_date_vi,
        actual_return_time_vi=actual_return_time_vi,
        has_overnight_inbound=has_overnight_inbound,
        has_overnight_return=has_overnight_return,
        total_calendar_days=total_calendar_days,
        strict_duration_conflict=strict_conflict,
        return_semantics_note_vi=" ".join(note_parts) if note_parts else None,
        transport_hub_overlay_version=COACH_HUB_OVERLAY_VERSION if mode == "coach" else None,
        inbound_origin_label=inbound_origin_label,
        inbound_destination_label=inbound_dest_label,
        outbound_origin_label=outbound_origin_label,
        outbound_destination_label=outbound_dest_label,
        duration_kind=inferred_kind,
        duration_label_vi=duration_label_vi,
        time_budget_minutes=effective_time_budget,
    )


def enrich_canvas_semantics(
    canvas: JourneyCanvasState,
    *,
    strict_total_days_requested: bool = False,
) -> JourneyCanvasState:
    """Attach computed trip_span semantics onto JourneyCanvasState in place."""
    inner = canvas.composition.composition if canvas.composition is not None else None
    kind = canvas.preferences.duration_kind
    if inner is not None and kind is not None and (kind == "multi_day") != (len(inner.days) > 1):
        kind = None  # the stated kind belongs to an earlier version of the trip
    canvas.trip_span = compute_trip_span_semantics(
        inner,
        strict_total_days_requested=strict_total_days_requested,
        duration_kind=kind,
    )
    return canvas
