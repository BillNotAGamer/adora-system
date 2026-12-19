"""Server-authoritative Vietnamese date interpretation in Asia/Ho_Chi_Minh timezone."""

from __future__ import annotations

import calendar
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

VN_TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")

_WEEKDAY_VI: dict[int, str] = {
    0: "Thứ Hai",
    1: "Thứ Ba",
    2: "Thứ Tư",
    3: "Thứ Năm",
    4: "Thứ Sáu",
    5: "Thứ Bảy",
    6: "Chủ Nhật",
}


def _norm(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.lower().strip())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d")


def server_today_vn() -> date:
    """Return authoritative current date in Asia/Ho_Chi_Minh."""
    return datetime.now(VN_TIMEZONE).date()


def format_date_vi(iso_date: str | date, *, include_weekday: bool = True) -> str:
    """Format an ISO date unambiguously in Vietnamese (e.g., Thứ Bảy, 12/12/2026)."""
    parsed = date.fromisoformat(iso_date) if isinstance(iso_date, str) else iso_date
    dd_mm_yyyy = parsed.strftime("%d/%m/%Y")
    if not include_weekday:
        return dd_mm_yyyy
    return f"{_WEEKDAY_VI[parsed.weekday()]}, {dd_mm_yyyy}"


def _add_months(year: int, month: int, delta: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta
    return total // 12, (total % 12) + 1


def _last_day_of_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


@dataclass(frozen=True)
class DateResolution:
    status: Literal["none", "resolved", "ambiguous_range", "conflict"]
    iso_date: str | None = None
    range_start_iso: str | None = None
    range_end_iso: str | None = None
    matched_phrase: str | None = None
    clarification_vi: str | None = None
    conflicting_dates: tuple[str, ...] = ()


def _parse_explicit_dates(norm_text: str, ref: date) -> list[date]:
    found: list[date] = []

    # 1. ISO YYYY-MM-DD
    for m in re.finditer(r"\b(20[23]\d)-(0?[1-9]|1[0-2])-(0?[1-9]|[12]\d|3[01])\b", norm_text):
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if d not in found:
                found.append(d)
        except ValueError:
            continue

    # 2. DD/MM/YYYY or DD-MM-YYYY
    for m in re.finditer(
        r"\b(0?[1-9]|[12]\d|3[01])[/\-](0?[1-9]|1[0-2])[/\-](20[23]\d)\b", norm_text
    ):
        try:
            d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            if d not in found:
                found.append(d)
        except ValueError:
            continue

    # 3. Vietnamese "ngay DD thang MM (nam YYYY)"
    for m in re.finditer(
        r"\bngay\s+(0?[1-9]|[12]\d|3[01])\s+thang\s+(0?[1-9]|1[0-2])(?:\s+nam\s+(20[23]\d))?\b",
        norm_text,
    ):
        day_i = int(m.group(1))
        month_i = int(m.group(2))
        year_i = int(m.group(3)) if m.group(3) else ref.year
        if not m.group(3) and (month_i, day_i) < (ref.month, ref.day):
            year_i += 1
        try:
            d = date(year_i, month_i, day_i)
            if d not in found:
                found.append(d)
        except ValueError:
            continue

    # 4. Short DD/MM (only when not part of DD/MM/YYYY already matched)
    scrubbed = re.sub(
        r"\b(0?[1-9]|[12]\d|3[01])[/\-](0?[1-9]|1[0-2])[/\-](20[23]\d)\b", " ", norm_text
    )
    for m in re.finditer(r"\b(0?[1-9]|[12]\d|3[01])/(0?[1-9]|1[0-2])\b", scrubbed):
        day_i = int(m.group(1))
        month_i = int(m.group(2))
        year_i = ref.year
        if (month_i, day_i) < (ref.month, ref.day):
            year_i += 1
        try:
            d = date(year_i, month_i, day_i)
            if d not in found:
                found.append(d)
        except ValueError:
            continue

    return found


def resolve_vietnamese_date(
    text: str,
    *,
    reference_date: date | None = None,
) -> DateResolution:
    """Resolve explicit or relative Vietnamese travel start dates using Asia/Ho_Chi_Minh date.

    - Definite dates (hôm nay, ngày mai, ngày kia, cuối tuần này, explicit dates) resolve cleanly.
    - Range phrases (cuối tháng này, tháng sau, đầu tháng sau, giữa tháng này) return
      `ambiguous_range` with a concrete clarification question instead of guessing silently.
    - Multiple conflicting explicit dates return `conflict` and request confirmation.
    """
    ref = reference_date or server_today_vn()
    norm = _norm(text)

    explicit = _parse_explicit_dates(norm, ref)
    if len(explicit) >= 2:
        # Check if user explicitly wrote a range ("tu X den Y") vs conflicting start dates
        is_start_end_range = bool(
            re.search(r"\btu\s+(?:ngay\s+)?\d{1,2}.*?\b(?:den|toi)\s+(?:ngay\s+)?\d{1,2}", norm)
        )
        if not is_start_end_range or len(explicit) > 2:
            isos = tuple(d.isoformat() for d in explicit[:3])
            labels = ", ".join(format_date_vi(d, include_weekday=False) for d in explicit[:3])
            return DateResolution(
                status="conflict",
                conflicting_dates=isos,
                clarification_vi=(
                    f"ADORA thấy bạn nhắc tới nhiều ngày khác nhau ({labels}). "
                    "Bạn muốn khởi hành chính xác vào ngày nào để ADORA khớp lịch trình?"
                ),
            )
        # Valid "từ X đến Y" uses the earlier date as explicit start_date
        chosen = min(explicit)
        return DateResolution(
            status="resolved",
            iso_date=chosen.isoformat(),
            matched_phrase=f"{format_date_vi(chosen, include_weekday=False)}",
        )

    if len(explicit) == 1:
        chosen = explicit[0]
        return DateResolution(
            status="resolved",
            iso_date=chosen.isoformat(),
            matched_phrase=format_date_vi(chosen, include_weekday=False),
        )

    # Definite relative phrases
    if re.search(r"\bhom\s+nay\b", norm):
        return DateResolution(
            status="resolved",
            iso_date=ref.isoformat(),
            matched_phrase="hôm nay",
        )

    if re.search(r"\bngay\s+mai\b", norm):
        target = ref + timedelta(days=1)
        return DateResolution(
            status="resolved",
            iso_date=target.isoformat(),
            matched_phrase="ngày mai",
        )

    if re.search(r"\bngay\s+kia\b", norm):
        target = ref + timedelta(days=2)
        return DateResolution(
            status="resolved",
            iso_date=target.isoformat(),
            matched_phrase="ngày kia",
        )

    if re.search(r"\bcuoi\s+tuan\s+nay\b", norm):
        # Saturday of current week; if already Sunday (6), resolve to today (Sunday)
        days_until_sat = (5 - ref.weekday()) % 7
        target = ref if ref.weekday() == 6 else ref + timedelta(days=days_until_sat)
        return DateResolution(
            status="resolved",
            iso_date=target.isoformat(),
            matched_phrase="cuối tuần này",
        )

    if re.search(r"\bcuoi\s+tuan\s+sau\b", norm):
        days_until_next_sat = ((5 - ref.weekday()) % 7) + 7
        if ref.weekday() == 5:
            days_until_next_sat = 7
        elif ref.weekday() == 6:
            days_until_next_sat = 6
        target = ref + timedelta(days=days_until_next_sat)
        return DateResolution(
            status="resolved",
            iso_date=target.isoformat(),
            matched_phrase="cuối tuần sau",
        )

    # Ambiguous range phrases — DO NOT silently guess a random date!
    if re.search(r"\bcuoi\s+thang\s+nay\b", norm):
        last_day = _last_day_of_month(ref.year, ref.month)
        window_start_day = max(ref.day, max(1, last_day - 6))
        start_d = date(ref.year, ref.month, window_start_day)
        end_d = date(ref.year, ref.month, last_day)
        if start_d == end_d:
            # Already on the very last day of the month -> definite!
            return DateResolution(
                status="resolved",
                iso_date=end_d.isoformat(),
                matched_phrase="cuối tháng này",
            )
        return DateResolution(
            status="ambiguous_range",
            range_start_iso=start_d.isoformat(),
            range_end_iso=end_d.isoformat(),
            matched_phrase="cuối tháng này",
            clarification_vi=(
                f"“Cuối tháng này” nằm trong khoảng từ "
                f"{format_date_vi(start_d, include_weekday=False)} đến "
                f"{format_date_vi(end_d, include_weekday=False)}. "
                "Bạn dự định khởi hành đúng ngày nào trong khoảng này?"
            ),
        )

    if re.search(r"\b(?:dau|giua|cuoi)?\s*thang\s+sau\b", norm):
        ny, nm = _add_months(ref.year, ref.month, 1)
        last_day = _last_day_of_month(ny, nm)
        if "dau thang sau" in norm:
            start_d, end_d = date(ny, nm, 1), date(ny, nm, min(10, last_day))
            phrase = "đầu tháng sau"
        elif "giua thang sau" in norm:
            start_d, end_d = date(ny, nm, 11), date(ny, nm, min(20, last_day))
            phrase = "giữa tháng sau"
        elif "cuoi thang sau" in norm:
            start_d, end_d = date(ny, nm, max(21, last_day - 6)), date(ny, nm, last_day)
            phrase = "cuối tháng sau"
        else:
            start_d, end_d = date(ny, nm, 1), date(ny, nm, last_day)
            phrase = "tháng sau"
        return DateResolution(
            status="ambiguous_range",
            range_start_iso=start_d.isoformat(),
            range_end_iso=end_d.isoformat(),
            matched_phrase=phrase,
            clarification_vi=(
                f"“{phrase.capitalize()}” rơi vào khoảng "
                f"{format_date_vi(start_d, include_weekday=False)} – "
                f"{format_date_vi(end_d, include_weekday=False)}. "
                "Bạn muốn chọn ngày khởi hành cụ thể nào?"
            ),
        )

    return DateResolution(status="none")
