"""What the assistant and the cost table may say about entry tickets and opening hours.

Every figure comes from `demo_planning.visiting`. Nothing here writes a price, and a sight without
a confirmed price is named as such instead of being left out of a total.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from datetime import date
from functools import lru_cache

from app.modules.concierge.dates import format_date_vi, server_today_vn
from app.modules.concierge.schemas import BudgetEstimateItem, JourneyCanvasState
from app.modules.demo_planning import editorial, visiting
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.schemas import ReferencePlace
from app.modules.demo_planning.smart_schemas import TicketEstimate

MAX_PLACES = 5
MODEL_PLACES = 10

_ASKS_PRICE = re.compile(
    r"\b(?:gia ve|ve vao|ve tham quan|ve cong|phi tham quan|phi vao|tien ve|mua ve|mat ve|ton ve"
    r"|co ve khong|ve (?:nguoi lon|tre em)|mien phi|thu phi|gia vao)\b"
)
_ASKS_HOURS = re.compile(
    r"\b(?:gio mo|gio dong|gio tham quan|gio don khach|mo cua|dong cua|may gio (?:mo|dong)"
    r"|(?:mo|dong) (?:may|luc) (?:gio|may)|nghi (?:thu|ngay) (?:may|nao)|ngay nghi)\b"
)
# "Vé Đèo Ngang bao nhiêu?": a price question only when a sight is named. Read with accents, because
# without them "về" (going back) looks like "vé".
_ASKS_PRICE_OF = re.compile(r"\bvé\b[^.?!\n]{1,80}\b(?:bao nhiêu|mấy tiền|giá (?:sao|thế nào))")
_OTHER_TICKETS = re.compile(r"\bve (?:may bay|xe|tau|phim|khu hoi|bay)\b|\bmay bay\b|\bxe khach\b")
_AMOUNT = re.compile(
    r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(triệu|tr\b|k\b|nghìn|ngàn|vnđ|vnd|đồng|đ\b|₫)",
    re.IGNORECASE,
)
_CLOCK = re.compile(r"\b([01]?\d|2[0-4])\s*(?:h|g|giờ|:)\s*([0-5]\d)?(?!\d)", re.IGNORECASE)
_TICKET_WORDS = re.compile(r"\b(?:ve (?:vao|tham quan|cong)|gia ve|phi tham quan|phi vao)\b")
_HOURS_WORDS = re.compile(r"\b(?:mo cua|dong cua|gio mo|gio tham quan|don khach|nhan khach)\b")
_FREE_WORDS = re.compile(
    r"\b(?:mien phi (?:ve|vao|tham quan)|(?:ve|vao cua|vao cong|tham quan) (?:la )?mien phi"
    r"|khong (?:thu|mat|ton) (?:ve|phi)|khong can mua ve)\b"
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[^\d\s])|\n+")


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    plain = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^\w\s]", " ", plain).split())


# --- Naming sights --------------------------------------------------------------------------


@lru_cache(maxsize=2)
def _spellings(knowledge_sha: str, names: tuple[tuple[str, str], ...]) -> list[tuple[str, str]]:
    return sorted({(fold(n), i) for n, i in names if len(fold(n)) >= 5}, key=lambda x: -len(x[0]))


def named_places(
    text: str, knowledge: Knowledge, *, near: str | None = None
) -> list[ReferencePlace]:
    """Sights the text names, the longest name first; `near` settles names used in two regions."""
    published = knowledge.published
    names = tuple((name, p.id) for p in published.values() for name in (p.name, *p.aliases))
    norm = f" {fold(text)} "
    found: dict[str, list[str]] = {}
    for spelling, place_id in _spellings(knowledge.manifest_sha256, names):
        if f" {spelling} " in norm or spelling in found:
            found.setdefault(spelling, []).append(place_id)
            # A shorter name inside this one is not a second sight.
            norm = norm.replace(f" {spelling} ", " | ")
    chosen: list[ReferencePlace] = []
    for ids in found.values():
        options = [published[i] for i in dict.fromkeys(ids)]
        local = [p for p in options if near and p.cluster == near]
        chosen.extend(p for p in local or options if p not in chosen)
    return chosen


def asks_about_visiting(text: str, knowledge: Knowledge) -> bool:
    norm = fold(text)
    if _OTHER_TICKETS.search(norm) and not _ASKS_HOURS.search(norm):
        return False
    if _ASKS_PRICE.search(norm) or _ASKS_HOURS.search(norm):
        return True
    spoken = unicodedata.normalize("NFC", text.lower())
    return bool(_ASKS_PRICE_OF.search(spoken) and named_places(text, knowledge))


# --- Cost table -----------------------------------------------------------------------------


def party_text(tickets: TicketEstimate) -> str:
    children = len(tickets.child_ages)
    return f"{tickets.adults} người lớn" + (f", {children} trẻ em" if children else "")


def cost_items(tickets: TicketEstimate | None) -> list[BudgetEstimateItem]:
    """Ticket rows of the cost table, then everything ADORA has no price for."""
    if tickets is None:
        return [
            BudgetEstimateItem(
                label="Lưu trú, vé vào cửa & ăn uống",
                amount_vnd=None,
                basis="Chưa có giá xác minh",
                status="unknown",
            )
        ]
    items: list[BudgetEstimateItem] = []
    for basis, amount, label, status, source in (
        (
            "official",
            tickets.official_vnd,
            "Vé tham quan đã xác nhận",
            "verified",
            "Giá do nơi quản lý hoặc cơ quan nhà nước công bố",
        ),
        (
            "reported",
            tickets.reported_vnd,
            "Vé tham quan tham khảo",
            "reported",
            "Giá theo báo chí, cẩm nang du lịch",
        ),
    ):
        stops = [s for s in tickets.stops if s.basis == basis and s.total_vnd is not None]
        if not stops:
            continue
        free = sum(1 for s in stops if s.status == "free")
        partly = sum(1 for s in stops if s.status == "partly")
        items.append(
            BudgetEstimateItem(
                label=f"{label} ({len(stops)} điểm)",
                amount_vnd=amount,
                basis=f"{source}; {party_text(tickets)}"
                + (f"; gồm {free} điểm miễn phí" if free else "")
                + (f"; {partly} điểm chưa đủ mọi loại vé" if partly else ""),
                status=status,
            )
        )
    unknown = [s.name for s in tickets.stops if s.status == "unknown"]
    if unknown:
        items.append(
            BudgetEstimateItem(
                label=f"Vé chưa xác nhận được giá ({len(unknown)} điểm)",
                amount_vnd=None,
                basis=", ".join(unknown),
                status="unknown",
            )
        )
    items.append(
        BudgetEstimateItem(
            label="Lưu trú & ăn uống",
            amount_vnd=None,
            basis="Chưa có giá xác minh",
            status="unknown",
        )
    )
    return items


def cost_disclaimer(tickets: TicketEstimate | None) -> str:
    if tickets is None:
        return (
            "Chỉ gồm ước tính mô phỏng vận chuyển và di chuyển nội vùng. "
            "Lưu trú, vé tham quan và ăn uống chưa có báo giá."
        )
    return (
        "Di chuyển là ước tính mô phỏng. Vé tham quan là khoản riêng, tính theo giá đã công bố và "
        "trả tại nơi tham quan. Lưu trú và ăn uống chưa có báo giá."
    )


def known_tickets_vnd(tickets: TicketEstimate | None) -> int:
    return tickets.official_vnd + tickets.reported_vnd if tickets else 0


def plan_tickets(canvas: JourneyCanvasState) -> TicketEstimate | None:
    result = canvas.composition
    return result.composition.tickets if result and result.composition else None


def tickets_sentence(tickets: TicketEstimate) -> str:
    """The ticket total with everything it leaves out."""
    parts = []
    if tickets.official_vnd:
        parts.append(f"{visiting.vnd(tickets.official_vnd)} theo giá đã xác nhận")
    if tickets.reported_vnd:
        parts.append(f"{visiting.vnd(tickets.reported_vnd)} theo giá tham khảo")
    counted = sum(1 for s in tickets.stops if s.total_vnd is not None)
    if parts:
        text = f"Vé tham quan cho {party_text(tickets)}: **{' và '.join(parts)}**"
    elif counted:
        text = f"{counted} điểm đã kiểm tra trong lịch trình không thu vé"
    else:
        text = "Chưa xác nhận được giá vé của điểm nào trong lịch trình"
    gaps = [s.name for s in tickets.stops if s.status in {"unknown", "partly"}]
    if gaps and counted:
        text += f". Chưa đủ giá vé của: {', '.join(gaps)}"
    return text + "."


# --- Answers --------------------------------------------------------------------------------


def place_lines(place: ReferencePlace) -> str:
    view = visiting.public_view(place.id)
    if view is None or view["unknown_vi"]:
        return f"**{place.name}**: {visiting.UNKNOWN_NOTICE}"
    lines = [f"**{place.name}**"]
    price = f"- Vé: {view['price_headline_vi']}"
    if view["price_known"]:
        stamp = f", cập nhật {view['price_as_of_vi']}" if view["price_as_of_vi"] else ""
        price += f" ({view['price_basis_vi'][0].lower()}{view['price_basis_vi'][1:]}{stamp})"
    lines.append(price)
    rows = [t for t in view["tariffs"] if t["price_vi"]]
    if len(rows) > 1:
        lines.extend(f"  - {t['ticket_vi']}, {t['label_vi']}: {t['price_vi']}" for t in rows[:8])
    lines.extend(
        f"- Phải trả thêm: {e['name_vi']} ({e['price_vi']})"
        for e in view["extras"]
        if e["mandatory"]
    )
    hours = f"- Giờ: {view['hours_headline_vi']}"
    for extra in (view["closed_vi"], view["last_entry_vi"]):
        hours += f"; {extra[0].lower()}{extra[1:]}" if extra else ""
    lines.append(hours)
    lines.extend(
        f"- {note}"
        for note in (
            view["closure_vi"],
            view["price_note_vi"],
            view["hours_note_vi"],
            view["access_vi"],
        )
        if note
    )
    return "\n".join(lines)


def _on_that_day(place: ReferencePlace, on: str) -> str:
    spans = visiting.openings(place.id, on)
    day = format_date_vi(on)
    if spans is None:
        return f"- {day}: chưa xác nhận được nơi này có mở hay không"
    if not spans:
        return f"- {day}: nghỉ, không đón khách"
    times = " và ".join(
        f"{visiting.clock(opens)}–{visiting.clock(closes)}" for opens, _, closes in spans
    )
    holiday = visiting.is_holiday(date.fromisoformat(on))
    return f"- {day}: mở {times}" + (" (ngày lễ, giờ có thể khác)" if holiday else "")


def _for_party(place: ReferencePlace, travelers: int, ages: Sequence[int], on: str) -> str:
    priced = visiting.price_stop(
        place.id, place.name, 1, on, adults=travelers - len(ages), child_ages=ages
    )
    if priced.status == "free":
        return "- Cả đoàn không phải mua vé vào cửa"
    if priced.total_vnd is None:
        return "- Chưa đủ thông tin để tính vé cho cả đoàn"
    sums = "; ".join(
        f"{line.label_vi} × {line.quantity}: {visiting.vnd(line.total_vnd)}"
        for line in priced.lines
    )
    text = f"- Vé cho đoàn {travelers} người: **{visiting.vnd(priced.total_vnd)}** ({sums})"
    return f"{text}. {priced.note_vi}" if priced.status == "partly" and priced.note_vi else text


def visiting_answer(
    text: str,
    canvas: JourneyCanvasState,
    knowledge: Knowledge,
    *,
    cluster: str | None = None,
    travelers: int | None = None,
    child_ages: Sequence[int] = (),
    on: str | None = None,
) -> str | None:
    """Direct answer to "how much is the ticket" or "when does it open", from checked data only."""
    if not asks_about_visiting(text, knowledge):
        return None
    near = cluster or canvas.preferences.destination_cluster
    places = named_places(text, knowledge, near=near)
    if places:
        blocks = []
        for place in places[:MAX_PLACES]:
            block = [place_lines(place)]
            if on is not None:
                block.append(_on_that_day(place, on))
            if travelers is not None:
                block.append(
                    _for_party(place, travelers, child_ages, on or server_today_vn().isoformat())
                )
            blocks.append("\n".join(block))
        body = "\n\n".join(blocks)
        return f"{body}\n\nGiá và giờ có thể thay đổi; hãy hỏi lại nơi quản lý trước khi đi."
    tickets = plan_tickets(canvas)
    if tickets is not None and (cluster is None or cluster == near):
        lines = [
            f"- Ngày {s.day} · **{s.name}**: {s.price_vi}; {s.hours_vi}" for s in tickets.stops
        ]
        return f"{tickets_sentence(tickets)}\n" + "\n".join(lines)
    if cluster:
        known = sorted(
            (p for p in knowledge.published.values() if p.cluster == cluster),
            key=lambda p: -editorial.SELECTION.get(p.id, ("", (), 0))[2],
        )
        lines = [f"- **{p.name}**: {visiting.summary_line(p.id)}" for p in known[:MAX_PLACES]]
        return "Một số điểm tiêu biểu:\n" + "\n".join(lines)
    return (
        "Bạn muốn hỏi điểm tham quan nào? Hãy nêu tên đầy đủ để ADORA tra giá vé và giờ mở cửa "
        "trong dữ liệu đã kiểm tra."
    )


def grounding_for_model(text: str, canvas: JourneyCanvasState, knowledge: Knowledge) -> list[str]:
    """Facts the model may repeat. Sent only when the message is about prices or hours."""
    if not asks_about_visiting(text, knowledge):
        return []
    near = canvas.preferences.destination_cluster
    places = {p.id: p.name for p in named_places(text, knowledge, near=near)}
    if canvas.composition is not None:
        places |= {v.place.id: v.place.name for d in canvas.composition.days for v in d.visits}
    return [f"{n}: {visiting.summary_line(i)}" for i, n in list(places.items())[:MODEL_PLACES]]


# --- Checking what the model wrote ----------------------------------------------------------


def _amounts(text: str) -> set[int]:
    found = set()
    for number, unit in _AMOUNT.findall(text):
        unit = unit.lower()
        if unit in {"triệu", "tr"}:
            found.add(round(float(number.replace(",", ".")) * 1_000_000))
        elif unit in {"k", "nghìn", "ngàn"}:
            found.add(round(float(number.replace(",", ".")) * 1_000))
        else:
            found.add(int(re.sub(r"\D", "", number)))
    return found


def _clocks(text: str) -> set[int]:
    return {int(h) * 60 + int(m or 0) for h, m in _CLOCK.findall(text)}


def _true_amounts(
    places: Iterable[str], tickets: TicketEstimate | None, *, old_too: bool = False
) -> set[int]:
    """Sums the data supports. An old price counts only where its year is shown next to it."""
    amounts: set[int] = set()
    for place_id in places:
        record = visiting.info(place_id)
        if record is not None and (record.price_counts or (old_too and record.price_basis)):
            amounts |= {t.price_vnd for t in record.tariffs}
            amounts |= {e.price_vnd for e in record.extras if e.price_vnd is not None}
    if tickets is not None:
        amounts |= {
            tickets.official_vnd,
            tickets.reported_vnd,
            tickets.official_vnd + tickets.reported_vnd,
        }
        for stop in tickets.stops:
            amounts |= {line.total_vnd for line in stop.lines}
            amounts |= {stop.total_vnd} if stop.total_vnd is not None else set()
    return amounts


def _true_clocks(places: Iterable[str]) -> set[int]:
    clocks: set[int] = set()
    for place_id in places:
        record = visiting.info(place_id)
        if record is not None and record.hours_basis is not None:
            for span in record.hours:
                clocks |= {span.open, span.close}
            clocks |= {record.last_entry} if record.last_entry is not None else set()
    # "5 giờ chiều" and "17:00" are the same time.
    return clocks | {c - 720 for c in clocks if c > 720}


def grounded_amounts(canvas: JourneyCanvasState) -> set[int]:
    """Ticket amounts that belong to the itinerary on screen."""
    if canvas.composition is None:
        return set()
    stops = [v.place.id for d in canvas.composition.days for v in d.visits]
    return _true_amounts(stops, plan_tickets(canvas))


def remove_false_claims(
    text: str, canvas: JourneyCanvasState, knowledge: Knowledge
) -> tuple[str, list[str], set[int]]:
    """Take out sentences about tickets or hours that the checked data does not support.

    Returns the text, the reasons, and the ticket amounts the remaining sentences may contain.
    """
    near = canvas.preferences.destination_cluster
    planned = (
        [v.place.id for d in canvas.composition.days for v in d.visits]
        if canvas.composition is not None
        else []
    )
    issues: list[str] = []
    allowed = grounded_amounts(canvas)
    corrections: dict[str, str] = {}
    kept: list[str] = []
    pieces: Sequence[str] = re.split(r"(\n+)", text)
    previous: list[ReferencePlace] = []
    for piece in pieces:
        if not piece.strip():
            kept.append(piece)
            continue
        sentences = []
        for sentence in _SENTENCE.split(piece):
            norm = fold(sentence)
            named = named_places(sentence, knowledge, near=near)
            previous = named or previous
            about_ticket = _TICKET_WORDS.search(norm) is not None
            about_hours = _HOURS_WORDS.search(norm) is not None
            free = _FREE_WORDS.search(norm) is not None
            wrong = False
            if about_ticket or about_hours or free:
                subjects = [p.id for p in previous] or planned
                true_amounts = _true_amounts(subjects, None if named else plan_tickets(canvas))
                if about_ticket and _amounts(sentence) - true_amounts:
                    issues.append("unverified_ticket_price_claim")
                    wrong = True
                if about_hours and _clocks(sentence) - _true_clocks(subjects):
                    issues.append("unverified_opening_hours_claim")
                    wrong = True
                if free and previous:
                    records = [visiting.info(p.id) for p in previous]
                    if not all(r and r.price_basis and _has_free_entry(r) for r in records):
                        issues.append("unverified_free_entry_claim")
                        wrong = True
                allowed |= true_amounts
            if wrong:
                corrections.update({p.id: place_lines(p) for p in previous[:MAX_PLACES]})
            else:
                sentences.append(sentence)
        kept.append(" ".join(sentences))
    if not issues:
        return text, [], allowed
    body = re.sub(r"\n{3,}", "\n\n", "".join(kept)).strip()
    facts = (
        "\n\n".join(corrections.values())
        or "ADORA chưa xác nhận được giá vé hoặc giờ mở cửa này. Hãy hỏi nơi quản lý trước khi đi."
    )
    for place_id in corrections:
        allowed |= _true_amounts([place_id], None, old_too=True)
    return f"{body}\n\n{facts}".strip(), issues, allowed


def _has_free_entry(record: visiting.VisitingInfo) -> bool:
    return record.admission == "free" or any(t.price_vnd == 0 for t in record.tariffs)
