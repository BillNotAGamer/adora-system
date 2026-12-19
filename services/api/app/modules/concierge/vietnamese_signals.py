"""Whole-word, negation-aware matching for the fallback parser's Vietnamese signals.

`norm` arguments have their diacritics stripped; `spoken` arguments are the text as typed, in
NFC. Where stripping merges unrelated words ("hàn" and "HAN", "thuê" and "Huế", "hồ" and "họ",
"mây bay" and "máy bay"), match `spoken`: the accented spelling or a genuinely unaccented one.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

# --- Whole words ----------------------------------------------------------------------------


def as_typed(text: str) -> str:
    return unicodedata.normalize("NFC", text.strip())


def mentions(text: str, *phrases: str) -> bool:
    """Whole-word match: "ho" must not match inside "hoa", nor "di xe" inside "di xem"."""
    return re.search(rf"\b(?:{'|'.join(map(re.escape, phrases))})\b", text) is not None


# Place names that become everyday words once diacritics are stripped ("thuê", "hoa huệ" or
# "Huế"; "tính giá lại" or "Gia Lai"), keyed by stripped name.
_PLACE_SPELLINGS = {"hue": r"huế|hue", "gia lai": r"gia lai"}


def mentions_place(spoken: str, norm: str, name: str) -> bool:
    spelling = _PLACE_SPELLINGS.get(name)
    if spelling:
        return re.search(rf"\b(?:{spelling})\b", spoken.lower()) is not None
    return mentions(norm, name)


# --- Origin ---------------------------------------------------------------------------------

_HCM = r"(?:tp\.?\s*hcm|tphcm|hcm|sai gon|saigon|(?:tp\.?\s*|thanh pho\s+)?ho chi minh)"
_HANOI = r"(?:ha noi|hanoi)"
_DANANG = r"(?:da nang|danang)"
_DALAT = r"(?:da lat|dalat)"
_FROM = r"(?<!thu )\btu"  # "từ", not "thứ tư"

# "xuất phát từ Hà Nội" names an origin, so it must not also read as the destination.
ORIGIN_PHRASE = rf"(?:\bxuat phat\s+)?{_FROM}\s+(?:{_HCM}|{_HANOI}|{_DANANG}|{_DALAT})\b"

_DEPARTURE_CITY = (
    ("SGN", rf"{_FROM}\s+{_HCM}\b|\bxuat phat tu tp\b(?!\.?\s*(?:{_DANANG}|{_HANOI}|{_DALAT}))"),
    ("HAN", rf"{_FROM}\s+{_HANOI}\b"),
    ("DAD", rf"{_FROM}\s+{_DANANG}\b"),
    ("DLI", rf"{_FROM}\s+{_DALAT}\b"),
)
_STAYING_CITY = (  # "ở Hà Nội 3 ngày" is a stay at the destination
    ("SGN", rf"\bo\s+{_HCM}\b"),
    ("HAN", rf"\bo\s+{_HANOI}\b(?!\s+(?:khoang\s+|trong\s+)?\d+\s*(?:ngay|dem)\b)"),
)

# "han" and "dad" are ordinary words, so an airport code counts only after a departure word or
# when typed in capitals. "sgn" collides with nothing.
_CODE_AFTER_FROM = re.compile(
    r"\b(?:từ|tu|from)\s+(?:(?:sân bay|san bay)\s+)?(sgn|han|dad|dli)\b(?!\s+(?:quoc|che)\b)"
)
_BARE_CODE = re.compile(r"\b(SGN|HAN|DAD|DLI|[Ss]gn)\b")
_ARRIVAL_LEAD = re.compile(
    r"\b(?:đến|den|tới|toi|vào|vao|ra|về|ve|đi|di|sang|to)\s+(?:(?:sân bay|san bay)\s+)?$"
)


def detect_origin(spoken: str, norm: str) -> str | None:
    """Departure wording wins over "ở <city>", which wins over a bare airport code."""
    for code, pattern in _DEPARTURE_CITY:
        if re.search(pattern, norm):
            return code
    after_from = _CODE_AFTER_FROM.search(spoken.lower())
    if after_from:
        return after_from.group(1).upper()
    for code, pattern in _STAYING_CITY:
        if re.search(pattern, norm):
            return code
    for match in _BARE_CODE.finditer(spoken):
        if not _ARRIVAL_LEAD.search(spoken[: match.start()].lower()):
            return match.group(1).upper()
    return None


# --- Transport ------------------------------------------------------------------------------

# A negator only counts when it governs the transport phrase through filler verbs, so
# "không gian yên tĩnh, đi máy bay" stays positive.
_DOUBLE_NEGATION = re.compile(
    r"\b(?:khong|ko|chang)\s+(?:he\s+)?(?:ngai|so|tranh|han che)\b"  # "không ngại đi máy bay"
)
_NEGATOR = (
    r"(?:(?<!hang )khong|ko|tranh|ngai|so(?! chuyen bay)|han che|thay vi|thay cho"
    r"|chang(?=\s+(?:muon|thich|di)\b)"  # not "chặng bay"
    r"|dung(?:\s+co)?(?=\s+(?:chon|di|bay|dat|cho)\b))"  # "đừng", not "dùng máy bay"
)
_ANY_MODE = r"(?:may bay|chuyen bay|hang khong|xe khach|xe giuong nam|limousine|tau(?: hoa| lua)?)"
_FILLER = (
    r"(?:(?:muon|thich|can|phai|di chuyen|su dung|di|chon|dat|mua|bang|ve|duong"
    rf"|cho(?: toi| minh)?)\s+|{_ANY_MODE}\s+(?:hay|hoac|va|lan)\s+)*"  # "tàu hay xe khách"
)
# "không đi máy bay đêm" rejects a time slot, not the mode.
_TIME_SLOT = r"(?!\s+(?:qua som|som|dem|khuya|sang som|noi chuyen|qua canh)\b)"
# "đi xe máy", "đi xe đạp", "đi xe 4 chỗ" and the like are not coaches.
_NOT_COACH = r"(?!\s+(?:may|dap|om|rieng|dien|hoi|con|\d+)\b)"

_FLIGHT_TARGET = (
    rf"(?:(?:may bay|chuyen bay|hang khong){_TIME_SLOT}"
    r"|(?:(?<=muon )|(?<=thich ))bay"
    r"(?!\s+(?:thang|gio|ngay|nguoi|dem|ban|khach|trieu)\b))"
)
_COACH_TARGET = (
    r"(?:xe khach(?!\s+san\b)|xe giuong nam|limousine|duong bo"
    rf"|di xe{_NOT_COACH}){_TIME_SLOT}"
)


def _rejection(target: str) -> re.Pattern[str]:
    return re.compile(
        rf"\b(?:{_NEGATOR}\s+{_FILLER}{target}"
        rf"|bo\s+{target}"
        rf"|{target}\s+thi\s+(?:(?:minh|toi|em)\s+)?(?:khong|thoi)(?=\s*(?:$|[.,;!?])))"
    )


_FLIGHT_REJECTED = _rejection(_FLIGHT_TARGET)
_COACH_REJECTED = _rejection(_COACH_TARGET)

# Positive mentions run on the typed text: "mây bay", "bảy tháng" and "đi xem" are not modes.
_FLIGHT_MENTIONED = re.compile(
    r"\b(?:máy bay|may bay|bay thẳng|bay thang|hàng không|hang khong|chuyến bay|chuyen bay)\b"
)
_COACH_MENTIONED = re.compile(
    r"\b(?:xe khách(?!\s+sạn\b)|xe khach(?!\s+san\b)|đường bộ|duong bo|limousine"
    r"|xe giường nằm|xe giuong nam"
    r"|(?:đi|di) xe(?!\s+(?:máy|may|đạp|dap|ôm|om|riêng|rieng|điện|dien|hơi|hoi|con|\d+)\b))\b"
)


def transport_signals(
    spoken: str, norm: str, *, avoid_flight: bool, avoid_coach: bool = False
) -> dict[str, Any]:
    """Flight and coach preference from one message; a rejected mode is never preferred.

    `avoid_flight` and `avoid_coach` are the traveller's standing refusals. Refusing both leaves
    only "local": no plane or coach may then be chosen for them.
    """
    stripped = _DOUBLE_NEGATION.sub(" ", norm)
    typed = spoken.lower()
    coach_rejected = _COACH_REJECTED.search(stripped) is not None

    if _FLIGHT_REJECTED.search(stripped):
        mode = "local" if coach_rejected or avoid_coach else "coach"
        return {"avoid_flight": True, "preferred_transport_mode": mode}
    if coach_rejected:
        if _FLIGHT_MENTIONED.search(typed):
            return {"avoid_flight": False, "preferred_transport_mode": "flight"}
        # Flying is the only other intercity mode, unless the traveller already ruled it out.
        return {"preferred_transport_mode": "local" if avoid_flight else "flight"}
    if _COACH_MENTIONED.search(typed):
        return {"preferred_transport_mode": "coach"}
    if _FLIGHT_MENTIONED.search(typed):
        return {"avoid_flight": False, "preferred_transport_mode": "flight"}
    return {}


def coach_refused_earlier(messages: list[tuple[str, str]]) -> bool:
    """Whether the latest word on coaches, in earlier `(spoken, norm)` messages, was a refusal."""
    for spoken, norm in reversed(messages):
        if _COACH_REJECTED.search(_DOUBLE_NEGATION.sub(" ", norm)):
            return True
        if _COACH_MENTIONED.search(spoken.lower()):
            return False
    return False
