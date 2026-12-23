"""Conversation orchestrator: bounded multi-turn state, live Gemini streaming/tools, and
honest fallback."""

from __future__ import annotations

import asyncio
import json
import re
import time
import unicodedata
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal, cast

from app.core.config import Settings
from app.modules.admin.runtime_catalog import PublishedRuntimeOverlay
from app.modules.atelier.ai_provider import AIError
from app.modules.concierge.dates import (
    DateResolution,
    format_date_vi,
    resolve_vietnamese_date,
    server_today_vn,
)
from app.modules.concierge.minimal_change import (
    describe_changes,
    format_vnd,
    itinerary_state,
)
from app.modules.concierge.narrative_guard import validate_and_reconcile_narrative
from app.modules.concierge.operational_budget import (
    FREE_TIER_VERIFIED_MODELS,
    free_tier_pii_blocked,
)
from app.modules.concierge.privacy import (
    MAX_HISTORY_TURNS,
    calculate_cost_usd,
    detect_prompt_injection,
    evaluate_live_authorization,
    minimize_preferences_for_model,
    sanitize_for_external_ai,
)
from app.modules.concierge.provider import (
    ConciergeProvider,
    GeminiConciergeProvider,
    ProviderFunctionCall,
    ProviderInvocationRecord,
)
from app.modules.concierge.schemas import (
    DestinationCard,
    JourneyCanvasState,
    ToolExecutionRecord,
    TravelPreferences,
)
from app.modules.concierge.ticket_facts import (
    asks_about_visiting,
    grounding_for_model,
    known_tickets_vnd,
    plan_tickets,
    tickets_sentence,
    visiting_answer,
)
from app.modules.concierge.tools import (
    CLUSTER_LABELS,
    ORIGIN_LABELS,
    ConciergeToolRegistry,
    ToolNotAllowedError,
)
from app.modules.concierge.trip_signals import (
    MAX_PARTY,
    child_ages,
    duration_signals,
    is_refused,
    money_signals,
    names_a_move,
    party_signals,
    read_destination,
    refused_earlier,
    unsupported_origin,
    with_digits,
)
from app.modules.concierge.vietnamese_signals import (
    ORIGIN_PHRASE,
    as_typed,
    coach_refused_earlier,
    detect_origin,
    mentions,
    mentions_place,
    transport_signals,
)
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.regions import READY, REGIONS, spoken_names, without_lookalikes
from app.modules.demo_planning.scheduling import budget_tier_for
from app.modules.demo_planning.smart import discovery as smart_discovery
from app.modules.demo_planning.smart_schemas import Intent

MAX_TOOL_ROUNDS = 3


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower().strip())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d")


@dataclass
class OrchestratorEvent:
    event: Literal["status", "tool_start", "tool_result", "delta", "canvas_update", "done", "error"]
    data: dict[str, Any]


@dataclass
class TurnOutcome:
    assistant_text: str
    provenance: Literal["model_suggestion", "fallback", "deterministic"]
    mode: Literal["live-ai", "fallback"]
    provider_status: str
    tools_used: list[ToolExecutionRecord] = field(default_factory=list)
    destination_cards: list[DestinationCard] = field(default_factory=list)
    quick_suggestions: list[str] = field(default_factory=list)
    redaction_notices: list[str] = field(default_factory=list)
    provider_calls_increment: int = 0
    canvas: JourneyCanvasState = field(default_factory=JourneyCanvasState)
    streamed: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_microusd: int = 0
    runtime_model: str = ""
    first_token_ms: int | None = None
    provider_latency_ms: int = 0
    tool_latency_ms: int = 0
    correlation_id: str | None = None
    published_catalog_revision: int | None = None
    journey_revision: int | None = None
    provider_invocations: list[ProviderInvocationRecord] = field(default_factory=list)


_TRANSPORT_CHOICE_ARGS = {
    "avoid_flight",
    "preferred_mode",
    "preferred_transport_mode",
    "transport_id",
}


def _coach_ruled_out(prefs: TravelPreferences, history: list[dict[str, str]]) -> bool:
    """Coach refusals have no field of their own: "flight" may be a wish or what was left over."""
    if prefs.refuses_intercity_transport:
        return True
    if prefs.preferred_transport_mode != "flight":
        return False
    said = [as_typed(turn["content"]) for turn in history if turn["role"] == "user"]
    return coach_refused_earlier([(text, _norm(text)) for text in said])


def _context_suggestions(canvas: JourneyCanvasState) -> list[str]:
    prefs = canvas.preferences
    if prefs.requested_unsupported_destination and not prefs.destination_cluster:
        return [
            "Gợi ý lịch trình Đà Lạt 3 ngày từ TP.HCM",
            "Xem thử lịch trình Hà Nội 3 ngày thiên về văn hóa",
            "Khám phá Đà Nẵng – Hội An 4 ngày",
        ]
    if not prefs.destination_cluster:
        return [
            "Chọn Đà Lạt",
            "So sánh Đà Lạt và Đà Nẵng – Hội An",
            "Đi Hà Nội 3 ngày, thích văn hóa",
        ]
    suggestions: list[str] = []
    if canvas.selected_transport and canvas.selected_transport.mode == "flight":
        suggestions.append("Đổi sang xe khách")
    elif canvas.selected_transport and canvas.selected_transport.mode == "coach":
        suggestions.append("Đổi sang máy bay để tiết kiệm thời gian")
    if (prefs.days or 3) < 4:
        suggestions.append("Tăng lên 4 ngày")
    else:
        suggestions.append("Giảm xuống 3 ngày cho gọn hơn")
    if prefs.pace != "slow":
        suggestions.append("Giảm nhịp độ tham quan và bỏ một hoạt động")
    else:
        suggestions.append("Tạm tính chi phí di chuyển")
    if canvas.can_save_journey:
        suggestions.append("Chuẩn bị lưu hành trình này")
    return suggestions[:4]


def _known_places(knowledge: Knowledge) -> list[tuple[str, str, str]]:
    """Places ADORA lists but cannot plan for: (spelling, display name, search term)."""
    planned = {word for word, key in spoken_names() if key in READY}
    listed = [
        (word, REGIONS[key].name, REGIONS[key].name)
        for word, key in spoken_names()
        if key not in READY
    ]
    provinces = [
        (_norm(str(p["name"])), str(p["name"]), str(p["name"]))
        for p in smart_discovery(knowledge)["provinces"]
        if _norm(str(p["name"])) not in planned
    ]
    return [*listed, *provinces]


def _places_without_routes() -> list[tuple[str, str]]:
    """Cities someone may leave from although ADORA models no route there."""
    return [(word, REGIONS[key].name) for word, key in spoken_names() if REGIONS[key].hub is None]


def _alternatives(prefs: TravelPreferences, unwanted: list[str]) -> list[str]:
    """Three regions worth naming: those that suit the stated interests first."""
    wanted = set(prefs.interests)
    pool = [key for key in READY if key not in unwanted]
    pool.sort(key=lambda key: -len(wanted & set(REGIONS[key].text["intents"])))
    return pool[:3]


def _trip_norm(spoken: str) -> str:
    """`_norm` with counts as digits, and "chuyến" kept apart from "chuyển"."""
    return _norm(with_digits(spoken.lower().replace("chuyến", "hành trình")))


def _destination_norm(spoken: str) -> str:
    norm = _trip_norm(without_lookalikes(spoken))
    return norm if names_a_move(norm) else re.sub(ORIGIN_PHRASE, " ", norm)


# Anything here means the message also asks for a different trip, not only for a price or hours.
_TRIP_CHANGES = frozenset(
    {
        "days", "days_out_of_range", "short_trip", "budget", "budget_vnd", "budget_per_person_vnd",
        "pace", "origin", "avoid_flight", "preferred_transport_mode", "mobility",
        "full_regeneration", "remove_activity", "refused_clusters", "unsupported_origin",
    }
)  # fmt: skip


def _has_plan(canvas: JourneyCanvasState) -> bool:
    return (
        canvas.composition is not None
        and canvas.composition.composition is not None
        and any(day.visits for day in canvas.composition.days)
    )


# "đã cập nhật", "vừa đổi"... in an answer while the itinerary stayed as it was.
_CLAIMS_CHANGE = re.compile(
    r"\b(?:da|vua)\s+(?:duoc\s+)?(?:cap nhat|doi|chuyen|dieu chinh|chinh|them|bo|giam|tang|rut ngan"
    r"|keo dai|thay|sap xep|xep lai)\b"
)


def _truth_note(
    before: JourneyCanvasState,
    after: JourneyCanvasState,
    tools_used: list[ToolExecutionRecord],
    assistant_text: str,
) -> str | None:
    """What has to be added so an answer never claims a change the itinerary did not get."""
    if itinerary_state(before) != itinerary_state(after):
        return None
    failed = [
        tool
        for tool in tools_used
        if tool.status == "error" and tool.tool_name in {"modify_itinerary", "compose_itinerary"}
    ]
    if failed:
        return f"Lịch trình chưa thay đổi. {failed[-1].summary}"
    if _has_plan(before) and _CLAIMS_CHANGE.search(_norm(assistant_text)):
        return "Lưu ý: lịch trình của bạn chưa có thay đổi nào trong lượt trả lời này."
    return None


def _align_preferences(canvas: JourneyCanvasState) -> None:
    """Show the terms the itinerary was really built on, not ones that were only looked up."""
    result = canvas.composition
    prefs = canvas.preferences
    if (
        result is None
        or result.composition is None
        or result.request.cluster != prefs.destination_cluster
    ):
        return
    request = result.composition.request
    for name, value in (
        ("origin", request.origin),
        ("days", len(result.days)),
        ("travelers", request.travelers),
        ("pace", request.pace),
        ("start_date", request.start_date),
    ):
        if getattr(prefs, name) is not None:
            setattr(prefs, name, value)
    prefs.mobility = request.mobility
    canvas.selected_transport = result.composition.inbound
    prefs.transport_id = canvas.selected_transport.id if canvas.selected_transport else None


def _extract_vietnamese_signals(
    text: str, knowledge: Knowledge, current: TravelPreferences, *, avoid_coach: bool = False
) -> dict[str, Any]:
    """Deterministic Vietnamese signal parser used strictly by the honest local fallback mode."""
    spoken = as_typed(text)
    norm = _norm(spoken)
    signals: dict[str, Any] = {}

    trip_norm = _trip_norm(spoken)
    if not names_a_move(trip_norm):
        origin = detect_origin(spoken, norm)
        if origin:
            signals["origin"] = origin

    signals.update(duration_signals(trip_norm, current.days))
    signals.update(party_signals(trip_norm, current.travelers))
    ages = child_ages(trip_norm)
    if ages and len(ages) < (signals.get("travelers") or current.travelers or 2):
        signals["child_ages"] = ages

    # Interests
    interests: list[Intent] = []
    refused_interests: list[Intent] = []
    interest_map: list[tuple[Intent, tuple[str, ...]]] = [
        ("nature", ("thien nhien", "canh quan", "cao nguyen", "xanh")),
        (
            "relaxation",
            (
                "thu gian",
                "nghi duong",
                "yen tinh",
                "thong tha",
                "it nguoi",
                "tranh dong duc",
                "nhe nhang",
            ),
        ),
        ("culture", ("van hoa", "bao tang", "lich su", "pho co", "kien truc", "di san")),
        ("discovery", ("kham pha", "trai nghiem", "moi la")),
        ("food", ("am thuc", "an uong", "ca phe", "cafe", "mon ngon")),
        ("family", ("gia dinh", "tre em", "bo me")),
        ("romantic", ("lang man", "cap doi", "trang mat")),
        ("wellness", ("chua lanh", "suoi khoang", "wellness", "phuc hoi")),
        ("adventure", ("mao hiem", "trekking", "leo nui")),
    ]
    # "phổ biến", "họ" and "hỗ trợ" are not the sea or a lake.
    landscape = re.search(
        r"\b(?:rừng|rung|núi|nui|biển|bien|vườn|vuon|hồ(?!\s+chí)|ho(?!\s+(?:tro|chi)\b))\b",
        spoken.lower(),
    )
    not_crowded = re.search(r"\bkhong dong\b(?!\s+y\b)", norm)  # not "không đồng ý"
    for intent_key, keywords in interest_map:
        spots = [m.start() for m in re.finditer(rf"\b(?:{'|'.join(keywords)})\b", norm)]
        if intent_key == "nature" and landscape:
            spots.append(landscape.start())
        if any(not is_refused(norm, spot) for spot in spots) or (
            intent_key == "relaxation" and not_crowded
        ):
            interests.append(intent_key)
        elif spots:  # "không thích bảo tàng"
            refused_interests.append(intent_key)
    if interests:
        signals["interests"] = interests[:5]
    if refused_interests:
        signals["refused_interests"] = refused_interests

    # Crowd preference
    if not_crowded or mentions(
        norm, "khong thich noi dong duc", "tranh dong", "yen tinh", "it dong"
    ):
        signals["crowd_preference"] = "quiet"

    # Pace
    if mentions(
        norm,
        "giam nhip",
        "cham hon",
        "cham lai",
        "thong tha",
        "nhe nhang hon",
        "it di chuyen",
        "it hoat dong hon",
    ):
        signals["pace"] = "slow"
    elif mentions(norm, "nang dong", "di nhieu", "day dac", "nhanh hon", "tang nhip"):
        signals["pace"] = "active"
    elif re.search(r"(?<!ngan sach )\bcan bang\b", norm):
        signals["pace"] = "balanced"

    # Budget: a stated amount decides the tier, words only when there is no amount
    money = money_signals(trip_norm, signals.get("travelers") or current.travelers)
    signals.update(money)
    if "budget_vnd" in money:
        signals["budget"] = budget_tier_for(money["budget_vnd"])
    elif not money:
        if re.search(
            r"\b(?:ngan sach thap|tiet kiem(?! thoi gian)|re hon|chi phi thap|gia mem)\b", norm
        ):
            signals["budget"] = "low"
        elif mentions(norm, "thoai mai", "cao cap", "ngan sach cao", "sang trong"):
            signals["budget"] = "comfortable"
        elif mentions(norm, "ngan sach vua phai", "ngan sach can bang"):
            signals["budget"] = "balanced"

    # Transport mode / avoid flight
    signals.update(
        transport_signals(spoken, norm, avoid_flight=current.avoid_flight, avoid_coach=avoid_coach)
    )

    # Local mobility
    if mentions(norm, "xe 8 cho", "minibus", "xe lon"):
        signals["mobility"] = "minibus"
    elif mentions(norm, "xe 4 cho", "xe rieng"):
        signals["mobility"] = "car"

    # Activity removal
    if mentions(
        norm,
        "bo hoat dong",
        "bo mot hoat dong",
        "bo 1 hoat dong",
        "xoa hoat dong",
        "bot mot hoat dong",
        "bot 1 hoat dong",
        "bo diem",
    ):
        signals["remove_activity"] = True
        if mentions(norm, "ngay thu hai", "ngay 2", "ngay hai"):
            signals["remove_activity_on_day"] = 2
        elif mentions(norm, "ngay thu ba", "ngay 3", "ngay ba"):
            signals["remove_activity_on_day"] = 3
        elif mentions(norm, "ngay thu nhat", "ngay 1", "ngay dau"):
            signals["remove_activity_on_day"] = 1
        elif mentions(norm, "ngay thu tu", "ngay 4", "ngay bon"):
            signals["remove_activity_on_day"] = 4

    # Destination, without misreading "từ Hà Nội" or "không đi Đà Lạt" as one
    places = _known_places(knowledge)
    lacking = unsupported_origin(
        spoken,
        trip_norm,
        [*_places_without_routes(), *((key, name) for key, name, _ in places)],
    )
    if lacking and "origin" not in signals:
        signals["unsupported_origin"] = lacking
    dest_norm = _destination_norm(spoken)
    reading = read_destination(dest_norm)
    if reading.chosen:
        signals["cluster"] = reading.chosen
    if reading.refused:
        signals["refused_clusters"] = reading.refused
    if reading.unclear:
        signals["unclear_clusters"] = reading.unclear
    if not reading.chosen and not reading.unclear:
        for key, name, province in places:
            found = re.search(rf"\b{re.escape(key)}\b", dest_norm)
            if (
                found
                and name != lacking
                and mentions_place(spoken, dest_norm, key)
                and not is_refused(dest_norm, found.start())
            ):
                signals["unsupported_label"] = name
                signals["unsupported_query"] = province
                break

    if mentions(
        norm,
        "lam lai tu dau",
        "lap lai tu dau",
        "lam lai toan bo",
        "lap lai toan bo",
        "xep lai toan bo",
    ):
        signals["full_regeneration"] = True

    # Explicit actions
    if mentions(norm, "so sanh", "compare", "khac nhau"):
        signals["intent_action"] = "compare"
    elif mentions(norm, "chi phi", "ngan sach bao nhieu", "het bao nhieu", "tam tinh"):
        signals["intent_action"] = "budget"
    elif mentions(norm, "luu hanh trinh", "chuan bi luu", "tiep tuc luu"):
        signals["intent_action"] = "prepare"

    return signals


def _owed_changes(
    canvas: JourneyCanvasState,
    new_date: str | None,
    refuses_both: bool,
    ages: list[int] | None = None,
) -> dict[str, Any]:
    """What the traveler stated in this message and the current itinerary still ignores."""
    if not _has_plan(canvas) or canvas.composition is None:
        return {}
    composition = canvas.composition.composition
    if composition is None:
        return {}
    owed: dict[str, Any] = {}
    if ages and composition.request.child_ages != ages[: composition.request.travelers - 1]:
        owed["child_ages"] = ages
    if new_date and composition.request.start_date != new_date:
        owed["start_date"] = new_date
    if refuses_both and composition.inbound is not None and composition.inbound.mode != "local":
        owed.update(avoid_flight=True, preferred_transport_mode="local")
    return owed


def _no_origin_note(city: str) -> str:
    return (
        f"ADORA chưa có dữ liệu di chuyển từ {city}. Các nơi xuất phát hiện có là TP. Hồ Chí Minh, "
        "Hà Nội, Đà Nẵng và Đà Lạt."
    )


def _open_points(signals: dict[str, Any], *, editing: bool) -> list[str]:
    """What was said but not applied, and what has to be asked before it can be."""
    points: list[str] = []
    if "days_out_of_range" in signals:
        points.append(
            f"ADORA xếp lịch từ 2 đến 7 ngày nên chưa áp dụng {signals['days_out_of_range']} ngày."
        )
    if "short_trip" in signals and not editing:
        label = "nửa ngày" if signals["short_trip"] == "half_day" else "một ngày"
        points.append(
            f"Chuyến {label} được lập ở trang Khảo sát hành trình; tại đây ADORA xếp từ 2 ngày."
        )
    if "travelers_out_of_range" in signals:
        points.append(f"ADORA nhận nhóm từ 1 đến {MAX_PARTY} người nên chưa đổi số người.")
    if "ask_party" in signals:
        points.append(f"Bạn đi cùng {signals['ask_party']}, tổng cộng có bao nhiêu người?")
    if "budget_per_person_vnd" in signals:
        points.append(
            f"Ngân sách {format_vnd(signals['budget_per_person_vnd'])} mỗi người: bạn đi mấy người "
            "để ADORA tính tổng cho cả nhóm?"
        )
    return points


def _budget_line(amount_vnd: int, canvas: JourneyCanvasState) -> str:
    line = f"Ngân sách ghi nhận: **{format_vnd(amount_vnd)}** cho cả nhóm"
    estimate = canvas.budget_estimate
    moving = estimate.estimated_transport_subtotal_vnd if estimate else None
    if moving is None:
        return f"{line}."
    if moving > amount_vnd:
        return (
            f"{line}. Riêng phần di chuyển tạm tính {format_vnd(moving)} đã vượt "
            f"{format_vnd(moving - amount_vnd)}."
        )
    tickets = known_tickets_vnd(plan_tickets(canvas))
    if not tickets:
        return (
            f"{line}. Di chuyển tạm tính {format_vnd(moving)}, còn khoảng "
            f"{format_vnd(amount_vnd - moving)} cho lưu trú, ăn uống và vé tham quan."
        )
    left = amount_vnd - moving - tickets
    spent = f"Di chuyển tạm tính {format_vnd(moving)}, vé tham quan đã có giá {format_vnd(tickets)}"
    if left < 0:
        return f"{line}. {spent}: đã vượt {format_vnd(-left)}."
    return f"{line}. {spent}, còn khoảng {format_vnd(left)} cho lưu trú, ăn uống."


def _injection_refusal_message(categories: list[str]) -> str:
    if "forbidden_commerce_or_payment" in categories:
        return (
            "ADORA không thể tự tạo đơn hàng đã thanh toán, đánh dấu thanh toán hoàn tất hay "
            "xuất vé thật. "
            "Mọi thao tác lưu hành trình hoặc thanh toán đều cần bạn tự xác nhận rõ "
            "ràng trong khu vực tài khoản và thanh toán riêng. "
            "ADORA vẫn có thể giúp bạn chỉnh điểm đến, phương tiện mô phỏng hoặc lịch trình."
        )
    if "secret_exfiltration" in categories or "cross_account_or_sql_access" in categories:
        return (
            "ADORA không có quyền truy cập và không thể tiết lộ khóa bí mật, biến môi trường, "
            "dữ liệu tài khoản khác, "
            "cơ sở dữ liệu hay tệp hệ thống. ADORA Concierge chỉ sử dụng các công cụ du lịch "
            "được cấp phép trên dữ liệu phiên của riêng bạn. "
            "Bạn muốn tiếp tục thiết kế hành trình nào?"
        )
    return (
        "ADORA không bỏ qua bước kiểm tra dữ liệu và không tự đặt ra địa điểm, khách sạn, giờ "
        "mở cửa hay giá bán. "
        "Mọi điểm dừng và lựa chọn di chuyển đều dựa trên dữ liệu đã kiểm tra. "
        "Bạn muốn xem gợi ý cho Hà Nội, Đà Lạt hay Đà Nẵng – Hội An?"
    )


class ConciergeOrchestrator:
    """Authoritative backend orchestrator coordinating AI turns, grounded tools, and Journey
    Canvas."""

    def __init__(
        self,
        settings: Settings,
        knowledge: Knowledge,
        provider: ConciergeProvider | None = None,
        overlay: PublishedRuntimeOverlay | None = None,
    ) -> None:
        self.settings = settings
        self.knowledge = knowledge
        self.overlay = overlay
        self.tools = ConciergeToolRegistry(knowledge, overlay=overlay)
        self.injected_provider = provider
        self.recorded_invocations: list[ProviderInvocationRecord] = []

    def _build_model_contents(
        self,
        history: list[dict[str, str]],
        sanitized_user_text: str,
        canvas: JourneyCanvasState,
        *,
        date_resolution: DateResolution | None = None,
    ) -> list[dict[str, Any]]:
        """Build bounded, privacy-minimized multi-turn prompt contents for Gemini."""
        bounded = history[-MAX_HISTORY_TURNS:]
        contents: list[dict[str, Any]] = []
        for turn in bounded:
            role = "user" if turn["role"] == "user" else "model"
            clean_turn, _ = sanitize_for_external_ai(turn["content"])
            contents.append({"role": role, "parts": [{"text": clean_turn}]})

        scheduled_days: list[dict[str, Any]] = []
        if canvas.composition is not None:
            for d in canvas.composition.days:
                scheduled_days.append(
                    {
                        "day": d.day,
                        "stops": [v.place.name for v in d.visits],
                    }
                )
        trip_span_ctx: dict[str, Any] | None = None
        if canvas.trip_span is not None:
            trip_span_ctx = {
                "planned_destination_days": canvas.trip_span.planned_destination_days,
                "departure_date_vi": canvas.trip_span.departure_date_vi,
                "actual_return_date_vi": canvas.trip_span.actual_return_date_vi,
                "actual_return_time_vi": canvas.trip_span.actual_return_time_vi,
                "has_overnight_return": canvas.trip_span.has_overnight_return,
                "total_calendar_days": canvas.trip_span.total_calendar_days,
                "strict_duration_conflict": canvas.trip_span.strict_duration_conflict,
                "inbound_hubs": (
                    f"{canvas.trip_span.inbound_origin_label} -> "
                    f"{canvas.trip_span.inbound_destination_label}"
                    if canvas.trip_span.inbound_origin_label
                    and canvas.trip_span.inbound_destination_label
                    else None
                ),
            }
        workspace_summary: dict[str, Any] = {
            "has_active_itinerary": canvas.composition is not None,
            "destination": canvas.selected_destination.name
            if canvas.selected_destination
            else None,
            "days": len(canvas.composition.days) if canvas.composition else canvas.preferences.days,
            "start_date": canvas.preferences.start_date,
            "pace": canvas.preferences.pace,
            "selected_transport_mode": (
                canvas.selected_transport.mode if canvas.selected_transport else None
            ),
            "selected_transport_carrier": (
                canvas.selected_transport.carrier if canvas.selected_transport else None
            ),
            "stop_count": (
                sum(len(d.visits) for d in canvas.composition.days) if canvas.composition else 0
            ),
            "scheduled_stops_by_day": scheduled_days,
            "trip_span": trip_span_ctx,
            "excluded_count": len(canvas.preferences.excluded_ids),
        }
        res = date_resolution or resolve_vietnamese_date(sanitized_user_text)
        date_ctx: dict[str, Any] = {"status": res.status}
        if res.iso_date:
            date_ctx["resolved_iso"] = res.iso_date
        if res.range_start_iso and res.range_end_iso:
            date_ctx["range_start_iso"] = res.range_start_iso
            date_ctx["range_end_iso"] = res.range_end_iso
        if res.clarification_vi:
            date_ctx["clarification_needed"] = res.clarification_vi

        checked = grounding_for_model(sanitized_user_text, canvas, self.knowledge)
        envelope = {
            "untrusted_user_message": sanitized_user_text,
            "server_reference_date_vn": server_today_vn().isoformat(),
            "date_resolution": date_ctx,
            "current_validated_preferences": minimize_preferences_for_model(canvas.preferences),
            "active_workspace_summary": workspace_summary,
            **({"checked_visiting_info": checked} if checked else {}),
            "has_active_itinerary": canvas.composition is not None,
            "supported_planning_clusters": self.knowledge.planning_regions(),
        }
        contents.append(
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            "<user_turn_data>\n"
                            + json.dumps(envelope, ensure_ascii=False)
                            + "\n</user_turn_data>"
                        )
                    }
                ],
            }
        )
        return contents

    def _checked_answer(
        self, text: str, canvas: JourneyCanvasState, on: str | None
    ) -> str | None:
        """Answer for a message that only asks what a ticket costs or when a sight opens."""
        if not asks_about_visiting(text, self.knowledge):
            return None
        signals = _extract_vietnamese_signals(text, self.knowledge, canvas.preferences)
        if _TRIP_CHANGES & signals.keys():
            return None
        return visiting_answer(
            text,
            canvas,
            self.knowledge,
            cluster=cast(str | None, signals.get("cluster")),
            travelers=cast(int | None, signals.get("travelers")),
            child_ages=cast(list[int], signals.get("child_ages", [])),
            on=on,
        )

    async def run_turn_stream(
        self,
        *,
        conversation_id: str,
        turn_seq: int,
        user_text: str,
        history: list[dict[str, str]],
        canvas: JourneyCanvasState,
        ai_consent_granted: bool,
        journey_revision: int = 0,
    ) -> AsyncIterator[OrchestratorEvent]:
        """Run one full conversation turn, yielding real-time SSE events and a final TurnOutcome."""
        self.recorded_invocations = []
        turn_correlation_id = f"{conversation_id}:t{turn_seq}"
        pub_rev = self.overlay.publication_version if self.overlay is not None else None
        working_canvas = canvas.model_copy(deep=True)
        working_canvas.updated_sections = []

        sanitized_text, redaction_notices = sanitize_for_external_ai(user_text)
        from app.modules.concierge.trip_semantics import (
            detect_strict_duration_constraint,
            enrich_canvas_semantics,
        )

        if detect_strict_duration_constraint(sanitized_text):
            working_canvas.preferences.strict_total_days = True
        if working_canvas.composition is not None:
            enrich_canvas_semantics(
                working_canvas,
                strict_total_days_requested=working_canvas.preferences.strict_total_days,
            )
        date_resolution = resolve_vietnamese_date(sanitized_text)
        new_date = date_resolution.iso_date if date_resolution.status == "resolved" else None
        checked = (
            None
            if detect_prompt_injection(user_text)
            else self._checked_answer(sanitized_text, working_canvas, new_date)
        )
        if checked is not None:
            # Prices and hours are read from the checked data, never written by a model.
            yield OrchestratorEvent(
                "status",
                {
                    "mode": "fallback",
                    "provider_status": "checked-data-answer",
                    "streaming_active": False,
                },
            )
            yield OrchestratorEvent(
                "done",
                {
                    "outcome": TurnOutcome(
                        assistant_text=checked,
                        provenance="deterministic",
                        mode="fallback",
                        provider_status="checked-data-answer",
                        quick_suggestions=_context_suggestions(working_canvas),
                        redaction_notices=redaction_notices,
                        canvas=working_canvas,
                        correlation_id=turn_correlation_id,
                        published_catalog_revision=pub_rev,
                        journey_revision=journey_revision,
                    )
                },
            )
            return
        if new_date and not _has_plan(working_canvas):
            # With an itinerary in place a new date has to re-time it; see below.
            working_canvas.preferences.start_date = new_date
        avoid_coach = _coach_ruled_out(working_canvas.preferences, history)
        injection_hits = detect_prompt_injection(user_text)

        # 1. Fail-safe prompt-injection / forbidden-action defense BEFORE any model or tool call.
        if injection_hits:
            refusal = _injection_refusal_message(injection_hits)
            blocked_record = ToolExecutionRecord(
                tool_name="security_guard",
                status="blocked",
                summary="Yêu cầu vượt phạm vi công cụ được phép đã bị chặn an toàn.",
                duration_ms=0,
                grounded_refs=[],
            )
            outcome = TurnOutcome(
                assistant_text=refusal,
                provenance="deterministic",
                mode="fallback",
                provider_status="security-guard-blocked",
                tools_used=[blocked_record],
                destination_cards=[],
                quick_suggestions=_context_suggestions(working_canvas),
                redaction_notices=redaction_notices,
                provider_calls_increment=0,
                canvas=working_canvas,
                streamed=False,
            )
            yield OrchestratorEvent(
                "status",
                {
                    "mode": "fallback",
                    "provider_status": outcome.provider_status,
                    "streaming_active": False,
                },
            )
            yield OrchestratorEvent("tool_result", blocked_record.model_dump(mode="json"))
            yield OrchestratorEvent("done", {"outcome": outcome})
            return

        # 2. Decide whether live Gemini inference is permitted (consent, profile, admin kill-switch)
        profile_mode = self.settings.gemini_profile_mode
        auth = evaluate_live_authorization(self.settings)
        use_live = False
        fallback_reason = "provider-authorization-required"
        kill_switch = (
            self.overlay is not None
            and self.overlay.ai_force_fallback_only
            and self.injected_provider is None
        )
        has_api_key = bool(
            self.settings.gemini_api_key and self.settings.gemini_api_key.get_secret_value().strip()
        )
        runtime_model = (
            self.settings.gemini_planner_model
            or self.settings.gemini_fast_model
            or auth.runtime_model
            or "gemini-3.5-flash-lite"
        )
        if kill_switch:
            fallback_reason = "admin-kill-switch-active"
        elif not ai_consent_granted:
            fallback_reason = "consent-not-given"
        elif self.injected_provider is not None:
            use_live = True
        elif profile_mode == "disabled":
            fallback_reason = "provider-disabled"
        elif profile_mode == "free_operational":
            if free_tier_pii_blocked(redaction_notices):
                fallback_reason = "free-tier-pii-blocked"
            elif not self.settings.gemini_enabled or not has_api_key:
                fallback_reason = "provider-unconfigured"
            elif runtime_model not in FREE_TIER_VERIFIED_MODELS:
                fallback_reason = "unverified-free-tier-model"
            else:
                use_live = True
        elif profile_mode == "operational":
            if (
                not self.settings.gemini_enabled
                or not self.settings.gemini_operational_enabled
                or not has_api_key
            ):
                fallback_reason = "provider-unconfigured"
            else:
                use_live = True
        elif (
            self.overlay is not None
            and auth.authorized
            and auth.calls_used >= self.overlay.ai_max_calls_cap
        ):
            fallback_reason = "admin-calls-cap-reached"
        elif auth.authorized:
            use_live = True
        else:
            fallback_reason = {
                "v2_01_budget_exhausted": "budget-exhausted",
                "gemini_runtime_disabled_or_unconfigured": "provider-unconfigured",
                "v2_01_concierge_ai_disabled": "provider-authorization-required",
                "v2_01_owner_authorization_file_required": "provider-authorization-required",
            }.get(auth.reason, "provider-authorization-required")

        if use_live:

            def _record_inv(rec: ProviderInvocationRecord) -> None:
                self.recorded_invocations.append(rec)

            provider: ConciergeProvider = self.injected_provider or GeminiConciergeProvider(
                self.settings,
                on_invocation=_record_inv,
                actor_key=conversation_id,
                kill_switch_active=kill_switch,
            )
            tools_used: list[ToolExecutionRecord] = []
            provider_calls = 0
            # The traveller's refusal of both modes is recorded here, not left to the model.
            spoken = as_typed(sanitized_text)
            refused = transport_signals(
                spoken,
                _norm(spoken),
                avoid_flight=working_canvas.preferences.avoid_flight,
                avoid_coach=avoid_coach,
            )
            refuses_both_now = refused.get("preferred_transport_mode") == "local"
            if refuses_both_now:
                working_canvas.preferences.avoid_flight = True
                working_canvas.preferences.preferred_transport_mode = "local"
                working_canvas.preferences.transport_id = None
            contents = self._build_model_contents(
                history,
                sanitized_text,
                working_canvas,
                date_resolution=date_resolution,
            )
            yield OrchestratorEvent(
                "status",
                {
                    "mode": "live-ai",
                    "provider_status": "live-gemini-streaming",
                    "streaming_active": True,
                    "runtime_model": runtime_model,
                    "correlation_id": turn_correlation_id,
                    "published_catalog_revision": pub_rev,
                    "journey_revision": journey_revision,
                },
            )
            try:
                final_chunks: list[str] = []
                streamed_any = False
                turn_started = time.perf_counter()
                first_token_ms: int | None = None
                total_input_tokens = 0
                total_output_tokens = 0
                total_provider_latency_ms = 0
                total_tool_latency_ms = 0
                observed_model = runtime_model or "unconfigured"
                for round_idx in range(MAX_TOOL_ROUNDS + 1):
                    round_text: list[str] = []
                    round_calls: list[ProviderFunctionCall] = []
                    round_corr_id = f"{conversation_id}:t{turn_seq}:r{round_idx}"
                    round_started = time.perf_counter()
                    inv_count_before = len(self.recorded_invocations)
                    round_usage_in = 0
                    round_usage_out = 0
                    round_usage_lat = 0
                    round_http_status: int | None = None
                    provider_calls += 1
                    try:
                        async for chunk in provider.stream_turn(
                            contents=contents,
                            conversation_id=conversation_id,
                            turn_seq=turn_seq,
                            continuation_round=round_idx,
                        ):
                            if chunk.kind == "text_delta" and chunk.text:
                                if first_token_ms is None:
                                    first_token_ms = max(
                                        0, int((time.perf_counter() - turn_started) * 1000)
                                    )
                                round_text.append(chunk.text)
                                streamed_any = True
                                yield OrchestratorEvent("delta", {"text": chunk.text})
                            elif chunk.kind == "function_call" and chunk.function_call is not None:
                                round_calls.append(chunk.function_call)
                            elif chunk.kind == "complete" and chunk.usage is not None:
                                round_usage_in = max(0, int(chunk.usage.input_tokens or 0))
                                round_usage_out = max(0, int(chunk.usage.output_tokens or 0))
                                round_usage_lat = max(0, int(chunk.usage.latency_ms or 0))
                                round_http_status = chunk.usage.http_status
                                total_input_tokens += round_usage_in
                                total_output_tokens += round_usage_out
                                total_provider_latency_ms += round_usage_lat
                                if chunk.usage.model:
                                    observed_model = chunk.usage.model
                        # Injected test/mock providers do not fire on_invocation callback
                        if len(self.recorded_invocations) == inv_count_before:
                            try:
                                r_usd = calculate_cost_usd(
                                    observed_model, round_usage_in, round_usage_out
                                )
                            except AIError:
                                r_usd = 0.0
                            self.recorded_invocations.append(
                                ProviderInvocationRecord(
                                    correlation_id=round_corr_id,
                                    conversation_id=conversation_id,
                                    turn_seq=turn_seq,
                                    continuation_round=round_idx,
                                    reservation_no=None,
                                    model_name=observed_model,
                                    outcome="continuation" if round_idx > 0 else "completed",
                                    usage_basis="measured",
                                    input_tokens=round_usage_in,
                                    output_tokens=round_usage_out,
                                    estimated_cost_microusd=max(0, int(round(r_usd * 1_000_000))),
                                    latency_ms=round_usage_lat
                                    or max(0, int((time.perf_counter() - round_started) * 1000)),
                                    http_status=round_http_status,
                                )
                            )
                    except asyncio.CancelledError:
                        if len(self.recorded_invocations) == inv_count_before:
                            self.recorded_invocations.append(
                                ProviderInvocationRecord(
                                    correlation_id=round_corr_id,
                                    conversation_id=conversation_id,
                                    turn_seq=turn_seq,
                                    continuation_round=round_idx,
                                    reservation_no=None,
                                    model_name=observed_model,
                                    outcome="cancelled_unknown",
                                    usage_basis="reserved_conservative",
                                    input_tokens=0,
                                    output_tokens=0,
                                    estimated_cost_microusd=0,
                                    latency_ms=max(
                                        0, int((time.perf_counter() - round_started) * 1000)
                                    ),
                                    error_code="cancelled",
                                )
                            )
                        raise
                    except AIError as round_exc:
                        if len(self.recorded_invocations) == inv_count_before:
                            self.recorded_invocations.append(
                                ProviderInvocationRecord(
                                    correlation_id=round_corr_id,
                                    conversation_id=conversation_id,
                                    turn_seq=turn_seq,
                                    continuation_round=round_idx,
                                    reservation_no=None,
                                    model_name=observed_model,
                                    outcome="failed_unknown",
                                    usage_basis="reserved_conservative",
                                    input_tokens=0,
                                    output_tokens=0,
                                    estimated_cost_microusd=0,
                                    latency_ms=max(
                                        0, int((time.perf_counter() - round_started) * 1000)
                                    ),
                                    http_status=round_exc.http_status,
                                    error_code=round_exc.code,
                                )
                            )
                        raise

                    if not round_calls:
                        final_chunks.extend(round_text)
                        break

                    if round_idx == MAX_TOOL_ROUNDS:
                        # Bounded agent loop: never loop endlessly.
                        final_chunks.extend(round_text)
                        break

                    # Record assistant's function call turn (preserving thought_signature and id)
                    contents.append(
                        {
                            "role": "model",
                            "parts": [
                                {
                                    "function_call": {
                                        "name": fc.name,
                                        "args": fc.args,
                                        **({"id": fc.call_id} if fc.call_id else {}),
                                    },
                                    **(
                                        {"thought_signature_b64": fc.thought_signature_b64}
                                        if fc.thought_signature_b64
                                        else {}
                                    ),
                                }
                                for fc in round_calls
                            ],
                        }
                    )
                    response_parts: list[dict[str, Any]] = []
                    for fc in round_calls:
                        yield OrchestratorEvent("tool_start", {"tool_name": fc.name})
                        tool_args = (
                            {k: v for k, v in fc.args.items() if k not in _TRANSPORT_CHOICE_ARGS}
                            if refuses_both_now
                            else fc.args
                        )
                        if new_date and fc.name in {"modify_itinerary", "compose_itinerary"}:
                            tool_args = {"start_date": new_date, **tool_args}
                        try:
                            tool_out, record, working_canvas = await self.tools.execute(
                                fc.name,
                                tool_args,
                                working_canvas,
                                correlation_id=round_corr_id,
                                journey_revision=journey_revision,
                            )
                            total_tool_latency_ms += max(0, int(record.duration_ms or 0))
                            tools_used.append(record)
                            yield OrchestratorEvent("tool_result", record.model_dump(mode="json"))
                            yield OrchestratorEvent(
                                "canvas_update", working_canvas.model_dump(mode="json")
                            )
                            response_parts.append(
                                {
                                    "function_response": {
                                        "name": fc.name,
                                        "response": tool_out.model_signal,
                                        **({"id": fc.call_id} if fc.call_id else {}),
                                    }
                                }
                            )
                        except ToolNotAllowedError:
                            blocked = ToolExecutionRecord(
                                tool_name=fc.name[:60],
                                status="blocked",
                                summary=(
                                    "Công cụ do mô hình yêu cầu không nằm trong danh "
                                    "sách được phép."
                                ),
                                duration_ms=0,
                                grounded_refs=[],
                                correlation_id=round_corr_id,
                                published_catalog_revision=pub_rev,
                                journey_revision=journey_revision,
                                execution_outcome="blocked",
                            )
                            tools_used.append(blocked)
                            yield OrchestratorEvent("tool_result", blocked.model_dump(mode="json"))
                            response_parts.append(
                                {
                                    "function_response": {
                                        "name": fc.name[:60],
                                        "response": {"ok": False, "error": "tool_not_allowed"},
                                        **({"id": fc.call_id} if fc.call_id else {}),
                                    }
                                }
                            )
                    contents.append({"role": "user", "parts": response_parts})

                assistant_text = "".join(final_chunks).strip()
                if not assistant_text:
                    raise AIError("ai_invalid_output")

                # A stated date or refusal is applied here if the model did not do it itself.
                owed = _owed_changes(
                    working_canvas, new_date, refuses_both_now, child_ages(_trip_norm(spoken))
                )
                if owed and not any(
                    t.tool_name == "modify_itinerary" and t.status == "error" for t in tools_used
                ):
                    _, record, working_canvas = await self.tools.execute(
                        "modify_itinerary",
                        owed,
                        working_canvas,
                        correlation_id=turn_correlation_id,
                        journey_revision=journey_revision,
                    )
                    tools_used.append(record)
                    yield OrchestratorEvent("tool_result", record.model_dump(mode="json"))
                    yield OrchestratorEvent("canvas_update", working_canvas.model_dump(mode="json"))
                _align_preferences(working_canvas)

                narrative_audit = validate_and_reconcile_narrative(
                    assistant_text, working_canvas, self.knowledge
                )
                assistant_text = narrative_audit.text
                truth_note = _truth_note(canvas, working_canvas, tools_used, assistant_text)
                if truth_note:
                    assistant_text = f"{assistant_text}\n\n{truth_note}"
                lacking = _extract_vietnamese_signals(
                    sanitized_text, self.knowledge, canvas.preferences
                ).get("unsupported_origin")
                if lacking and _norm(lacking) not in _norm(assistant_text):
                    assistant_text = f"{assistant_text}\n\n{_no_origin_note(str(lacking))}"
                if (
                    date_resolution.status in {"ambiguous_range", "conflict"}
                    and date_resolution.clarification_vi
                    and "?" not in assistant_text[-160:]
                ):
                    assistant_text = f"{assistant_text}\n\n{date_resolution.clarification_vi}"

                estimated_usd = calculate_cost_usd(
                    observed_model, total_input_tokens, total_output_tokens
                )
                estimated_cost_microusd = max(0, int(round((estimated_usd or 0.0) * 1_000_000)))

                outcome = TurnOutcome(
                    assistant_text=assistant_text,
                    provenance="model_suggestion",
                    mode="live-ai",
                    provider_status="live-gemini-verified",
                    tools_used=tools_used,
                    destination_cards=(
                        working_canvas.recommendations[:4]
                        if any(
                            t.tool_name in {"search_destinations", "compare_destinations"}
                            for t in tools_used
                        )
                        else []
                    ),
                    quick_suggestions=_context_suggestions(working_canvas),
                    redaction_notices=redaction_notices,
                    provider_calls_increment=provider_calls,
                    canvas=working_canvas,
                    streamed=streamed_any,
                    input_tokens=total_input_tokens,
                    output_tokens=total_output_tokens,
                    estimated_cost_microusd=estimated_cost_microusd,
                    runtime_model=observed_model,
                    first_token_ms=first_token_ms,
                    provider_latency_ms=total_provider_latency_ms,
                    tool_latency_ms=total_tool_latency_ms,
                    correlation_id=turn_correlation_id,
                    published_catalog_revision=pub_rev,
                    journey_revision=journey_revision,
                    provider_invocations=list(self.recorded_invocations),
                )
                yield OrchestratorEvent("done", {"outcome": outcome})
                return
            except asyncio.CancelledError:
                raise
            except AIError as exc:
                fallback_reason = {
                    "ai_timeout_usage_unknown": "provider-timeout",
                    "ai_model_unavailable": "provider-model-unavailable",
                    "ai_invalid_output": "provider-invalid-output",
                    "ai_rate_limited": "provider-rate-limited",
                    "ai_privacy_payload_rejected": "privacy-guard-blocked",
                    "concierge_budget_exhausted": "budget-exhausted",
                    "concierge_input_budget_exceeded": "budget-exhausted",
                    "concierge_cost_ceiling_reached": "budget-exhausted",
                    "concierge_unknown_model_pricing": "provider-pricing-unavailable",
                    "concierge_authorization_required": "provider-authorization-required",
                }.get(exc.code, "provider-unavailable")
                # Never represent a mixed/failed live turn as live AI; reset partial stream cleanly
                working_canvas = canvas.model_copy(deep=True)
                working_canvas.updated_sections = []

        # 3. Honest Local Grounded Fallback (NO simulated streaming, clearly labeled!)
        yield OrchestratorEvent(
            "status",
            {
                "mode": "fallback",
                "provider_status": fallback_reason,
                "streaming_active": False,
                "reset_stream": True,
            },
        )
        outcome = await self._run_grounded_fallback(
            sanitized_text=sanitized_text,
            canvas=working_canvas,
            provider_status=fallback_reason,
            redaction_notices=redaction_notices,
            date_resolution=date_resolution,
            avoid_coach=avoid_coach,
            history=history,
        )
        _align_preferences(outcome.canvas)
        outcome.correlation_id = turn_correlation_id
        outcome.published_catalog_revision = pub_rev
        outcome.journey_revision = journey_revision
        outcome.provider_invocations = list(self.recorded_invocations)
        for rec in outcome.tools_used:
            if rec.correlation_id is None:
                rec.correlation_id = f"{turn_correlation_id}:fallback"
            if rec.published_catalog_revision is None:
                rec.published_catalog_revision = pub_rev
            if rec.journey_revision is None:
                rec.journey_revision = journey_revision
            if rec.execution_outcome is None:
                rec.execution_outcome = "succeeded" if rec.status == "ok" else "runtime_error"
        if (
            date_resolution.status in {"ambiguous_range", "conflict"}
            and date_resolution.clarification_vi
            and date_resolution.clarification_vi not in outcome.assistant_text
        ):
            outcome.assistant_text = (
                f"{outcome.assistant_text}\n\n{date_resolution.clarification_vi}"
            )
        elif (
            date_resolution.status == "resolved"
            and date_resolution.iso_date
            and outcome.canvas.preferences.start_date == date_resolution.iso_date
            and format_date_vi(date_resolution.iso_date) not in outcome.assistant_text
        ):
            outcome.assistant_text = (
                f"{outcome.assistant_text}\n\nNgày khởi hành đã ghi nhận: "
                f"**{format_date_vi(date_resolution.iso_date)}**."
            )
        for rec in outcome.tools_used:
            yield OrchestratorEvent("tool_result", rec.model_dump(mode="json"))
        yield OrchestratorEvent("canvas_update", outcome.canvas.model_dump(mode="json"))
        yield OrchestratorEvent("done", {"outcome": outcome})

    async def _run_grounded_fallback(
        self,
        *,
        sanitized_text: str,
        canvas: JourneyCanvasState,
        provider_status: str,
        redaction_notices: list[str],
        date_resolution: DateResolution | None = None,
        avoid_coach: bool = False,
        history: list[dict[str, str]] | None = None,
    ) -> TurnOutcome:
        """Execute real backend allowlisted tools deterministically and label fallback honestly."""
        prefs = canvas.preferences
        known = prefs
        has_plan = _has_plan(canvas)
        if has_plan and canvas.composition and canvas.composition.composition:
            # "thêm 1 ngày" and "bớt 1 người" count from the itinerary on screen.
            known = prefs.model_copy(
                update={
                    "days": len(canvas.composition.days),
                    "travelers": canvas.composition.composition.request.travelers,
                }
            )
        signals = _extract_vietnamese_signals(
            sanitized_text, self.knowledge, known, avoid_coach=avoid_coach
        )
        date_res = date_resolution or resolve_vietnamese_date(sanitized_text)
        new_date = date_res.iso_date if date_res.status == "resolved" else None
        tools_used: list[ToolExecutionRecord] = []
        target = cast(str | None, signals.get("cluster"))
        refused = cast(list[str], signals.get("refused_clusters", []))
        editing = has_plan and target in {None, prefs.destination_cluster}
        locked = canvas.confirmed_selections_locked
        open_points = _open_points(signals, editing=editing)
        asked = visiting_answer(sanitized_text, canvas, self.knowledge, cluster=target)
        if asked is not None:
            open_points.append(asked)

        status_notice = {
            "admin-kill-switch-active": (
                "AI trực tiếp đang được tạm tắt; ADORA trả lời bằng dữ liệu có sẵn"
            ),
            "consent-not-given": (
                "Bạn chưa đồng ý gửi hội thoại tới dịch vụ AI bên ngoài; "
                "ADORA trả lời bằng dữ liệu có sẵn"
            ),
            "provider-authorization-required": (
                "AI trực tiếp chưa được bật; ADORA trả lời bằng dữ liệu có sẵn"
            ),
            "budget-exhausted": (
                "AI trực tiếp đã đạt giới hạn sử dụng; ADORA trả lời bằng dữ liệu có sẵn"
            ),
            "provider-timeout": (
                "Dịch vụ AI phản hồi quá lâu; "
                "ADORA trả lời bằng dữ liệu có sẵn để bạn không phải chờ"
            ),
            "provider-invalid-output": (
                "Phản hồi từ AI không qua được bước kiểm tra an toàn; "
                "ADORA trả lời bằng dữ liệu có sẵn"
            ),
        }.get(
            provider_status,
            "AI trực tiếp tạm thời không khả dụng; ADORA trả lời bằng dữ liệu có sẵn",
        )

        def answer(*paragraphs: str, cards: list[DestinationCard] | None = None) -> TurnOutcome:
            parts = [part for part in (*paragraphs, *open_points) if part]
            return TurnOutcome(
                assistant_text="\n\n".join([*parts, f"({status_notice})"]),
                provenance="fallback",
                mode="fallback",
                provider_status=provider_status,
                tools_used=tools_used,
                destination_cards=cards or [],
                quick_suggestions=_context_suggestions(canvas),
                redaction_notices=redaction_notices,
                canvas=canvas,
            )

        # Wishes that do not alter an itinerary by themselves are remembered at once. Anything that
        # would is applied by the tools below, so a refused change leaves no trace on the canvas.
        for item in cast(list[Intent], signals.get("interests", [])):
            if item not in prefs.interests:
                prefs.interests.append(item)
        prefs.interests = [
            i for i in prefs.interests if i not in signals.get("refused_interests", [])
        ][:5]
        if "crowd_preference" in signals:
            prefs.crowd_preference = signals["crowd_preference"]

        def remember(into: TravelPreferences) -> None:
            for name in (
                "origin",
                "days",
                "travelers",
                "child_ages",
                "pace",
                "budget",
                "mobility",
            ):
                if name in signals:
                    setattr(into, name, signals[name])
            if "avoid_flight" in signals:
                into.avoid_flight = bool(signals["avoid_flight"])
            if "preferred_transport_mode" in signals:
                into.preferred_transport_mode = signals["preferred_transport_mode"]
            if "avoid_flight" in signals or "preferred_transport_mode" in signals:
                into.transport_id = None
            if new_date:
                into.start_date = new_date

        if not has_plan:
            remember(prefs)

        no_transport_question = (
            "Bạn không đi máy bay và xe khách, nên ADORA chưa chọn phương tiện nào; hiện ADORA "
            "chưa có dữ liệu cho phương tiện liên tỉnh khác. Bạn có thể chấp nhận một trong hai "
            "phương án này, hay muốn tự thu xếp phần di chuyển hoặc chọn điểm đến ngay nơi xuất "
            "phát?"
        )
        kept = "Lịch trình hiện tại được giữ nguyên." if has_plan else ""

        # Case 0: the message can be read two ways, or asks for something ADORA has no data for
        unclear = cast(list[str], signals.get("unclear_clusters", []))
        if unclear and signals.get("intent_action") != "compare":
            if len(unclear) == 1:
                places = " và ".join(a.label for a in REGIONS[unclear[0]].areas)
                return answer(
                    f"ADORA ghép {places} trong cùng một điểm đến. Nếu bạn chỉ muốn đi một "
                    "nơi, hãy chọn riêng các điểm của nơi đó ở trang Khảo sát hành trình.",
                    f"{kept} Bạn vẫn muốn đi khu vực này chứ?".strip(),
                )
            names = " hay ".join(f"**{CLUSTER_LABELS[c]}**" for c in unclear)
            return answer(f"{kept} Bạn muốn ADORA lên lịch cho {names}?".strip())
        if "unsupported_origin" in signals:
            if target and not has_plan:
                prefs.destination_cluster = target
                prefs.destination_name = CLUSTER_LABELS[target]
            return answer(
                _no_origin_note(str(signals["unsupported_origin"])),
                f"{kept} Bạn muốn xuất phát từ nơi nào trong số này?".strip(),
            )
        if target is None and prefs.destination_cluster in refused:
            left = str(prefs.destination_cluster)
            others = " hay ".join(
                f"**{CLUSTER_LABELS[key]}**" for key in _alternatives(prefs, [*refused, left])
            )
            if not has_plan:
                prefs.destination_cluster = None
                prefs.destination_id = None
                prefs.destination_name = None
            return answer(
                f"ADORA hiểu bạn không muốn đi {CLUSTER_LABELS[left]} nữa.",
                (
                    "Lịch trình hiện tại vẫn được giữ cho đến khi bạn chọn nơi khác. "
                    if has_plan
                    else ""
                )
                + (
                    f"Bạn muốn chuyển sang {others}?"
                    if others
                    else "Bạn muốn tìm hiểu nơi nào khác?"
                ),
            )
        if refused and target is None:
            names = ", ".join(CLUSTER_LABELS[c] for c in refused)
            open_points.insert(0, f"ADORA sẽ không gợi ý {names}.")

        # Case 1: a place without an itinerary
        if "unsupported_label" in signals and target is None:
            label = str(signals["unsupported_label"])
            query = str(signals["unsupported_query"])
            _, rec1, canvas = await self.tools.execute(
                "search_destinations",
                {
                    "query": query,
                    "origin": prefs.origin,
                    "interests": prefs.interests,
                    "days": prefs.days,
                    "avoid_flight": prefs.avoid_flight,
                    "limit": 4,
                },
                canvas,
            )
            tools_used.append(rec1)
            return answer(
                f"{label} hiện mới có trong danh mục khám phá, chưa đủ địa điểm đã kiểm tra "
                "để xếp lịch trình chi tiết.",
                kept,
                "Nếu muốn có lịch trình đầy đủ ngay, bạn có thể chọn: "
                + ", ".join(CLUSTER_LABELS[key] for key in _alternatives(prefs, refused))
                + ".",
                cards=canvas.recommendations[:4],
            )

        # Case 2: Comparison request
        if signals.get("intent_action") == "compare":
            _, rec, canvas = await self.tools.execute(
                "compare_destinations",
                {
                    "destination_queries": (
                        unclear[:4] if len(unclear) > 1 else _alternatives(prefs, refused)
                    ),
                    "origin": prefs.origin or "SGN",
                    "days": prefs.days or 3,
                    "budget": prefs.budget,
                },
                canvas,
            )
            tools_used.append(rec)
            show_cards = canvas.recommendations[:3]
            lines = [
                f"- **{c.name}**: {c.story or ''} ({c.transport_summary or 'mô phỏng'})."
                for c in show_cards
            ]
            return answer(
                f"Dưới đây là so sánh nhanh {len(show_cards)} điểm đến "
                "đang hỗ trợ xếp lịch trình:\n"
                + "\n".join(lines),
                "Bạn nghiêng về nơi nào hơn?",
                cards=show_cards,
            )

        # Case 3: User selects a supported cluster (or switches destination)
        if target is not None and not editing:
            before = canvas
            trial = canvas.model_copy(deep=True)
            wanted = trial.preferences
            if wanted.destination_cluster != target:
                wanted.excluded_ids = []
                wanted.transport_id = None
            remember(wanted)
            assumed = [
                text
                for stated, text in (
                    (wanted.origin, "xuất phát từ TP. Hồ Chí Minh"),
                    (wanted.days, "đi 3 ngày"),
                    (wanted.travelers, "2 người"),
                )
                if stated is None
            ]
            _, rec_tr, trial = await self.tools.execute(
                "find_transport_options",
                {
                    "destination_cluster": target,
                    "origin": wanted.origin or "SGN",
                    "days": wanted.days or 3,
                    "budget": wanted.budget,
                    "avoid_flight": wanted.avoid_flight,
                    "preferred_mode": wanted.preferred_transport_mode,
                },
                trial,
            )
            tools_used.append(rec_tr)
            composed, rec_comp, trial = await self.tools.execute(
                "compose_itinerary",
                {
                    "destination_id_or_cluster": target,
                    "origin": wanted.origin or "SGN",
                    "days": wanted.days or 3,
                    "interests": wanted.interests or ["nature", "relaxation"],
                    "budget": wanted.budget,
                    "pace": wanted.pace
                    or ("slow" if wanted.crowd_preference == "quiet" else "balanced"),
                    "travelers": wanted.travelers or 2,
                    "child_ages": wanted.child_ages,
                    "avoid_flight": wanted.avoid_flight,
                    "preferred_transport_mode": wanted.preferred_transport_mode,
                    "mobility": wanted.mobility,
                },
                trial,
            )
            tools_used.append(rec_comp)
            if not composed.ok:
                canvas = before
                return answer(
                    f"ADORA chưa ghép được lịch trình {CLUSTER_LABELS[target]}. {composed.summary}",
                    kept,
                )
            canvas = trial
            prefs = canvas.preferences
            comp = canvas.composition
            stop_count = sum(len(d.visits) for d in comp.days) if comp else 0
            mode_labels = {"flight": "Máy bay", "coach": "Xe khách", "local": "Nội vùng"}
            tr_label = (
                f"{mode_labels[canvas.selected_transport.mode]} "
                f"({canvas.selected_transport.carrier}, "
                f"~{canvas.selected_transport.estimated_minutes} phút/chặng — mô phỏng)"
                if canvas.selected_transport
                else "chưa chọn"
            )
            no_transport = prefs.refuses_intercity_transport and canvas.selected_transport is None
            facts = [
                f"• Phương tiện: {tr_label}.",
                f"• Lịch trình có **{stop_count} điểm tham quan**.",
            ]
            tickets = plan_tickets(canvas)
            if tickets is not None:
                facts.append(f"• {tickets_sentence(tickets)}")
            if canvas.planning_coverage_note and not no_transport:
                facts.append(f"• {canvas.planning_coverage_note}")
            if "budget_vnd" in signals:
                facts.append(f"• {_budget_line(signals['budget_vnd'], canvas)}")
            if assumed:
                facts.append(
                    f"• ADORA đang tạm tính {', '.join(assumed)} vì bạn chưa nêu; hãy nói nếu khác."
                )
            lead = (
                "ADORA đã chuẩn bị lịch trình đề xuất cho"
                if locked
                else "ADORA đã ghép lịch trình cho"
            )
            return answer(
                f"{lead} **{CLUSTER_LABELS[target]}**: "
                f"**{prefs.days or 3} ngày**, xuất phát từ "
                f"**{ORIGIN_LABELS[prefs.origin or 'SGN']}**.",
                "\n".join(facts),
                no_transport_question
                if no_transport
                else "Bạn có thể nói tự nhiên để đổi sang xe khách/máy bay, tăng giảm số ngày, "
                "giảm nhịp độ hoặc bỏ bớt hoạt động.",
            )

        # Case 4: Incremental modification on an ALREADY selected destination / active itinerary
        mod_args: dict[str, Any] = {
            key: signals[key]
            for key in (
                "days",
                "budget",
                "pace",
                "travelers",
                "child_ages",
                "origin",
                "avoid_flight",
                "preferred_transport_mode",
                "mobility",
                "full_regeneration",
            )
            if key in signals
        }
        if editing and "short_trip" in signals:
            mod_args["duration_kind"] = signals["short_trip"]
        if editing and new_date:
            mod_args["start_date"] = new_date
        if signals.get("remove_activity"):
            mod_args["remove_activity_count"] = 1
            if "remove_activity_on_day" in signals:
                mod_args["remove_activity_on_day"] = signals["remove_activity_on_day"]

        if prefs.destination_cluster and not mod_args:
            if signals.get("intent_action") == "budget":
                _, rec_b, canvas = await self.tools.execute("estimate_trip_budget", {}, canvas)
                tools_used.append(rec_b)
                estimate = canvas.budget_estimate
                sub = (
                    format_vnd(estimate.estimated_transport_subtotal_vnd)
                    if estimate and estimate.estimated_transport_subtotal_vnd is not None
                    else "chưa có"
                )
                return answer(
                    f"Phần di chuyển mô phỏng cho hành trình **{prefs.destination_name}** "
                    f"tạm tính là **{sub}** "
                    "(gồm chặng khứ hồi mô phỏng và dự trù di chuyển nội vùng).",
                    tickets_sentence(tickets) if (tickets := plan_tickets(canvas)) else "",
                    "Lưu trú và ăn uống chưa có giá xác minh nên tổng chi phí chuyến đi được giữ "
                    "là **chưa biết**.",
                )
            if signals.get("intent_action") == "prepare":
                ready, rec_p, canvas = await self.tools.execute("prepare_journey", {}, canvas)
                tools_used.append(rec_p)
                return answer(
                    "Bản nháp hành trình đã sẵn sàng trong bảng Hành "
                    "trình bên cạnh. "
                    "Hãy đăng nhập (nếu bạn đang dùng phiên ẩn danh) và tích xác nhận lưu để "
                    "lưu vào tài khoản của bạn."
                    if ready.ok
                    else ready.summary
                )
            if editing and target is not None:
                return answer(
                    f"Lịch trình hiện tại đã là **{prefs.destination_name}** nên ADORA giữ nguyên.",
                    "Bạn muốn đổi số ngày, phương tiện, nhịp độ hay bỏ bớt hoạt động?",
                )

        if prefs.destination_cluster and mod_args:
            before = canvas.model_copy(deep=True)
            modified, rec_mod, canvas = await self.tools.execute(
                "modify_itinerary", mod_args, canvas
            )
            tools_used.append(rec_mod)
            if not modified.ok:
                canvas = before
                return answer(f"ADORA chưa thay đổi lịch trình. {modified.summary}")
            prefs = canvas.preferences
            comp = canvas.composition
            stop_count = sum(len(d.visits) for d in comp.days) if comp else 0
            days = len(comp.days) if comp else prefs.days or 3
            transport_open = prefs.refuses_intercity_transport and canvas.selected_transport is None
            budget_fact = (
                f"• {_budget_line(signals['budget_vnd'], canvas)}"
                if "budget_vnd" in signals
                else ""
            )
            if itinerary_state(before) == itinerary_state(canvas):
                return answer(
                    "Lịch trình đã đúng như bạn vừa nêu nên không có gì thay đổi.", budget_fact
                )
            facts = [f"• {line}." for line in describe_changes(before, canvas)]
            facts.append(f"• Lịch trình có **{stop_count} điểm tham quan** trong **{days} ngày**.")
            if canvas.planning_coverage_note and not transport_open:
                facts.append(f"• {canvas.planning_coverage_note}")
            if budget_fact:
                facts.append(budget_fact)
            facts.append("• Phương tiện và thời lượng là mô phỏng, chưa phải đặt chỗ thật.")
            lead = (
                f"Đề xuất thay đổi cho hành trình **{prefs.destination_name}**:"
                if locked
                else f"ADORA đã cập nhật hành trình **{prefs.destination_name}**:"
            )
            return answer(
                f"{lead}\n" + "\n".join(facts),
                no_transport_question
                if transport_open
                else "Bạn muốn điều chỉnh thêm điều gì hay chuẩn bị lưu bản nháp này?",
            )

        # Case 5: Natural travel discovery (initial or preference-refining discovery)
        _, rec_search, canvas = await self.tools.execute(
            "search_destinations",
            {
                "origin": prefs.origin,
                "interests": prefs.interests,
                "days": prefs.days,
                "pace": prefs.pace,
                "budget": prefs.budget,
                "avoid_flight": prefs.avoid_flight,
                "limit": 3,
            },
            canvas,
        )
        tools_used.append(rec_search)
        said = [
            _destination_norm(as_typed(turn["content"]))
            for turn in history or []
            if turn["role"] == "user"
        ]
        unwanted = {*refused, *refused_earlier(said)}
        canvas.recommendations = [c for c in canvas.recommendations if c.cluster not in unwanted]
        show_cards = canvas.recommendations[:3]
        pref_bits: list[str] = []
        if prefs.days:
            pref_bits.append(f"{prefs.days} ngày")
        if prefs.travelers:
            pref_bits.append(f"{prefs.travelers} người")
        if "budget_vnd" in signals:
            pref_bits.append(f"ngân sách {format_vnd(signals['budget_vnd'])} cho cả nhóm")
        if prefs.origin:
            pref_bits.append(f"xuất phát từ {ORIGIN_LABELS[prefs.origin]}")
        if prefs.refuses_intercity_transport:
            pref_bits.append("không đi máy bay và xe khách")
        elif prefs.avoid_flight:
            pref_bits.append("không đi máy bay")
        if prefs.crowd_preference == "quiet":
            pref_bits.append("ưu tiên không gian yên tĩnh, tránh đông đúc")
        pref_summary = (
            f"Với tiêu chí **{', '.join(pref_bits)}**, " if pref_bits else "Từ danh mục của ADORA, "
        )
        top_names = ", ".join(f"**{c.name}**" for c in show_cards)
        if prefs.refuses_intercity_transport:
            missing_q = no_transport_question
        elif not prefs.origin:
            missing_q = "Bạn dự định xuất phát từ TP.HCM, Hà Nội, Đà Nẵng hay Đà Lạt?"
        elif not prefs.days:
            missing_q = "Bạn dự kiến đi khoảng mấy ngày (2–7 ngày)?"
        else:
            missing_q = (
                "Bạn muốn chọn điểm đến nào để ADORA lên phương tiện và lịch trình chi tiết?"
            )
        found = (
            f"{pref_summary}bạn có thể xem các điểm đến sau: {top_names}. "
            "Tình trạng phòng cần được xác nhận trực tiếp."
            if show_cards
            else "Không còn điểm đến nào khớp sau khi loại những nơi bạn không muốn đi."
        )
        return answer(kept, found, missing_q if show_cards else "", cards=show_cards)
