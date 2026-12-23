"""Destination, party, duration and money wording in one Vietnamese message.

`norm` is the lower-case, diacritics-free form of the message. Durations and party sizes expect
it to be built from `with_digits(spoken)`, because "bảy ngày" and "bay ngày 5" only differ there.
Anything that can be read two ways is reported as unclear so the assistant asks instead of acting.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from app.modules.concierge.vietnamese_signals import mentions_place
from app.modules.demo_planning import regions

# Every spelling of a planning region, longest first so "Hà Giang" never hides inside another name.
_NAMES: dict[str, str] = {word: key for word, key in regions.spoken_names() if key in regions.READY}
# Words that mean something else without their accents: "hoa huệ", "trí huệ" are not Huế.
_NOT_AFTER = {"hue": r"(?<!hoa )(?<!tri )"}
_ANY_CLUSTER = "(?:" + "|".join(_NOT_AFTER.get(word, "") + re.escape(word) for word in _NAMES) + ")"
# The largest departure city: named beside another place, it is where the trip starts.
_HOME_CITY = "hochiminh"

# --- Negation -------------------------------------------------------------------------------

# "không thích nơi đông đúc, đi Đà Lạt" must not turn down Đà Lạt: a refusal stays in its clause.
_CLAUSE_BREAK = re.compile(
    r"[,.;:!?\n]|\b(?:nhung|ma|nen|roi|(?<!thay )vi|chi|(?:chuyen|doi|qua)\s+(?:sang|qua|thanh))\b"
)
_FILLER_WORDS = (
    r"(?:he|con|muon|thich|can|phai|di|du lich|den|toi|ghe|tham|choi|o|chon|lay|ve|vao|ra|sang|lam"
    r"|thanh pho|tp|khu|vung|noi|cho|cum|diem|diem den|lich trinh|cac|nhung|xem|an|qua)"
)
_REFUSAL_BEFORE = re.compile(
    r"(?:^|\s)(?:(?:khong|ko|chang|tranh|ngai|ghet|chan|bo|huy|tru|ngoai tru|thay vi|thay cho)"
    rf"|dung(?=\s+(?:di|den|chon|ghe|lay|qua)\b))(?:\s+{_FILLER_WORDS})*\s*$"
)
_DOUBLE_NEGATIVE = re.compile(r"(?:khong|ko|chang)\s+(?:he\s+)?(?:ngai|ghet|chan|tranh|bo|chi)\b")
# "Đà Nẵng thì không", but not "đi Đà Nẵng không?" or "Đà Nẵng thôi".
_REFUSAL_AFTER = re.compile(
    r"^\s*thi\s+(?:(?:minh|toi|em)\s+)?(?:khong|thoi|ko)(?:\s+(?:di|thich|muon))?\s*(?:$|[,.;!])"
)
_SAME_LIST = re.compile(r"^\s*(?:va|hay|hoac|lan|voi|cung|[-–/&])?\s*(?:ca\s+)?$")


def is_refused(norm: str, start: int) -> bool:
    """Whether a "không", "tránh", "bỏ"... governs the words that begin at `start`."""
    before = _CLAUSE_BREAK.split(norm[:start])[-1]
    if _DOUBLE_NEGATIVE.search(before):
        return False
    return _REFUSAL_BEFORE.search(before) is not None


# --- Destination ----------------------------------------------------------------------------


@dataclass
class DestinationReading:
    chosen: str | None = None
    refused: list[str] = field(default_factory=list)
    unclear: list[str] = field(default_factory=list)  # several places, no stated preference


# "chuyến bay từ Hà Nội sang Đà Nẵng" typed without accents names a flight, not a change.
_MOVE_FROM_TO = re.compile(
    rf"\b(?:chuyen|doi|thay)\s+(?:(?!bay\b|xe\b|tau\b|di\b)\w+\s+){{0,3}}?(?:tu\s+)?({_ANY_CLUSTER})"
    rf"\s+(?:sang|qua|thanh|bang)\s+({_ANY_CLUSTER})\b"
)
_MOVE_TO = re.compile(
    r"\b(?:(?:chuyen|doi)\s+(?:\w+\s+){0,3}?(?:sang|qua|thanh|toi|den|ve)|thay bang|chon lai)\s+"
    rf"(?:di\s+)?({_ANY_CLUSTER})\b"
)
_INSTEAD_OF = re.compile(
    rf"\b({_ANY_CLUSTER})\s+(?:thay vi|thay cho|chu khong(?: phai| di)*)\s+"
    rf"(?:di\s+)?({_ANY_CLUSTER})\b"
)
_GOING_HOME = re.compile(r"\b(?:ve|quay ve|tro ve|khu hoi)\s+(?:lai\s+)?$")
_STAYING_THERE = re.compile(r"\bo\s+(?:tp\.?\s*|thanh pho\s+)?$")
# "Mình ở Hà Nội" says where someone lives; "ở Hà Nội 3 ngày" says where they want to go.
_LIVING_THERE = re.compile(
    r"\b(?:minh|toi|em|bon minh|tui minh|chung toi|nha|gia dinh|song|dang)\s+o\s+"
    r"(?:tp\.?\s*|thanh pho\s+)?$"
)
# "như Sài Gòn", "đông hơn Hà Nội" compare with a place nobody asked to visit.
_COMPARED_WITH = re.compile(r"\b(?:nhu|giong|hon)\s+(?:o\s+)?$")
_STAY_LENGTH = re.compile(r"^\s*(?:khoang\s+|trong\s+)?\d+\s*(?:ngay|dem)\b")


def _cluster_of(name: str) -> str:
    return _NAMES[name]


def names_a_move(norm: str) -> bool:
    """ "Đổi từ Hà Nội sang Đà Lạt": the city after "từ" is the old destination, not an origin."""
    return _MOVE_FROM_TO.search(norm) is not None


def read_destination(dest_norm: str) -> DestinationReading:
    """`dest_norm` is the normalized message without its departure phrase ("từ Hà Nội")."""
    reading = DestinationReading()
    move = _MOVE_FROM_TO.search(dest_norm)
    if move:
        reading.chosen, left = _cluster_of(move.group(2)), _cluster_of(move.group(1))
        reading.refused = [left] if left != reading.chosen else []
        return reading
    swap = _INSTEAD_OF.search(dest_norm)
    if swap:
        reading.chosen, left = _cluster_of(swap.group(1)), _cluster_of(swap.group(2))
        reading.refused = [left] if left != reading.chosen else []
        return reading

    wanted: list[tuple[str, bool]] = []  # cluster, and whether it may only be "home"
    refused: list[str] = []
    previous: tuple[int, bool] | None = None
    for match in re.finditer(rf"\b{_ANY_CLUSTER}\b", dest_norm):
        cluster = _cluster_of(match.group(0))
        no = is_refused(dest_norm, match.start()) or bool(
            _REFUSAL_AFTER.search(dest_norm[match.end() :])
        )
        if not no and previous and previous[1]:
            # "không thích Đà Nẵng hay Đà Lạt": the refusal covers the whole list.
            no = _SAME_LIST.match(dest_norm[previous[0] : match.start()]) is not None
        previous = (match.end(), no)
        before = dest_norm[: match.start()]
        if _COMPARED_WITH.search(before):
            continue
        if no:
            refused.append(cluster)
        else:
            staying = _STAY_LENGTH.match(dest_norm[match.end() :]) is not None
            if _LIVING_THERE.search(before) and not staying:
                continue
            home = bool(_GOING_HOME.search(before) or _STAYING_THERE.search(before))
            wanted.append((cluster, home and not staying))

    moved = _MOVE_TO.search(dest_norm)
    if moved and not is_refused(dest_norm, moved.start(1)):
        reading.chosen = _cluster_of(moved.group(1))
    else:
        places = list(dict.fromkeys(c for c, _ in wanted))
        if len(places) > 1 and _HOME_CITY in places:
            places.remove(_HOME_CITY)
            wanted = [(c, home) for c, home in wanted if c != _HOME_CITY]
        if len(places) > 1:
            places = list(dict.fromkeys(c for c, home in wanted if not home)) or places
        if len(places) == 1:
            reading.chosen = places[0]
        else:
            reading.unclear = places
    reading.refused = [c for c in dict.fromkeys(refused) if c != reading.chosen]
    if reading.chosen is not None and reading.chosen in refused and not moved:
        # "Không thích Đà Nẵng, nhưng Hội An thì được" and similar: both views of one area.
        reading.unclear, reading.chosen = [reading.chosen], None
    return reading


def refused_earlier(dest_norms: Iterable[str]) -> list[str]:
    """Destinations turned down in earlier messages and not chosen again since."""
    refused: list[str] = []
    for norm in dest_norms:
        reading = read_destination(norm)
        refused = [c for c in refused if c != reading.chosen and c not in reading.unclear]
        refused += [c for c in reading.refused if c not in refused]
    return refused


def unsupported_origin(spoken: str, norm: str, names: Iterable[tuple[str, str]]) -> str | None:
    """Departure city ADORA has no routes from. `names` holds (normalized, display) pairs."""
    for match in re.finditer(r"(?<!thu )\btu\s+(?:tp\.?\s*|thanh pho\s+|tinh\s+)?", norm):
        rest = norm[match.end() :]
        for key, display in names:
            if re.match(rf"{re.escape(key)}\b", rest) and mentions_place(spoken, norm, key):
                return display
    return None


# --- Numbers --------------------------------------------------------------------------------

_WORD_NUMBERS = {
    **{"một": 1, "mot": 1, "hai": 2, "ba": 3, "bốn": 4, "bon": 4, "năm": 5, "sáu": 6},
    **{"bảy": 7, "tám": 8, "chín": 9, "chin": 9, "mười": 10},
}  # unaccented "nam", "sau", "bay", "tam" are everyday words ("bay ngày 5"), so they do not count
_COUNTED = (
    r"ngày(?!\s*\d)|ngay(?!\s*\d)|tuần|tuan|người|nguoi|khách|khach|bạn|ban|bé|be|em bé|em be|trẻ"
    r"|tre|cháu|chau|đứa|dua|con|vợ chồng|vo chong"
)
_COUNT_WORD = re.compile(rf"\b({'|'.join(_WORD_NUMBERS)})(?=\s+(?:{_COUNTED})\b)")
_NUMBER = r"(\d{1,2})"


def with_digits(spoken: str) -> str:
    """Spelled-out counts as digits: "ba ngày" becomes "3 ngày"."""
    return _COUNT_WORD.sub(lambda m: str(_WORD_NUMBERS[m.group(1)]), spoken.lower())


# --- Duration -------------------------------------------------------------------------------

# Not "2 ngày nữa", "sau 3 ngày", "ngày 5" or "tháng 5 ngày 3".
_DAYS = re.compile(
    rf"(?<!sau )(?<!ngay )(?<!thang )(?<![\d/.-])\b{_NUMBER}\s*ngay\b"
    r"(?!\s+(?:nua|sau|toi|mai|truoc)\b)(?!\s*\d)"
)


def duration_signals(norm: str, current_days: int | None) -> dict[str, Any]:
    if re.search(r"\b(?:nua|1/2)\s+ngay\b(?!\s+(?:dau|sau|cuoi)\b)", norm):
        return {"short_trip": "half_day"}
    change = re.search(rf"\b(them|bot|giam|keo dai them)\s+{_NUMBER}\s*ngay\b", norm)
    if change:
        step = int(change.group(2))
        base = current_days or 3
        target = base - step if change.group(1) in {"bot", "giam"} else base + step
        return {"days": target} if 2 <= target <= 7 else {"days_out_of_range": target}
    for match in _DAYS.finditer(norm):
        if is_refused(norm, match.start()):
            continue
        days = int(match.group(1))
        if days == 1:
            return {"short_trip": "one_day"}
        return {"days": days} if days <= 7 else {"days_out_of_range": days}
    if re.search(r"\b1\s+tuan\b(?!\s+(?:nua|sau|toi)\b)", norm):
        return {"days": 7}
    return {}


# --- Party ----------------------------------------------------------------------------------

MAX_PARTY = 12
_PER_PERSON = r"(?:moi|mot|1|/|tren)\s*(?:nguoi|khach)"
_ADULTS = re.compile(rf"\b{_NUMBER}\s*(?:nguoi\s+lon|ng\s*lon|nl)\b")
_CHILDREN = re.compile(
    rf"\b{_NUMBER}\s*(?:em\s+be|be|tre(?:\s+(?:em|nho))?|chau|dua(?:\s+(?:tre|nho|con))?"
    r"|con(?:\s+nho)?)\b(?!\s+(?:duong|song|so|suoi|pho)\b)"
)
_CHILD_AGES = re.compile(
    r"\b(?:em\s+be|be|tre(?:\s+(?:em|nho))?|chau|con(?:\s+nho)?)\b\D{0,12}?"
    r"(\d{1,2}(?:\s*(?:tuoi)?\s*(?:,|va)\s*(?:(?:\d\s+)?be\s+)?\d{1,2})*)\s*tuoi\b"
)
_PEOPLE = re.compile(rf"\b{_NUMBER}\s*(?:nguoi|khach|ban)\b(?!\s+(?:do|bay)\b)")


def child_ages(norm: str) -> list[int]:
    """Ages the traveller gave: "1 bé 6 tuổi", "2 bé 5 và 8 tuổi", "2 bé 5 tuổi" (both five)."""
    ages: list[int] = []
    for match in _CHILD_AGES.finditer(norm):
        told = [int(n) for n in re.findall(r"\d{1,2}(?!\s*be\b)", match.group(1))]
        count = re.search(r"(\d{1,2})\s*$", norm[: match.start()])
        if len(told) == 1 and count and 1 < int(count.group(1)) <= MAX_PARTY:
            told *= int(count.group(1))
        ages.extend(told)
    return ages if all(age <= 17 for age in ages) else []


def party_signals(norm: str, current: int | None) -> dict[str, Any]:
    """Total travelers, adults and children together."""
    text = re.sub(rf"\b{_PER_PERSON}\b", " ", norm) if re.search(_MONEY, norm) else norm

    def result(total: int) -> dict[str, Any]:
        if 1 <= total <= MAX_PARTY:
            return {"travelers": total}
        return {"travelers_out_of_range": total}

    change = re.search(
        rf"\b(them|bot)\s+{_NUMBER}\s*(?:nguoi|khach|ban|be|em be|tre|chau|con)\b",
        text,
    )
    if change and current is not None:
        step = int(change.group(2))
        return result(current + (step if change.group(1) == "them" else -step))

    adults = sum(int(m.group(1)) for m in _ADULTS.finditer(text))
    couple = re.search(r"\b(?:vo chong|cap doi|couple)\b", text) is not None
    parents = re.search(r"\b(?:bo me|ba me|cha me)\b", text) is not None
    if not adults and (couple or parents):
        adults = 2
    children = sum(int(m.group(1)) for m in _CHILDREN.finditer(text))
    if adults:
        return result(adults + children)

    people = _PEOPLE.search(text)
    if people:
        total = int(people.group(1))
        together = text[: people.start()]
        if re.search(
            r"\b(?:voi|cung)\s*$", together
        ):  # "đi với 2 người bạn" leaves out the speaker
            total += 1
        elif children and not re.search(r"\b(?:co|gom|trong do|ke ca)\b", text[people.end() :]):
            total += children
        return result(total)
    if re.search(r"\b(?:mot minh|1 minh|di minh|solo)\b", text):
        return {"travelers": 1}
    if children:
        return {"ask_party": f"{children} bé"}  # how many adults go along was not said
    if current is None and re.search(r"\bgia dinh\b", text):
        return {"ask_party": "gia đình"}
    return {}


# --- Money ----------------------------------------------------------------------------------

_MONEY = (
    r"(?<![\d.,])(?:(?P<mil>\d{1,3}(?:[.,]\d{1,2})?)\s*(?:trieu|tr|cu|củ)(?:\s*(?P<rest>\d)(?!\d)|"
    r"\s+(?P<half>ruoi))?\b|(?P<thousand>\d{3,6})\s*(?:k|nghin|ngan)\b"
    r"|(?P<full>\d{1,3}(?:[.,]\d{3}){2,3}|\d{7,9})(?:\s*(?:d|dong|vnd|₫))?)"
)


def money_signals(norm: str, travelers: int | None) -> dict[str, Any]:
    """Stated budget in dong for the whole group, or an open question about what it covers."""
    matches = list(re.finditer(_MONEY, norm))
    if not matches:
        return {}
    match = matches[-1]  # "10 - 15 triệu": the upper end is the limit
    if match["mil"]:
        amount = float(match["mil"].replace(",", ".")) * 1_000_000
        if match["rest"]:
            amount += int(match["rest"]) * 100_000
        elif match["half"]:
            amount += 500_000
    elif match["thousand"]:
        amount = int(match["thousand"]) * 1_000
    else:
        amount = int(re.sub(r"\D", "", match["full"]))
    total = int(amount)
    if total < 100_000:
        return {}
    if re.match(rf"\s*{_PER_PERSON}", norm[match.end() :]) or re.search(
        r"\bmoi nguoi\s*(?:la|khoang|tam)?\s*$", norm[: match.start()]
    ):
        if travelers is None:
            return {"budget_per_person_vnd": total}
        total *= travelers
    return {"budget_vnd": total}
