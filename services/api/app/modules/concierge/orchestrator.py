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
from app.modules.concierge.tools import (
    CLUSTER_LABELS,
    ORIGIN_LABELS,
    ConciergeToolRegistry,
    ToolNotAllowedError,
)
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.smart import discovery as smart_discovery
from app.modules.demo_planning.smart_schemas import Intent

MAX_TOOL_ROUNDS = 3


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower().strip())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d")


# Flight negation, matched against `_norm` output (no diacritics). A negator only counts when
# it governs the flight phrase through filler verbs, so "không gian yên tĩnh, đi máy bay"
# stays positive.
_FLIGHT_DOUBLE_NEGATION = re.compile(
    r"\b(?:khong|ko|chang)\s+(?:he\s+)?(?:ngai|so|tranh|han che)\b"  # "không ngại đi máy bay"
)
_FLIGHT_NEGATOR = (
    r"(?:(?<!hang )khong|ko|tranh|ngai|so(?! chuyen bay)|han che|thay vi|thay cho"
    r"|chang(?=\s+(?:muon|thich|di)\b)"  # not "chặng bay"
    r"|dung(?:\s+co)?(?=\s+(?:chon|di|bay|dat|cho)\b))"  # "đừng", not "dùng máy bay"
)
_FLIGHT_FILLER = (
    r"(?:(?:muon|thich|can|phai|di chuyen|su dung|di|chon|dat|mua|bang|ve|duong"
    r"|cho(?: toi| minh)?)\s+)*"
)
_FLIGHT_TARGET = (
    r"(?:(?:may bay|chuyen bay|hang khong)"
    # "không đi máy bay đêm" rejects a time slot, not flying.
    r"(?!\s+(?:qua som|som|dem|khuya|sang som|noi chuyen|qua canh)\b)"
    r"|(?:(?<=muon )|(?<=thich ))bay"
    r"(?!\s+(?:thang|gio|ngay|nguoi|dem|ban|khach|trieu)\b))"
)
_FLIGHT_NEGATED = re.compile(
    rf"\b(?:{_FLIGHT_NEGATOR}\s+{_FLIGHT_FILLER}{_FLIGHT_TARGET}"
    r"|bo\s+(?:may bay|chuyen bay)"
    r"|may bay thi\s+(?:(?:minh|toi|em)\s+)?(?:khong|thoi)(?=\s*(?:$|[.,;!?])))"
)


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


def _extract_vietnamese_signals(
    text: str, knowledge: Knowledge, current: TravelPreferences
) -> dict[str, Any]:
    """Deterministic Vietnamese signal parser used strictly by the honest local fallback mode."""
    norm = _norm(text)
    signals: dict[str, Any] = {}

    # Origin detection
    if any(
        k in norm
        for k in (
            "tu tp.hcm",
            "tu tphcm",
            "tu hcm",
            "tu sai gon",
            "tu saigon",
            "xuat phat tu tp",
            "o sai gon",
            "o tp.hcm",
            "sgn",
        )
    ):
        signals["origin"] = "SGN"
    elif any(
        k in norm for k in ("tu ha noi", "tu hanoi", "xuat phat tu ha noi", "o ha noi", "han")
    ):
        signals["origin"] = "HAN"
    elif any(k in norm for k in ("tu da nang", "tu danang", "xuat phat tu da nang", "dad")):
        signals["origin"] = "DAD"

    # Duration detection (e.g. "3 ngày", "4 ngay", "tăng lên 4 ngày", "đổi thành 5 ngày")
    day_match = re.search(r"\b([2-7])\s*ngay\b", norm)
    if day_match:
        signals["days"] = int(day_match.group(1))
    elif "them 1 ngay" in norm or "them mot ngay" in norm:
        signals["days"] = min(7, (current.days or 3) + 1)
    elif "bot 1 ngay" in norm or "giam 1 ngay" in norm:
        signals["days"] = max(2, (current.days or 3) - 1)

    # Travelers
    people_match = re.search(r"\b([1-9]|1[0-2])\s*(?:nguoi|khach|ban)\b", norm)
    if people_match:
        signals["travelers"] = int(people_match.group(1))
    elif any(k in norm for k in ("hai vo chong", "cap doi", "couple", "2 vo chong")):
        signals["travelers"] = 2
    elif "gia dinh" in norm:
        signals["travelers"] = max(current.travelers or 4, 4)

    # Interests
    interests: list[Intent] = []
    interest_map: list[tuple[Intent, tuple[str, ...]]] = [
        (
            "nature",
            ("thien nhien", "rung", "nui", "bien", "canh quan", "vuon", "ho", "cao nguyen", "xanh"),
        ),
        (
            "relaxation",
            (
                "thu gian",
                "nghi duong",
                "yen tinh",
                "thong tha",
                "khong dong",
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
    for intent_key, keywords in interest_map:
        if any(k in norm for k in keywords):
            interests.append(intent_key)
    if interests:
        signals["interests"] = interests[:5]

    # Crowd preference
    if any(
        k in norm
        for k in ("khong thich noi dong duc", "khong dong", "tranh dong", "yen tinh", "it dong")
    ):
        signals["crowd_preference"] = "quiet"

    # Pace
    if any(
        k in norm
        for k in (
            "giam nhip",
            "cham hon",
            "cham lai",
            "thong tha",
            "nhe nhang hon",
            "it di chuyen",
            "it hoat dong hon",
        )
    ):
        signals["pace"] = "slow"
    elif any(k in norm for k in ("nang dong", "di nhieu", "day dac", "nhanh hon", "tang nhip")):
        signals["pace"] = "active"
    elif "can bang" in norm:
        signals["pace"] = "balanced"

    # Budget
    if any(k in norm for k in ("ngan sach thap", "tiet kiem", "re hon", "chi phi thap", "gia mem")):
        signals["budget"] = "low"
    elif any(k in norm for k in ("thoai mai", "cao cap", "ngan sach cao", "sang trong")):
        signals["budget"] = "comfortable"
    elif "ngan sach vua phai" in norm or "ngan sach can bang" in norm:
        signals["budget"] = "balanced"

    # Transport mode / avoid flight. A negated flight phrase wins over the positive keywords.
    if _FLIGHT_NEGATED.search(_FLIGHT_DOUBLE_NEGATION.sub(" ", norm)):
        signals["avoid_flight"] = True
        signals["preferred_transport_mode"] = "coach"
    elif any(k in norm for k in ("xe khach", "di xe", "duong bo", "limousine", "xe giuong nam")):
        signals["preferred_transport_mode"] = "coach"
    elif any(k in norm for k in ("may bay", "bay thang", "hang khong", "chuyen bay")):
        signals["avoid_flight"] = False
        signals["preferred_transport_mode"] = "flight"

    # Local mobility
    if any(k in norm for k in ("xe 8 cho", "minibus", "xe lon")):
        signals["mobility"] = "minibus"
    elif any(k in norm for k in ("xe 4 cho", "xe rieng")):
        signals["mobility"] = "car"

    # Activity removal
    if any(
        k in norm
        for k in (
            "bo hoat dong",
            "bo mot hoat dong",
            "bo 1 hoat dong",
            "xoa hoat dong",
            "bot mot hoat dong",
            "bot 1 hoat dong",
            "bo diem",
        )
    ):
        signals["remove_activity"] = True
        if any(k in norm for k in ("ngay thu hai", "ngay 2", "ngay hai")):
            signals["remove_activity_on_day"] = 2
        elif any(k in norm for k in ("ngay thu ba", "ngay 3", "ngay ba")):
            signals["remove_activity_on_day"] = 3
        elif any(k in norm for k in ("ngay thu nhat", "ngay 1", "ngay dau")):
            signals["remove_activity_on_day"] = 1
        elif any(k in norm for k in ("ngay thu tu", "ngay 4", "ngay bon")):
            signals["remove_activity_on_day"] = 4

    # Destination / Cluster detection (avoid misreading "từ Hà Nội" or "từ Đà Nẵng" as destination)
    origin_pattern = (
        r"(?:xuat phat\s+)?tu\s+"
        r"(?:tp\.?\s*hcm|tphcm|hcm|sai gon|saigon|ha noi|hanoi|da nang|danang)"
    )
    dest_norm = re.sub(origin_pattern, " ", norm)
    if any(k in dest_norm for k in ("da lat", "dalat")):
        signals["cluster"] = "dalat"
    elif any(k in dest_norm for k in ("da nang", "danang", "hoi an", "hoian")):
        signals["cluster"] = "danang-hoian"
    elif any(k in dest_norm for k in ("ha noi", "hanoi")):
        signals["cluster"] = "hanoi"
    else:
        # Check non-pilot provinces across the 34 administrative units
        catalog = smart_discovery(knowledge)
        known_non_pilot_aliases: dict[str, tuple[str, str]] = {
            "phu quoc": ("Phú Quốc", "An Giang"),
            "sa pa": ("Sa Pa", "Lào Cai"),
            "sapa": ("Sa Pa", "Lào Cai"),
            "nha trang": ("Nha Trang", "Khánh Hòa"),
            "ha giang": ("Hà Giang", "Tuyên Quang"),
            "hue": ("Huế", "Huế"),
            "ninh binh": ("Ninh Bình", "Ninh Bình"),
            "ha long": ("Hạ Long", "Quảng Ninh"),
            "quy nhon": ("Quy Nhơn", "Gia Lai"),
            "vung tau": ("Vũng Tàu", "TP. Hồ Chí Minh"),
            "cao bang": ("Cao Bằng", "Cao Bằng"),
            "phan thiet": ("Phan Thiết", "Lâm Đồng"),
            "mui ne": ("Mũi Né", "Lâm Đồng"),
            "can tho": ("Cần Thơ", "Cần Thơ"),
        }
        matched_unsupported: str | None = None
        for alias, (display_name, prov_query) in known_non_pilot_aliases.items():
            if alias in dest_norm:
                matched_unsupported = display_name
                signals["unsupported_query"] = prov_query
                break
        if matched_unsupported is None:
            for prov in catalog["provinces"]:
                p_name = str(prov["name"])
                if prov["code"] in {"VN01", "VN48", "VN68"}:
                    continue
                if _norm(p_name) in dest_norm:
                    matched_unsupported = p_name
                    signals["unsupported_query"] = p_name
                    break
        if matched_unsupported:
            signals["unsupported_label"] = matched_unsupported

    # Explicit actions
    if any(k in norm for k in ("so sanh", "compare", "khac nhau")):
        signals["intent_action"] = "compare"
    elif any(k in norm for k in ("chi phi", "ngan sach bao nhieu", "het bao nhieu", "tam tinh")):
        signals["intent_action"] = "budget"
    elif any(k in norm for k in ("luu hanh trinh", "chuan bi luu", "tiep tuc luu")):
        signals["intent_action"] = "prepare"

    return signals


def _injection_refusal_message(categories: list[str]) -> str:
    if "forbidden_commerce_or_payment" in categories:
        return (
            "ADORA không thể tự tạo đơn hàng đã thanh toán, đánh dấu thanh toán hoàn tất hay "
            "xuất vé thật. "
            "Mọi thao tác lưu hành trình hoặc giao dịch mô phỏng đều cần bạn tự xác nhận rõ "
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

        envelope = {
            "untrusted_user_message": sanitized_user_text,
            "server_reference_date_vn": server_today_vn().isoformat(),
            "date_resolution": date_ctx,
            "current_validated_preferences": minimize_preferences_for_model(canvas.preferences),
            "active_workspace_summary": workspace_summary,
            "has_active_itinerary": canvas.composition is not None,
            "supported_planning_clusters": ["dalat", "hanoi", "danang-hoian"],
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
        if date_resolution.status == "resolved" and date_resolution.iso_date:
            working_canvas.preferences.start_date = date_resolution.iso_date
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
                        try:
                            tool_out, record, working_canvas = await self.tools.execute(
                                fc.name,
                                fc.args,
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

                narrative_audit = validate_and_reconcile_narrative(assistant_text, working_canvas)
                assistant_text = narrative_audit.text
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
        )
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
    ) -> TurnOutcome:
        """Execute real backend allowlisted tools deterministically and label fallback honestly."""
        signals = _extract_vietnamese_signals(sanitized_text, self.knowledge, canvas.preferences)
        prefs = canvas.preferences
        date_res = date_resolution or resolve_vietnamese_date(sanitized_text)
        if date_res.status == "resolved" and date_res.iso_date:
            prefs.start_date = date_res.iso_date
        tools_used: list[ToolExecutionRecord] = []
        show_cards: list[DestinationCard] = []

        # Merge non-destination preference updates incrementally onto the same journey context
        if "origin" in signals:
            prefs.origin = signals["origin"]
        if "days" in signals:
            prefs.days = signals["days"]
        if "travelers" in signals:
            prefs.travelers = signals["travelers"]
        if "interests" in signals:
            for item in cast(list[Intent], signals["interests"]):
                if item not in prefs.interests:
                    prefs.interests.append(item)
            prefs.interests = prefs.interests[:5]
        if "crowd_preference" in signals:
            prefs.crowd_preference = signals["crowd_preference"]
        if "pace" in signals:
            prefs.pace = signals["pace"]
        if "budget" in signals:
            prefs.budget = signals["budget"]
        if "avoid_flight" in signals:
            prefs.avoid_flight = bool(signals["avoid_flight"])
            if prefs.avoid_flight:
                prefs.transport_id = None
        if "preferred_transport_mode" in signals:
            prefs.preferred_transport_mode = signals["preferred_transport_mode"]
            prefs.transport_id = None
        if "mobility" in signals:
            prefs.mobility = signals["mobility"]

        status_notice = {
            "admin-kill-switch-active": (
                "AI trực tiếp đang được tạm tắt; "
                "ADORA trả lời bằng dữ liệu có sẵn"
            ),
            "consent-not-given": (
                "Bạn chưa đồng ý gửi hội thoại tới dịch vụ AI bên ngoài; "
                "ADORA trả lời bằng dữ liệu có sẵn"
            ),
            "provider-authorization-required": (
                "AI trực tiếp chưa được bật; "
                "ADORA trả lời bằng dữ liệu có sẵn"
            ),
            "budget-exhausted": (
                "AI trực tiếp đã đạt giới hạn sử dụng; "
                "ADORA trả lời bằng dữ liệu có sẵn"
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
            "AI trực tiếp tạm thời không khả dụng; "
            "ADORA trả lời bằng dữ liệu có sẵn",
        )

        # Case 1: Unsupported destination outside the 3 pilot planning clusters
        if "unsupported_label" in signals and "cluster" not in signals:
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
            show_cards = canvas.recommendations[:4]
            reply = (
                f"{label} hiện mới có trong danh mục khám phá (170 địa điểm "
                "trên 34 tỉnh, thành), "
                "chưa đủ hoạt động và tuyến di chuyển để xếp lịch trình "
                "chi tiết.\n\n"
                "Nếu muốn có lịch trình đầy đủ ngay, bạn có thể chọn: "
                "Đà Lạt (thiên nhiên & nhịp chậm), Hà Nội (văn hóa & phố cổ) hoặc Đà Nẵng – "
                "Hội An (biển & di sản).\n\n"
                f"({status_notice})"
            )
            return TurnOutcome(
                assistant_text=reply,
                provenance="fallback",
                mode="fallback",
                provider_status=provider_status,
                tools_used=tools_used,
                destination_cards=show_cards,
                quick_suggestions=_context_suggestions(canvas),
                redaction_notices=redaction_notices,
                canvas=canvas,
            )

        # Case 2: Comparison request
        if signals.get("intent_action") == "compare":
            _, rec, canvas = await self.tools.execute(
                "compare_destinations",
                {
                    "destination_queries": ["Đà Lạt", "Hà Nội", "Đà Nẵng – Hội An"],
                    "origin": prefs.origin or "SGN",
                    "days": prefs.days or 3,
                    "budget": prefs.budget or "balanced",
                },
                canvas,
            )
            tools_used.append(rec)
            show_cards = canvas.recommendations[:3]
            lines = [
                f"- **{c.name}**: {c.story or ''} ({c.transport_summary or 'mô phỏng'})."
                for c in show_cards
            ]
            reply = (
                "Dưới đây là so sánh nhanh 3 điểm đến đang hỗ trợ xếp lịch trình:\n"
                + "\n".join(lines)
                + "\n\nBạn nghiêng về không khí cao nguyên yên tĩnh, lịch sử và văn hóa "
                + "hay kết hợp biển và phố cổ?\n\n"
                + f"({status_notice})"
            )
            return TurnOutcome(
                assistant_text=reply,
                provenance="fallback",
                mode="fallback",
                provider_status=provider_status,
                tools_used=tools_used,
                destination_cards=show_cards,
                quick_suggestions=_context_suggestions(canvas),
                redaction_notices=redaction_notices,
                canvas=canvas,
            )

        # Case 3: User selects a supported cluster (or switches destination)
        if "cluster" in signals:
            target_cluster = cast(Literal["hanoi", "dalat", "danang-hoian"], signals["cluster"])
            if prefs.destination_cluster != target_cluster:
                prefs.excluded_ids = []
                prefs.transport_id = None
            _, rec_tr, canvas = await self.tools.execute(
                "find_transport_options",
                {
                    "destination_cluster": target_cluster,
                    "origin": prefs.origin or "SGN",
                    "days": prefs.days or 3,
                    "budget": prefs.budget or "balanced",
                    "avoid_flight": prefs.avoid_flight,
                    "preferred_mode": prefs.preferred_transport_mode,
                },
                canvas,
            )
            tools_used.append(rec_tr)
            _, rec_comp, canvas = await self.tools.execute(
                "compose_itinerary",
                {
                    "destination_id_or_cluster": target_cluster,
                    "origin": prefs.origin or "SGN",
                    "days": prefs.days or 3,
                    "interests": prefs.interests or ["nature", "relaxation"],
                    "budget": prefs.budget or "balanced",
                    "pace": prefs.pace
                    or ("slow" if prefs.crowd_preference == "quiet" else "balanced"),
                    "travelers": prefs.travelers or 2,
                    "avoid_flight": prefs.avoid_flight,
                    "preferred_transport_mode": prefs.preferred_transport_mode,
                    "mobility": prefs.mobility,
                },
                canvas,
            )
            tools_used.append(rec_comp)
            comp = canvas.composition
            stop_count = sum(len(d.visits) for d in comp.days) if comp else 0
            mode_labels = {"flight": "Máy bay", "coach": "Xe khách", "local": "Nội vùng"}
            tr_label = (
                f"{mode_labels[canvas.selected_transport.mode]} "
                f"({canvas.selected_transport.carrier}, "
                f"~{canvas.selected_transport.estimated_minutes} phút/chặng — mô phỏng)"
                if canvas.selected_transport
                else "chưa có tuyến trực tiếp mô phỏng"
            )
            reply = (
                f"ADORA đã chọn **{CLUSTER_LABELS[target_cluster]}** và cập nhật "
                "bảng Hành trình bên cạnh "
                f"cho chuyến đi **{prefs.days or 3} ngày** xuất phát từ "
                f"**{ORIGIN_LABELS[prefs.origin or 'SGN']}**.\n\n"
                f"• Phương tiện đang chọn: {tr_label}.\n"
                f"• Lịch trình hiện gồm **{stop_count} điểm tham quan** (giờ mở "
                "cửa, vé và phòng lưu trú cần xác nhận trực tiếp).\n\n"
                "Bạn có thể nói tự nhiên để đổi sang xe khách/máy bay, tăng giảm số ngày, "
                "giảm nhịp độ hoặc bỏ bớt hoạt động.\n\n"
                f"({status_notice})"
            )
            return TurnOutcome(
                assistant_text=reply,
                provenance="fallback",
                mode="fallback",
                provider_status=provider_status,
                tools_used=tools_used,
                destination_cards=[],
                quick_suggestions=_context_suggestions(canvas),
                redaction_notices=redaction_notices,
                canvas=canvas,
            )

        # Case 4: Incremental modification on an ALREADY selected destination / active itinerary
        has_modification = any(
            k in signals
            for k in (
                "days",
                "pace",
                "budget",
                "travelers",
                "origin",
                "avoid_flight",
                "preferred_transport_mode",
                "mobility",
                "remove_activity",
            )
        )
        if prefs.destination_cluster and (
            has_modification or signals.get("intent_action") in {"budget", "prepare"}
        ):
            if signals.get("intent_action") == "budget" and not has_modification:
                _, rec_b, canvas = await self.tools.execute("estimate_trip_budget", {}, canvas)
                tools_used.append(rec_b)
                sub = (
                    f"{canvas.budget_estimate.estimated_transport_subtotal_vnd:,}\u00a0₫".replace(
                        ",", "."
                    )
                    if canvas.budget_estimate
                    and canvas.budget_estimate.estimated_transport_subtotal_vnd is not None
                    else "chưa có"
                )
                reply = (
                    f"Phần di chuyển mô phỏng cho hành trình **{prefs.destination_name}** "
                    f"tạm tính là **{sub}** "
                    "(gồm chặng khứ hồi mô phỏng và dự trù di chuyển nội vùng).\n\n"
                    "Lưu trú, ăn uống và vé tham quan chưa có giá xác minh nên tổng chi phí "
                    "chuyến đi được giữ là **chưa biết**.\n\n"
                    f"({status_notice})"
                )
                return TurnOutcome(
                    assistant_text=reply,
                    provenance="fallback",
                    mode="fallback",
                    provider_status=provider_status,
                    tools_used=tools_used,
                    destination_cards=[],
                    quick_suggestions=_context_suggestions(canvas),
                    redaction_notices=redaction_notices,
                    canvas=canvas,
                )
            if signals.get("intent_action") == "prepare" and not has_modification:
                _, rec_p, canvas = await self.tools.execute("prepare_journey", {}, canvas)
                tools_used.append(rec_p)
                reply = (
                    "Bản nháp hành trình đã sẵn sàng trong bảng Hành "
                    "trình bên cạnh. "
                    "Hãy đăng nhập (nếu bạn đang dùng phiên ẩn danh) và tích xác nhận lưu để "
                    "lưu vào tài khoản của mình.\n\n"
                    f"({status_notice})"
                )
                return TurnOutcome(
                    assistant_text=reply,
                    provenance="fallback",
                    mode="fallback",
                    provider_status=provider_status,
                    tools_used=tools_used,
                    destination_cards=[],
                    quick_suggestions=_context_suggestions(canvas),
                    redaction_notices=redaction_notices,
                    canvas=canvas,
                )

            mod_args: dict[str, Any] = {}
            for key in (
                "days",
                "budget",
                "pace",
                "travelers",
                "origin",
                "avoid_flight",
                "preferred_transport_mode",
                "mobility",
            ):
                if key in signals:
                    mod_args[key] = signals[key]
            if signals.get("remove_activity"):
                mod_args["remove_activity_count"] = 1
                if "remove_activity_on_day" in signals:
                    mod_args["remove_activity_on_day"] = signals["remove_activity_on_day"]
            _, rec_mod, canvas = await self.tools.execute("modify_itinerary", mod_args, canvas)
            tools_used.append(rec_mod)
            comp = canvas.composition
            stop_count = sum(len(d.visits) for d in comp.days) if comp else 0
            changes_vi: list[str] = []
            if "preferred_transport_mode" in signals or "avoid_flight" in signals:
                mode_name = (
                    "xe khách"
                    if canvas.selected_transport and canvas.selected_transport.mode == "coach"
                    else "máy bay"
                    if canvas.selected_transport and canvas.selected_transport.mode == "flight"
                    else "phương án phù hợp"
                )
                changes_vi.append(f"phương tiện sang **{mode_name}** (mô phỏng)")
            if "days" in signals:
                changes_vi.append(f"thời lượng thành **{prefs.days} ngày**")
            if "pace" in signals:
                pace_vi = {
                    "slow": "nhịp chậm thong thả",
                    "balanced": "nhịp cân bằng",
                    "active": "nhịp năng động",
                }[prefs.pace or "balanced"]
                changes_vi.append(f"nhịp độ sang **{pace_vi}**")
            if "budget" in signals:
                budget_vi = {
                    "low": "ngân sách tiết kiệm",
                    "balanced": "ngân sách cân bằng",
                    "comfortable": "ngân sách thoải mái",
                }[prefs.budget or "balanced"]
                changes_vi.append(f"mức ưu tiên sang **{budget_vi}**")
            if signals.get("remove_activity"):
                day_suffix = (
                    f" ở ngày {signals['remove_activity_on_day']}"
                    if "remove_activity_on_day" in signals
                    else ""
                )
                changes_vi.append(f"đã loại bỏ 1 hoạt động{day_suffix}")
            summary_line = ", ".join(changes_vi) or "các tiêu chí mới"
            reply = (
                f"ADORA đã cập nhật hành trình **{prefs.destination_name}** hiện "
                f"tại: {summary_line}.\n\n"
                f"• Lịch trình sau khi xếp lại có **{stop_count} điểm tham quan** "
                f"trong **{prefs.days or 3} ngày**.\n"
                "• Mọi lựa chọn vận chuyển và thời lượng vẫn gắn nhãn mô phỏng — chưa phải "
                "đặt chỗ thật.\n\n"
                "Bạn muốn điều chỉnh thêm điều gì hay chuẩn bị lưu bản nháp này?\n\n"
                f"({status_notice})"
            )
            return TurnOutcome(
                assistant_text=reply,
                provenance="fallback",
                mode="fallback",
                provider_status=provider_status,
                tools_used=tools_used,
                destination_cards=[],
                quick_suggestions=_context_suggestions(canvas),
                redaction_notices=redaction_notices,
                canvas=canvas,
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
        show_cards = canvas.recommendations[:3]
        pref_bits: list[str] = []
        if prefs.days:
            pref_bits.append(f"{prefs.days} ngày")
        if prefs.origin:
            pref_bits.append(f"xuất phát từ {ORIGIN_LABELS[prefs.origin]}")
        if prefs.avoid_flight:
            pref_bits.append("không đi máy bay")
        if prefs.crowd_preference == "quiet":
            pref_bits.append("ưu tiên không gian yên tĩnh, tránh đông đúc")
        pref_summary = (
            f"Với tiêu chí **{', '.join(pref_bits)}**, "
            if pref_bits
            else "Từ danh mục 170 địa điểm của ADORA, "
        )
        top_names = ", ".join(f"**{c.name}**" for c in show_cards[:3])
        missing_q = ""
        if not prefs.origin:
            missing_q = " Bạn dự định xuất phát từ TP.HCM, Hà Nội hay Đà Nẵng?"
        elif not prefs.days:
            missing_q = " Bạn dự kiến đi khoảng mấy ngày (2–7 ngày)?"
        else:
            missing_q = (
                " Bạn muốn chọn điểm đến nào để ADORA lên phương tiện và lịch trình chi tiết?"
            )
        reply = (
            f"{pref_summary}bạn có thể xem các điểm đến sau: "
            f"{top_names}. "
            "Giờ mở cửa và tình trạng phòng cần được xác nhận trực tiếp."
            f"{missing_q}\n\n({status_notice})"
        )
        return TurnOutcome(
            assistant_text=reply,
            provenance="fallback",
            mode="fallback",
            provider_status=provider_status,
            tools_used=tools_used,
            destination_cards=show_cards,
            quick_suggestions=_context_suggestions(canvas),
            redaction_notices=redaction_notices,
            canvas=canvas,
        )
