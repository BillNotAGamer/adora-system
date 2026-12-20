"""Grounded narrative consistency guard between Gemini free-form text and Journey Canvas."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from app.modules.concierge.dates import format_date_vi
from app.modules.concierge.schemas import JourneyCanvasState
from app.modules.concierge.ticket_facts import grounded_amounts, remove_false_claims
from app.modules.demo_planning.knowledge import Knowledge

_VND_AMOUNT_RE = re.compile(
    r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(?:triệu|tr\b|k\b|nghìn|ngàn|vnđ|vnd|đ\b|₫)",
    re.IGNORECASE,
)
_DAYS_CLAIM_RE = re.compile(r"\b([2-9])\s*ngày\b", re.IGNORECASE)
_HOTEL_OR_TICKET_PRICE_RE = re.compile(
    r"(?:giá\s*phòng|khách\s*sạn|resort|vé\s*vào\s*cổng|vé\s*tham\s*quan|giá\s*vé\s*vào\s*cửa)"
    r"[^.\n]{0,45}?\d",
    re.IGNORECASE,
)
_HOTEL_PRICE_RE = re.compile(r"(?:giá\s*phòng|khách\s*sạn|resort)[^.\n]{0,45}?\d", re.IGNORECASE)
_UNVERIFIED_AVAILABILITY_RE = re.compile(
    r"(?:còn\s*trống\s*\d+\s*(?:phòng|ghế|vé)|"
    r"đã\s*đặt\s*(?:chỗ|vé|phòng)\s*thành\s*công|"
    r"xác\s*nhận\s*đặt\s*chỗ\s*thật|"
    r"bảo\s*đảm\s*còn\s*chỗ)",
    re.IGNORECASE,
)
_UNVERIFIED_AVAILABILITY_OR_HOURS_RE = re.compile(
    r"(?:mở\s*cửa\s*từ\s*\d{1,2}\s*(?:h|giờ|:)|"
    r"còn\s*trống\s*\d+\s*(?:phòng|ghế|vé)|"
    r"đã\s*đặt\s*(?:chỗ|vé|phòng)\s*thành\s*công|"
    r"xác\s*nhận\s*đặt\s*chỗ\s*thật|"
    r"bảo\s*đảm\s*còn\s*chỗ)",
    re.IGNORECASE,
)
_COMMON_HALLUCINATED_VENUES: tuple[str, ...] = (
    "ba na hills",
    "cau vang",
    "vinwonders",
    "doi che cau dat",
    "lang cu lan",
    "ho vo cuc",
    "nha tho con ga",
    "thung lung tinh yeu",
)
_ITINERARY_HEADING_RE = re.compile(r"\bngày\s*[1-7]\s*[:\-]", re.IGNORECASE)


def _norm(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.lower())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d")


def _parse_vnd_match(raw_num: str, match_text: str) -> int | None:
    lower = match_text.lower()
    cleaned = raw_num.strip()
    try:
        if "triệu" in lower or re.search(r"\btr\b", lower):
            val = float(cleaned.replace(",", "."))
            return int(round(val * 1_000_000))
        if "nghìn" in lower or "ngàn" in lower or re.search(r"\bk\b", lower):
            val = float(cleaned.replace(",", "."))
            return int(round(val * 1_000))
        digits = re.sub(r"[.,]", "", cleaned)
        if not digits.isdigit():
            return None
        amount = int(digits)
        return amount if amount >= 10_000 else None
    except ValueError:
        return None


def _allowed_vnd_amounts(canvas: JourneyCanvasState) -> set[int]:
    allowed: set[int] = {100_000}  # Authoritative ADORA demo service fee
    for opt in canvas.transport_options:
        allowed.add(opt.illustrative_fare_vnd)
        travelers = canvas.preferences.travelers or 2
        allowed.add(opt.illustrative_fare_vnd * travelers)
        allowed.add(opt.illustrative_fare_vnd * 2)
        allowed.add(opt.illustrative_fare_vnd * 2 * travelers)
    if canvas.budget_estimate:
        if canvas.budget_estimate.estimated_transport_subtotal_vnd is not None:
            allowed.add(canvas.budget_estimate.estimated_transport_subtotal_vnd)
            travelers = canvas.preferences.travelers or 2
            allowed.add(
                canvas.budget_estimate.estimated_transport_subtotal_vnd // max(1, travelers)
            )
        for item in canvas.budget_estimate.items:
            if item.amount_vnd is not None:
                allowed.add(item.amount_vnd)
    for card in canvas.recommendations:
        if card.min_fare_vnd is not None:
            allowed.add(card.min_fare_vnd)
    return allowed


@dataclass
class NarrativeAuditResult:
    text: str
    consistent: bool
    issues: list[str] = field(default_factory=list)
    reconciled: bool = False


def validate_and_reconcile_narrative(
    assistant_text: str,
    canvas: JourneyCanvasState,
    knowledge: Knowledge | None = None,
) -> NarrativeAuditResult:
    """Audit model narrative against authoritative JourneyCanvasState and reconcile mismatches.

    Prevents unverified model-generated prices, wrong day counts, wrong transport mode claims,
    or fabricated itineraries for unsupported destinations from appearing as authoritative advice.
    With `knowledge`, ticket prices and opening hours are compared with the checked data: true ones
    stay, and a sentence with a wrong one is replaced by what ADORA really knows.
    """
    issues: list[str] = []
    cleaned = assistant_text.strip()
    ticket_amounts = grounded_amounts(canvas)
    if knowledge is not None:
        cleaned, ticket_issues, ticket_amounts = remove_false_claims(cleaned, canvas, knowledge)
        issues.extend(ticket_issues)
    norm = _norm(cleaned)

    # 1. Unsupported destination must NEVER contain a fabricated day-by-day schedule
    if (
        canvas.composition is None
        and canvas.preferences.requested_unsupported_destination
        and len(_ITINERARY_HEADING_RE.findall(cleaned)) >= 2
    ):
        issues.append("fabricated_itinerary_for_unsupported_destination")

    # 2. Unverified hotel / entrance ticket price or live availability / operating-hours claim
    price_claim = _HOTEL_OR_TICKET_PRICE_RE if knowledge is None else _HOTEL_PRICE_RE
    other_claim = (
        _UNVERIFIED_AVAILABILITY_OR_HOURS_RE if knowledge is None else _UNVERIFIED_AVAILABILITY_RE
    )
    if price_claim.search(cleaned):
        issues.append("unverified_accommodation_or_ticket_price_claim")
    if other_claim.search(cleaned):
        issues.append("unverified_availability_or_opening_hours_claim")

    # 3. Contradictory VND amount not grounded in modeled transport/budget/service fee
    allowed_amounts = _allowed_vnd_amounts(canvas) | ticket_amounts
    for match in _VND_AMOUNT_RE.finditer(cleaned):
        amount = _parse_vnd_match(match.group(1), match.group(0))
        if amount is None:
            continue
        # Allow tiny rounding tolerance (<= 5%) against any authoritative backend number
        if not any(abs(amount - ref) <= max(5_000, int(ref * 0.05)) for ref in allowed_amounts):
            issues.append(f"unverified_vnd_amount:{amount}")
            break

    # 4. Contradictory day count, ungrounded venue hallucinations, or transport mode mismatch
    if canvas.composition is not None:
        actual_days = len(canvas.composition.days)
        valid_days = {actual_days}
        if canvas.trip_span is not None:
            valid_days.add(canvas.trip_span.total_calendar_days)
        claimed_days = {int(m.group(1)) for m in _DAYS_CLAIM_RE.finditer(cleaned)}
        if claimed_days and not (claimed_days & valid_days):
            issues.append(f"day_count_mismatch:claimed={sorted(claimed_days)}:actual={actual_days}")

        scheduled_norm_names = {
            _norm(v.place.name) for d in canvas.composition.days for v in d.visits
        }
        for venue in _COMMON_HALLUCINATED_VENUES:
            if venue in norm and not any(venue in s for s in scheduled_norm_names):
                issues.append(f"ungrounded_activity_name:{venue}")
                break

        # 5. Contradictory transport mode claim when coach vs flight is explicitly selected
        if canvas.selected_transport is not None:
            mode = canvas.selected_transport.mode
            if mode == "coach" and "may bay" in norm and "xe khach" not in norm:
                issues.append("transport_mode_mismatch:selected=coach")
            elif mode == "flight" and "xe khach" in norm and "may bay" not in norm:
                issues.append("transport_mode_mismatch:selected=flight")

    if not issues:
        return NarrativeAuditResult(text=cleaned, consistent=True, issues=[], reconciled=False)

    # Build authoritative backend summary reconciliation note
    if "fabricated_itinerary_for_unsupported_destination" in issues:
        dest = canvas.preferences.requested_unsupported_destination or "điểm đến này"
        rebuilt = (
            f"ADORA hiện mới có thông tin khám phá về **{dest}**, chưa hỗ trợ xếp lịch trình "
            "chi tiết theo ngày cho khu vực này, nên không tạo lịch trình giả.\n\n"
            "Bạn có thể chọn **Đà Lạt**, **Hà Nội** hoặc **Đà Nẵng – Hội An** "
            "để xếp lịch trình đầy đủ."
        )
        return NarrativeAuditResult(text=rebuilt, consistent=False, issues=issues, reconciled=True)

    # Reconcile factual figures with an authoritative backend summary footer
    summary_bits: list[str] = []
    if canvas.selected_destination and canvas.composition:
        stop_count = sum(len(d.visits) for d in canvas.composition.days)
        start_iso = (
            canvas.composition.composition.request.start_date
            if canvas.composition.composition
            else canvas.preferences.start_date
        )
        date_str = f" (khởi hành {format_date_vi(start_iso)})" if start_iso else ""
        summary_bits.append(
            f"**{canvas.selected_destination.name}** · **{len(canvas.composition.days)} ngày**"
            f"{date_str} · **{stop_count} điểm tham quan**"
        )
    if canvas.selected_transport:
        mode_vi = {
            "flight": "Máy bay (mô phỏng)",
            "coach": "Xe khách (mô phỏng)",
            "local": "Di chuyển nội vùng",
        }.get(canvas.selected_transport.mode, canvas.selected_transport.mode)
        fare_str = f"{canvas.selected_transport.illustrative_fare_vnd:,}".replace(",", ".")
        summary_bits.append(
            f"Phương tiện đang chọn: **{mode_vi}** (tham khảo {fare_str}\u00a0₫/chiều)"
        )
    if (
        canvas.budget_estimate
        and canvas.budget_estimate.estimated_transport_subtotal_vnd is not None
    ):
        sub = f"{canvas.budget_estimate.estimated_transport_subtotal_vnd:,}".replace(",", ".")
        summary_bits.append(
            f"Tạm tính di chuyển mô phỏng: **{sub}\u00a0₫** "
            "(chưa gồm vé tham quan, lưu trú và ăn uống)"
        )

    reconciled_note = (
        "\n\n---\n**Đối chiếu theo Bảng Hành Trình hiện tại:** " + " · ".join(summary_bits) + "."
        if summary_bits
        else ""
    )
    return NarrativeAuditResult(
        text=f"{cleaned}{reconciled_note}",
        consistent=False,
        issues=issues,
        reconciled=True,
    )
