"""Admission prices and visiting hours: the one place that reads, words and counts them.

The committed file holds one researched record per published sight. `None` always means "nobody
could confirm this", never zero. Region pages, the planner, the assistant, quotes and the paid
dossier all read this module, so a sight cannot cost one amount on one screen and another elsewhere.

Prices come in three strengths:
- `official`: a fee decision, the operator or a public authority says so, and it is recent;
- `reported`: recent press or travel guides say so;
- `historical`: an older figure, shown with its year and never added to a total.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.modules.demo_planning.dataset import VERIFIED_BATCH, canonical_sha256
from app.modules.demo_planning.smart_schemas import TicketEstimate, TicketLine, TicketStop

if TYPE_CHECKING:
    from app.modules.demo_planning.schemas import ReferenceResult

VISITING_FILE = (
    Path(__file__).resolve().parents[5] / "data/verified-attractions/visiting-info-v1.json"
)
VISITING_VERSION = "adora-visiting-info-v1"

Basis = Literal["official", "reported", "historical"]
Window = tuple[int, int, int]  # opens, last moment to arrive, closes; minutes of the day

# Public holidays on which Vietnamese sights publish their own prices and hours. Tết and the Hùng
# Kings' day follow the lunar calendar, so each covered year is listed instead of computed.
HOLIDAYS = frozenset(
    {
        *(f"{year}-{day}" for year in range(2026, 2031) for day in ("01-01", "04-30", "05-01")),
        *(f"{year}-09-02" for year in range(2026, 2031)),
        *(f"2026-02-{day:02d}" for day in range(16, 21)),
        "2026-04-26",
        *(f"2027-02-{day:02d}" for day in range(5, 10)),
        "2027-04-16",
        *(f"2028-01-{day:02d}" for day in range(25, 30)),
        "2028-04-04",
    }
)
WEEKDAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật")
DAY_LABELS = {
    "weekday": "ngày thường",
    "weekend": "cuối tuần",
    "holiday": "ngày lễ",
    "weekend_holiday": "cuối tuần và ngày lễ",
    "season": "theo mùa",
}
WHO_LABELS = {
    "adult": "Người lớn",
    "child": "Trẻ em",
    "student": "Học sinh, sinh viên",
    "senior": "Người cao tuổi",
    "all": "Mỗi khách",
    "other": "Đối tượng khác",
}
BASIS_LABELS: dict[Basis, str] = {
    "official": "Theo nơi quản lý hoặc cơ quan nhà nước",
    "reported": "Tham khảo từ báo chí, cẩm nang du lịch",
    "historical": "Thông tin cũ, có thể đã đổi",
}
UNKNOWN_PRICE = "Chưa xác nhận được giá vé"
UNKNOWN_HOURS = "Chưa xác nhận được giờ mở cửa"
UNKNOWN_NOTICE = (
    "ADORA chưa tìm được thông tin đủ tin cậy về giá vé và giờ mở cửa nơi này. "
    "Hãy hỏi nơi quản lý trước khi đi."
)
PARTY_NOTE = (
    "Vé người lớn tính theo giá cho khách Việt Nam. Trẻ em chỉ được tính khi nơi bán vé công bố "
    "mức giá cho đúng độ tuổi."
)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Tariff(Record):
    ticket_vi: str
    scope: Literal["entry", "combo", "service"]
    who: Literal["adult", "child", "student", "senior", "all", "other"]
    nationality: Literal["any", "vn", "foreign"]
    days: Literal["any", "weekday", "weekend", "holiday", "weekend_holiday", "season"]
    price_vnd: int = Field(ge=0, le=20_000_000)
    age_from: int | None = Field(default=None, ge=0, le=120)
    age_to: int | None = Field(default=None, ge=0, le=120)
    height_from_cm: int | None = Field(default=None, ge=0, le=250)
    height_to_cm: int | None = Field(default=None, ge=0, le=250)
    note_vi: str | None = None


class Extra(Record):
    name_vi: str
    price_vnd: int | None = Field(default=None, ge=0, le=20_000_000)
    unit: Literal["person", "boat", "vehicle", "group", "other"]
    mandatory: bool
    note_vi: str | None = None


class SharedTicket(Record):
    """One ticket that opens several sights, so a trip that visits two of them pays once."""

    key: str
    name_vi: str
    sights: int | None = Field(default=None, ge=1)  # how many sights one ticket lets you choose
    area: bool = False  # the surrounding area, which uses none of the sights on the ticket


def _minute(value: Any) -> Any:
    if isinstance(value, str):
        hour, minute = value.split(":")
        return int(hour) * 60 + int(minute)
    return value


Minute = Annotated[int, BeforeValidator(_minute), Field(ge=0, le=1440)]


class Hours(Record):
    days: tuple[int, ...]  # 1 = Monday ... 7 = Sunday
    open: Minute
    close: Minute
    season_vi: str | None = None


class Source(Record):
    publisher: str
    url: str
    kind: Literal["legal", "official", "government", "press", "guide"]
    published: str | None = None
    effective: str | None = None


class VisitingInfo(Record):
    """What is known about visiting one sight."""

    poi_id: str
    admission: Literal["free", "paid", "conditional", "restricted", "unverified"]
    operation: Literal["operating", "temporarily_closed", "permanently_closed", "unknown"]
    price_basis: Basis | None
    hours_basis: Basis | None
    tariffs: tuple[Tariff, ...]
    shared_ticket: SharedTicket | None = None
    free_dates: tuple[str, ...] = ()  # "MM-DD" every year, or one "YYYY-MM-DD"
    price_note_vi: str | None
    extras: tuple[Extra, ...]
    hours: tuple[Hours, ...]
    closed_days: tuple[int, ...]
    last_entry: Annotated[int | None, BeforeValidator(_minute)]
    hours_note_vi: str | None
    booking: Literal["required", "recommended", "not_required"] | None
    access_vi: str | None
    price_sources: tuple[Source, ...]
    hours_sources: tuple[Source, ...]
    access_sources: tuple[Source, ...]
    price_as_of: str | None
    hours_as_of: str | None
    checked_on: str

    @property
    def price_counts(self) -> bool:
        """Whether the price may be added to a total."""
        return self.price_basis in {"official", "reported"}

    @property
    def hours_usable(self) -> bool:
        return self.hours_basis in {"official", "reported"}


@lru_cache(maxsize=1)
def visiting_document() -> dict[str, Any]:
    """Read the committed file and refuse it if its content was altered."""
    document: dict[str, Any] = json.loads(VISITING_FILE.read_text(encoding="utf-8"))
    content = {k: v for k, v in document.items() if k != "content_sha256"}
    if (
        document["version"] != VISITING_VERSION
        or document["catalog_batch"] != VERIFIED_BATCH
        or canonical_sha256(content) != document["content_sha256"]
    ):
        raise ValueError("visiting_info_integrity")
    return document


@lru_cache(maxsize=1)
def _records() -> dict[str, VisitingInfo]:
    return {
        row["poi_id"]: VisitingInfo.model_validate(row) for row in visiting_document()["places"]
    }


def info(place_id: str) -> VisitingInfo | None:
    return _records().get(place_id)


# --- Wording --------------------------------------------------------------------------------


def vnd(amount: int) -> str:
    return f"{amount:,}\u00a0₫".replace(",", ".")


def clock(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def when(stamp: str | None) -> str | None:
    """ "2026-01-26" as "26/01/2026", "2026-01" as "01/2026"."""
    return "/".join(reversed(stamp.split("-"))) if stamp else None


def _ages(tariff: Tariff) -> str:
    low, high = tariff.age_from, tariff.age_to
    if low is not None and high is not None:
        return f"{low}–{high} tuổi"
    if high is not None:
        return f"đến {high} tuổi"
    if low is not None:
        return f"từ {low} tuổi"
    low, high = tariff.height_from_cm, tariff.height_to_cm
    if low is not None and high is not None:
        return f"cao {low / 100:.2f}–{high / 100:.2f} m".replace(".", ",")
    if high is not None:
        return f"cao dưới {(high + 1) / 100:.2f} m".replace(".", ",")
    if low is not None:
        return f"cao từ {low / 100:.2f} m".replace(".", ",")
    return ""


def tariff_label(tariff: Tariff) -> str:
    who = WHO_LABELS[tariff.who]
    details = [
        _ages(tariff),
        {"vn": "khách Việt Nam", "foreign": "khách nước ngoài"}.get(tariff.nationality, ""),
        DAY_LABELS.get(tariff.days, ""),
    ]
    detail = ", ".join(filter(None, details))
    return f"{who} ({detail})" if detail else who


def _entry_rows(record: VisitingInfo) -> list[Tariff]:
    return [t for t in record.tariffs if t.scope == "entry"]


def adult_prices(record: VisitingInfo) -> list[int]:
    """Every entry price a Vietnamese adult may meet, lowest first."""
    return sorted(
        {
            t.price_vnd
            for t in _entry_rows(record)
            if t.who in {"adult", "all"} and t.nationality != "foreign"
        }
    )


def _foreign_price(record: VisitingInfo) -> int:
    """What foreign adults pay where Vietnamese visitors enter free."""
    rows = [t for t in _entry_rows(record) if t.nationality == "foreign"]
    return max((t.price_vnd for t in rows if t.who in {"adult", "all"}), default=0)


def _aged(text: str, basis: Basis | None, as_of: str | None) -> str:
    """Old facts always carry their year, so nobody reads them as today's."""
    if basis != "historical":
        return text
    return f"{text} (thông tin năm {as_of[:4]})" if as_of else f"{text} (chưa rõ thời điểm)"


def price_headline(record: VisitingInfo) -> str:
    if record.operation == "permanently_closed":
        return "Nơi này đã đóng cửa"
    if record.admission == "restricted":
        return "Không mở tự do cho khách"
    if record.price_basis is None or record.admission == "unverified":
        return UNKNOWN_PRICE
    prices = [p for p in adult_prices(record) if p > 0]
    if record.admission == "free":
        text = "Miễn phí vào cửa"
    elif record.admission == "paid" and prices:
        amount = vnd(prices[0]) if len(prices) == 1 else f"{vnd(prices[0])} – {vnd(prices[-1])}"
        text = f"{amount}/người lớn"
    elif record.admission == "paid" and (abroad := _foreign_price(record)):
        text = f"Khách Việt Nam miễn phí, khách nước ngoài {vnd(abroad)}"
    elif prices:
        text = f"Tùy tuyến hoặc loại vé, từ {vnd(prices[0])}"
    else:
        text = "Giá tùy loại vé" if record.tariffs else "Chỉ thu phí trong một số trường hợp"
    return _aged(text, record.price_basis, record.price_as_of)


def _day_span(days: Sequence[int]) -> str:
    chosen = sorted(set(days))
    if len(chosen) == 7:
        return "hằng ngày"
    if len(chosen) > 2 and chosen[-1] - chosen[0] == len(chosen) - 1:
        return f"{WEEKDAYS[chosen[0] - 1]} – {WEEKDAYS[chosen[-1] - 1]}"
    return ", ".join(WEEKDAYS[d - 1] for d in chosen)


def hours_rows(record: VisitingInfo) -> list[str]:
    """ "07:30–11:30 và 13:30–17:00, hằng ngày", one line per group of days and season."""
    if record.hours and all(
        (h.open, h.close) == (0, 1440) and len(h.days) == 7 for h in record.hours
    ):
        return ["Mở cả ngày"]
    groups: dict[tuple[tuple[int, ...], str | None], list[str]] = {}
    for row in sorted(record.hours, key=lambda h: h.open):
        span = (
            "Mở cả ngày"
            if (row.open, row.close) == (0, 1440)
            else f"{clock(row.open)}–{clock(row.close)}"
        )
        groups.setdefault((tuple(sorted(row.days)), row.season_vi), []).append(span)
    return [
        (f"{season}: " if season else "") + f"{' và '.join(spans)}, {_day_span(days)}"
        for (days, season), spans in sorted(groups.items(), key=lambda g: g[0][0])
    ]


def hours_headline(record: VisitingInfo) -> str:
    if record.operation == "temporarily_closed":
        return "Đang tạm đóng cửa"
    rows = hours_rows(record) if record.hours_basis else []
    if not rows:
        return UNKNOWN_HOURS
    return _aged("; ".join(rows), record.hours_basis, record.hours_as_of)


def closed_text(record: VisitingInfo) -> str | None:
    if not record.closed_days:
        return None
    return "Nghỉ " + ", ".join(WEEKDAYS[d - 1] for d in sorted(record.closed_days))


def public_view(place_id: str) -> dict[str, Any] | None:
    """Everything a page shows about visiting one sight, already in plain Vietnamese."""
    record = info(place_id)
    if record is None:
        return None
    price_known = record.price_basis is not None and record.admission != "unverified"
    hours_known = record.hours_basis is not None and bool(record.hours or record.closed_days)
    sources: dict[str, dict[str, Any]] = {}
    for source in (*record.price_sources, *record.hours_sources, *record.access_sources):
        sources.setdefault(
            source.url,
            {
                "publisher": source.publisher,
                "url": source.url,
                "dated_vi": when(source.published or source.effective),
            },
        )
    booking = {
        "required": "Cần đặt trước",
        "recommended": "Nên đặt trước",
        "not_required": None,
        None: None,
    }[record.booking]
    closure = {
        "temporarily_closed": "Nơi này đang tạm đóng cửa. Hãy hỏi lại trước khi đi.",
        "permanently_closed": "Nơi này được ghi nhận đã đóng cửa.",
    }.get(record.operation)
    return {
        "price_known": price_known,
        "free": record.admission == "free" and price_known,
        "price_headline_vi": price_headline(record),
        "price_basis_vi": (
            BASIS_LABELS[record.price_basis] if price_known and record.price_basis else None
        ),
        "price_as_of_vi": when(record.price_as_of) if price_known else None,
        "tariffs": [
            {
                "ticket_vi": t.ticket_vi,
                "label_vi": tariff_label(t),
                "price_vnd": t.price_vnd,
                "price_vi": vnd(t.price_vnd) if t.price_vnd else "Miễn phí",
                "note_vi": t.note_vi,
            }
            for t in (record.tariffs if price_known else ())
        ],
        "extras": [
            {
                "name_vi": e.name_vi,
                "price_vi": vnd(e.price_vnd) if e.price_vnd is not None else "Chưa rõ giá",
                "mandatory": e.mandatory,
                "note_vi": e.note_vi,
            }
            for e in record.extras
        ],
        "price_note_vi": record.price_note_vi,
        "hours_known": hours_known,
        "hours_headline_vi": hours_headline(record),
        "hours_basis_vi": (
            BASIS_LABELS[record.hours_basis] if hours_known and record.hours_basis else None
        ),
        "hours_as_of_vi": when(record.hours_as_of) if hours_known else None,
        "closed_vi": closed_text(record),
        "last_entry_vi": (
            f"Nhận khách đến {clock(record.last_entry)}" if record.last_entry is not None else None
        ),
        "hours_note_vi": record.hours_note_vi,
        "booking_vi": booking,
        "access_vi": record.access_vi,
        "closure_vi": closure,
        "unknown_vi": UNKNOWN_NOTICE if not price_known and not hours_known else None,
        "checked_vi": when(record.checked_on),
        "sources": list(sources.values()),
    }


def summary_line(place_id: str) -> str:
    """One line for the assistant and compact lists."""
    record = info(place_id)
    if record is None:
        return f"{UNKNOWN_PRICE}; {UNKNOWN_HOURS[0].lower()}{UNKNOWN_HOURS[1:]}"
    price, hours = price_headline(record), hours_headline(record)
    parts = [
        f"vé: {price}" + (" (tham khảo)" if record.price_basis == "reported" else ""),
        f"giờ: {hours}" + (" (tham khảo)" if record.hours_basis == "reported" else ""),
        closed_text(record),
        record.price_note_vi,
    ]
    return "; ".join(p for p in parts if p)


# --- Opening hours for the planner ----------------------------------------------------------


def is_holiday(day: date) -> bool:
    return day.isoformat() in HOLIDAYS


@lru_cache(maxsize=8192)
def openings(place_id: str, on: str | None) -> list[Window] | None:
    """Times the sight receives visitors that day. `[]` = closed; `None` = not known.

    Hours that change with the season are only a hint for travellers: the file does not say on
    which date a season starts, so the planner does not enforce them.
    """
    record = info(place_id)
    if record is None or on is None:
        return None
    if record.operation in {"temporarily_closed", "permanently_closed"}:
        return []
    if not record.hours_usable:
        return None
    weekday = date.fromisoformat(on).isoweekday()
    if weekday in record.closed_days:
        return []
    if not record.hours or any(h.season_vi for h in record.hours):
        return None
    if len({d for h in record.hours for d in h.days}) < 7 and not any(
        weekday in h.days for h in record.hours
    ):
        # The source lists some days only; without a stated closing day this one is just unknown.
        return None
    return sorted(
        (
            h.open,
            min(h.close, record.last_entry) if record.last_entry is not None else h.close,
            h.close,
        )
        for h in record.hours
        if weekday in h.days
    )


def off_limits(place_id: str) -> bool:
    """Shut, or barred to ordinary visitors: never suggested before the sights that are open.

    A restricted sight that still operates, such as a church under repair, is worth seeing from
    outside and keeps its rank; its access note tells the traveller what to expect.
    """
    record = info(place_id)
    return record is not None and (
        record.operation in {"temporarily_closed", "permanently_closed"}
        or (record.admission == "restricted" and record.operation != "operating")
    )


def opening_start(place_id: str, on: str | None, earliest: int, stay: int) -> int | None:
    """First minute from `earliest` at which the whole visit fits the known opening hours.

    Returns `earliest` when no hours are known, and None when the sight cannot take the visit.
    """
    spans = openings(place_id, on)
    if spans is None:
        return earliest
    for opens, last, closes in spans:
        begin = max(earliest, opens)
        if begin <= last and begin + min(stay, closes - opens) <= closes:
            return begin
    return None


def hours_warning(place_id: str, on: str, start: int, end: int) -> str | None:
    """What to tell a traveller whose planned visit does not match the known hours."""
    record = info(place_id)
    if record is None:
        return None
    if record.operation == "permanently_closed":
        return "Nơi này được ghi nhận đã đóng cửa. Hãy đổi sang điểm khác."
    if record.operation == "temporarily_closed":
        return "Nơi này đang tạm đóng cửa. Hãy hỏi lại hoặc đổi sang điểm khác."
    known = openings(place_id, on)
    if known is None:
        return None
    day = date.fromisoformat(on)
    if not known:
        return f"{WEEKDAYS[day.isoweekday() - 1]} nơi này nghỉ. Hãy đổi ngày hoặc đổi điểm."
    if opening_start(place_id, on, start, end - start) == start:
        if is_holiday(day):
            return "Ngày lễ: giờ mở cửa có thể khác ngày thường. Hãy hỏi lại trước khi đi."
        return None
    spans = " và ".join(f"{clock(o)}–{clock(c)}" for o, _, c in known)
    return f"Giờ dự kiến nằm ngoài giờ mở cửa ({spans}). Hãy đổi giờ hoặc đổi ngày."


# --- Ticket totals --------------------------------------------------------------------------


def _day_matches(tariff: Tariff, day: date) -> bool:
    weekend, holiday = day.isoweekday() >= 6, is_holiday(day)
    return {
        "any": True,
        "weekday": not weekend and not holiday,
        "weekend": weekend,
        "holiday": holiday,
        "weekend_holiday": weekend or holiday,
        "season": False,
    }[tariff.days]


def _for_day(rows: list[Tariff], day: date) -> list[Tariff]:
    """The most specific price of that day: holiday, then weekend or weekday, then any day."""
    matching = [t for t in rows if _day_matches(t, day)]
    order = ("holiday", "weekend_holiday", "weekend", "weekday", "any")
    for kind in order:
        chosen = [t for t in matching if t.days == kind]
        if chosen:
            return chosen
    return []


def _one_price(rows: list[Tariff], day: date) -> Tariff | None:
    """The only price that can apply, or None when the published prices leave it open."""
    if any(t.days == "season" for t in rows):
        return None
    chosen = _for_day(rows, day)
    return chosen[0] if len({t.price_vnd for t in chosen}) == 1 else None


def _child_tariff(record: VisitingInfo, age: int, day: date) -> Tariff | None:
    """The published price for a child of that age; None when the sight does not say."""
    entry = [t for t in _entry_rows(record) if t.nationality != "foreign"]
    children = [t for t in entry if t.who == "child"]
    aged = [t for t in children if t.age_from is not None or t.age_to is not None]
    fitting = [
        t
        for t in aged
        if (t.age_from is None or age >= t.age_from) and (t.age_to is None or age <= t.age_to)
    ]
    if fitting:
        return _one_price(fitting, day)
    if any(t not in aged for t in children):
        return None  # priced by height, or for "children" without saying who counts as one
    everyone = [t for t in entry if t.who == "all"]
    if everyone and not children:
        return _one_price(everyone, day)
    limits = [t.age_to for t in aged if t.age_to is not None]
    if limits and age > max(limits):
        return _one_price([t for t in entry if t.who in {"adult", "all"}], day)
    return None


def price_stop(
    place_id: str, name: str, day_number: int, on: str, *, adults: int, child_ages: Sequence[int]
) -> TicketStop:
    """Ticket cost of one sight for this party on this date."""
    day = date.fromisoformat(on)
    record = info(place_id)

    def stop(status: Literal["free", "counted", "partly", "unknown"], **more: Any) -> TicketStop:
        return TicketStop(
            reference_id=place_id,
            name=name,
            day=day_number,
            status=status,
            basis=record.price_basis if record and status != "unknown" else None,
            price_vi=price_headline(record) if record else UNKNOWN_PRICE,
            hours_vi=hours_headline(record) if record else UNKNOWN_HOURS,
            as_of_vi=when(record.price_as_of) if record else None,
            **more,
        )

    if record is None or not record.price_counts or record.operation == "permanently_closed":
        return stop("unknown", total_vnd=None, note_vi=record.price_note_vi if record else None)
    unpriced = [
        e for e in record.extras if e.mandatory and (e.price_vnd is None or e.unit != "person")
    ]
    compulsory = [
        e for e in record.extras if e.mandatory and e.price_vnd is not None and e.unit == "person"
    ]
    free_day = record.admission == "paid" and bool({on, on[5:]} & set(record.free_dates))
    if (record.admission == "free" or free_day) and not unpriced and not compulsory:
        note = "Nơi này miễn phí tham quan vào ngày bạn đến." if free_day else record.price_note_vi
        return stop("free", total_vnd=0, note_vi=note)
    if record.admission not in {"free", "paid"}:
        return stop("unknown", total_vnd=None, note_vi=record.price_note_vi or record.access_vi)

    lines: list[TicketLine] = []
    missing: list[str] = []

    def add(label: str, quantity: int, unit: int) -> None:
        lines.append(
            TicketLine(label_vi=label, quantity=quantity, unit_vnd=unit, total_vnd=quantity * unit)
        )

    if record.admission == "paid" and not free_day:
        entry = [t for t in _entry_rows(record) if t.nationality != "foreign"]
        adult = _one_price([t for t in entry if t.who in {"adult", "all"}], day)
        if adult is not None:
            add(tariff_label(adult), adults, adult.price_vnd)
        else:
            missing.append("giá vé người lớn cho ngày này")
        measured = any(
            t.who == "child" and (t.height_from_cm is not None or t.height_to_cm is not None)
            for t in entry
        )
        by_height = " (nơi này tính theo chiều cao)" if measured else ""
        for age in sorted(set(child_ages)):
            quantity = list(child_ages).count(age)
            child = _child_tariff(record, age, day)
            if child is None:
                missing.append(f"giá vé trẻ {age} tuổi" + by_height)
            else:
                add(f"Trẻ {age} tuổi", quantity, child.price_vnd)
    for extra in compulsory:
        add(extra.name_vi, adults + len(child_ages), extra.price_vnd or 0)
    missing.extend(
        f"phí {extra.name_vi[0].lower()}{extra.name_vi[1:]}"
        + (f" ({vnd(extra.price_vnd)}, tính theo lượt thuê)" if extra.price_vnd else "")
        for extra in unpriced
    )
    note = " ".join(
        filter(
            None,
            ["Miễn phí vé vào cửa ngày này." if free_day else None]
            + [f"Chưa gồm {', '.join(missing)}." if missing else None, record.price_note_vi],
        )
    )
    if not lines:
        return stop("unknown", total_vnd=None, note_vi=note or None)
    if not missing and not any(line.total_vnd for line in lines):
        return stop("free", total_vnd=0, note_vi=note or None)
    return stop(
        "partly" if missing else "counted",
        lines=lines,
        total_vnd=sum(line.total_vnd for line in lines),
        note_vi=note or None,
    )


def _on_shared_ticket(
    priced: TicketStop, shared: SharedTicket, visit: int, extras: Sequence[Extra]
) -> TicketStop:
    """A later sight on a ticket this trip already pays for."""
    if shared.sights is not None and visit > shared.sights:
        return priced.model_copy(
            update={
                "status": "unknown",
                "basis": None,
                "lines": [],
                "total_vnd": None,
                "note_vi": f"{_upper(shared.name_vi)} chỉ vào được {shared.sights} điểm; "
                "nơi này có thể cần thêm vé.",
            }
        )
    # A boat or buggy nobody can avoid is still to pay, whoever holds the ticket.
    owed = ", ".join(e.name_vi[0].lower() + e.name_vi[1:] for e in extras if e.mandatory)
    return priced.model_copy(
        update={
            "status": "partly" if owed else "included",
            "price_vi": f"Đã gồm trong {shared.name_vi}",
            "lines": [],
            "total_vnd": 0,
            "note_vi": f"Dùng chung {shared.name_vi} đã tính ở điểm trước."
            + (f" Chưa gồm phí {owed}." if owed else ""),
        }
    )


def _upper(text: str) -> str:
    return text[0].upper() + text[1:]


def estimate_tickets(
    visits: Sequence[tuple[int, str, str, str, int, int]],
    *,
    travelers: int,
    child_ages: Sequence[int] = (),
) -> TicketEstimate | None:
    """Admission costs of a whole itinerary.

    `visits` holds (day number, date, sight id, sight name, start minute, end minute). Official and
    reported prices are summed apart, and every sight without a usable price is named, so nobody
    reads the sum as the full ticket bill.
    """
    if not visits:
        return None
    stops: list[TicketStop] = []
    adults = max(0, travelers - len(child_ages))
    opened: dict[str, int] = {}
    for number, on, place_id, name, start, end in visits:
        priced = price_stop(place_id, name, number, on, adults=adults, child_ages=child_ages)
        record = info(place_id)
        shared = record.shared_ticket if record else None
        if record and shared and priced.total_vnd:
            again = shared.key in opened
            opened[shared.key] = opened.get(shared.key, 0) + (0 if shared.area else 1)
            if again:
                priced = _on_shared_ticket(priced, shared, opened[shared.key], record.extras)
        stops.append(
            priced.model_copy(update={"hours_warning_vi": hours_warning(place_id, on, start, end)})
        )
    counted = [s for s in stops if s.total_vnd is not None]
    return TicketEstimate(
        dataset_version=VISITING_VERSION,
        dataset_sha256=visiting_document()["content_sha256"],
        checked_on=visiting_document()["checked_on"],
        adults=adults,
        child_ages=list(child_ages),
        stops=stops,
        official_vnd=sum(s.total_vnd or 0 for s in counted if s.basis == "official"),
        reported_vnd=sum(s.total_vnd or 0 for s in counted if s.basis == "reported"),
        unknown_count=sum(1 for s in stops if s.status == "unknown"),
        partial_count=sum(1 for s in stops if s.status == "partly"),
        complete=all(s.status in {"free", "counted", "included"} for s in stops),
        note_vi=PARTY_NOTE,
    )


def tickets_for(result: ReferenceResult) -> TicketEstimate | None:
    """Tickets of a composed itinerary, for the party and dates it was composed with."""
    composition = result.composition
    if composition is None:
        return None
    names = {v.place.id: v.place.name for day in result.days for v in day.visits}
    return estimate_tickets(
        [
            (day.day, day.date, v.reference_id, names[v.reference_id], v.start_minute, v.end_minute)
            for day in composition.days
            for v in day.visits
        ],
        travelers=composition.request.travelers,
        child_ages=composition.request.child_ages,
    )
