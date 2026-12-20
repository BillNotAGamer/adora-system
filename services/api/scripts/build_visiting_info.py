"""Build the admission-price and opening-hours file from the reviewed research.

    python services/api/scripts/build_visiting_info.py <workspace>/verified-attractions-v2

Reads `enrichment/research.json` (one researched record per published sight, every figure quoted
from a page) and `enrichment/review.json` (the reviewer's corrections, each with a reason), applies
every check and only then writes:

- `data/verified-attractions/visiting-info-v1.json`, shipped with the API, without quotations;
- `enrichment/admission-hours-v1.json`, the same facts with quotes, conflicts and search notes;
- `enrichment/coverage.json`, counts by province and by region.

Nothing is downloaded, no database is touched, and running it twice gives the same files.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
CATALOG = REPO / "data/verified-attractions/attractions-v2.json"
OUTPUT = REPO / "data/verified-attractions/visiting-info-v1.json"
VERSION = "adora-visiting-info-v1"
CHECKED_ON = "2026-12-20"

AUTHORITATIVE = {"legal", "official", "government"}
RANK = {"legal": 0, "official": 1, "government": 2, "press": 3, "guide": 4}
# A figure older than this needs a newer page that repeats it; otherwise it is shown as old.
CURRENT_FROM = {
    "price": {"legal": "2024", "official": "2024", "government": "2024", "press": "2024"},
    # Free entry and opening hours change far less often than a ticket price.
    "free": {"legal": "2022", "official": "2022", "government": "2022", "press": "2022"},
    "hours": {"legal": "2022", "official": "2022", "government": "2022", "press": "2023"},
}
GUIDE_FROM = {"price": "2025", "free": "2023", "hours": "2023"}
TIME = re.compile(r"^([01]\d|2[0-4]):[0-5]\d$")
STAMP = re.compile(r"^20\d\d(-\d\d(-\d\d)?)?$")
FREE_DATE = re.compile(r"^(20\d\d-)?(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
FREE = re.compile(
    r"miễn phí?|miễn vé|free|no entrance|no entry fee|no admission|tự do"
    r"|eliminat\w+ (?:the )?(?:entrance|entry|admission) fees?"
    r"|không (?:phải |hề )?(?:thu|bán|mất|cần|tốn|có)[^.]{0,25}(?:vé|phí|tiền vào)"
    r"|(?<![\d.,])0\s*(?:đ|₫|vnđ|đồng)",
    re.I,
)
TARIFF_FIELDS = (
    "ticket_vi", "scope", "who", "nationality", "days", "price_vnd", "age_from", "age_to",
    "height_from_cm", "height_to_cm", "note_vi",
)  # fmt: skip
ADMISSIONS = {"free", "paid", "conditional", "restricted", "unverified"}
CONFIDENCE = {"official": "high", "reported": "medium", "historical": "low", None: "none"}


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value: Any) -> None:
    body = json.dumps(value, ensure_ascii=False, indent=1) + "\n"
    path.write_text(body, encoding="utf-8", newline="\n")


def digest(value: Any) -> str:
    body = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


def dated(item: dict[str, Any]) -> str | None:
    """When the page says its figure applied. A year named in the text beats the page date."""
    stamp: str | None = item.get("effective") or item.get("published")
    # An old fee decision that a later official list names as applying is as good as that list.
    return max(filter(None, (stamp, item.get("in_force_on"))), default=None)


def says_amount(quote: str, amount: int) -> bool:
    """Whether a quotation names this sum: 65.000, 65,000, 65000, 65k, 65 nghìn, 1,35 triệu."""
    text = re.sub(r"(?<=\d)[.,\s\u00a0](?=\d{3}(?!\d))", "", quote)
    thousands = amount // 1000
    if re.search(rf"(?<!\d){amount}(?!\d)", text):
        return True
    if amount % 1000 == 0 and re.search(rf"(?<!\d){thousands}\s*(?:k\b|nghìn|ngàn)", text, re.I):
        return True
    millions = f"{amount / 1_000_000:g}".replace(".", "[.,]")
    return amount >= 1_000_000 and bool(
        re.search(rf"(?<![\d.,]){millions}\s*(?:triệu|million)", text, re.I)
    )


def price_pages(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Pages that state the price shown. A page about other tickets does not confirm this one."""
    pages = [e for e in row["evidence"] if "price" in e["supports"]]
    if row["admission"] == "free":
        return [e for e in pages if FREE.search(e["quote"])]
    adult = {
        t["price_vnd"]
        for t in row["tariffs"]
        if t["scope"] == "entry" and t["who"] in {"adult", "all"} and t["price_vnd"] > 0
    }
    if not adult:
        return pages
    return [e for e in pages if any(says_amount(e["quote"], amount) for amount in adult)]


def basis_of(
    pages: list[dict[str, Any]], topic: str, replaced: str | None = None
) -> tuple[str | None, str | None]:
    """How far this fact can be trusted, and the date it was last seen to be true.

    `replaced` is the date from which a newer decision applies whose amounts nobody could read:
    pages from before that date no longer show a current price.
    """
    if not pages:
        return None, None
    newest = max((dated(e) or "" for e in pages), default="")

    def current(item: dict[str, Any]) -> bool:
        stamp = dated(item)
        kind = item["kind"]
        if replaced and (stamp is None or stamp < replaced):
            return False
        if kind == "guide":
            return stamp is not None and stamp >= GUIDE_FROM[topic]
        if stamp is None:
            # What the operator, or a government portal about hours, tells visitors today.
            return kind == "official" or (kind == "government" and topic == "hours")
        return stamp >= CURRENT_FROM[topic][kind]

    strong = [e for e in pages if e["kind"] in AUTHORITATIVE]
    fresh = [e for e in pages if current(e)]
    as_of = min(newest, CHECKED_ON) or None
    if strong and fresh:
        # An older decision still counts as official once a recent page repeats it.
        return "official", as_of
    if fresh:
        return "reported", as_of
    publishers = {re.sub(r"^www\.", "", e["url"].split("/")[2]) for e in pages if not dated(e)}
    if len(publishers) >= 2 and not replaced:
        return "reported", as_of
    return "historical", as_of


def problems(row: dict[str, Any]) -> list[str]:
    """Everything that would make this record misleading."""
    found: list[str] = []
    say = found.append
    admission = row["admission"]
    if admission not in ADMISSIONS:
        say(f"unknown admission {admission}")
    evidence = row["evidence"]
    for item in evidence:
        if not item["url"].startswith("http") or not item["quote"] or item["kind"] not in RANK:
            say("incomplete evidence")
        for name in ("published", "effective"):
            if item.get(name) and not STAMP.match(item[name]):
                say(f"bad date {item[name]}")
        if item.get("in_force_on") and (
            item["kind"] != "legal"
            or not STAMP.match(item["in_force_on"])
            or not str(item.get("in_force_url")).startswith("http")
        ):
            say("in force without a decision or without the page that says so")
    topics = {t for e in evidence for t in e["supports"]}
    entry = [t for t in row["tariffs"] if t["scope"] == "entry"]
    for tariff in row["tariffs"]:
        price = tariff["price_vnd"]
        if type(price) is not int or not 0 <= price <= 20_000_000 or price % 500:
            say(f"price {price}")
        for low, high in (("age_from", "age_to"), ("height_from_cm", "height_to_cm")):
            if None not in (tariff[low], tariff[high]) and tariff[low] > tariff[high]:
                say(f"{low} above {high}")
    if admission != "unverified" and admission != "restricted" and "price" not in topics:
        say("admission without price evidence")
    if admission in {"free", "paid", "conditional"} and "price" in topics and not price_pages(row):
        say("no quotation states this price")
    if admission == "free" and any(t["price_vnd"] > 0 for t in entry):
        say("free with a paid entry ticket")
    if admission == "paid" and not any(t["price_vnd"] > 0 for t in row["tariffs"]):
        say("paid without a price")
    if admission == "unverified" and row["tariffs"]:
        say("unverified with a price")
    if admission in {"conditional", "restricted"} and not (
        row["price_note_vi"] or row["access_vi"]
    ):
        say("condition not explained")
    shared = row["shared_ticket"]
    if shared and (admission != "paid" or not shared.get("key") or not shared.get("name_vi")):
        say("shared ticket on a sight without a paid ticket, or without a name")
    if any(not FREE_DATE.match(day) for day in row["free_dates"]):
        say("bad free date")
    if row["free_dates"] and (admission != "paid" or not topics & {"price", "access"}):
        say("free dates without a paid ticket or evidence")
    # Two different prices for the same visitor, ticket and day cannot both be right.
    seen: dict[tuple[Any, ...], int] = {}
    for tariff in entry:
        key = tuple(tariff[f] for f in TARIFF_FIELDS if f not in {"price_vnd", "note_vi"})
        if seen.setdefault(key, tariff["price_vnd"]) != tariff["price_vnd"]:
            say(f"two prices for one ticket: {seen[key]} and {tariff['price_vnd']}")
    if (row["hours"] or row["closed_days"] or row["last_entry"]) and "hours" not in topics:
        say("hours without evidence")
    for span in row["hours"]:
        if not (TIME.match(span["open"]) and TIME.match(span["close"])):
            say("bad time")
        elif span["open"] >= span["close"] or span["close"] > "24:00":
            say(f"opens {span['open']} after closing {span['close']}")
        if not span["days"] or set(span["days"]) - set(range(1, 8)):
            say("bad weekday")
        if set(span["days"]) & set(row["closed_days"]) and not span["season_vi"]:
            say("open on a closing day")
    for day in range(1, 8):
        spans = sorted(
            (h["open"], h["close"]) for h in row["hours"] if day in h["days"] and not h["season_vi"]
        )
        if any(a[1] > b[0] for a, b in zip(spans, spans[1:], strict=False)):
            say("overlapping opening hours")
            break
    last = row["last_entry"]
    if last and row["hours"] and not any(h["open"] < last <= h["close"] for h in row["hours"]):
        say("last entry outside opening hours")
    return found


def sources(evidence: list[dict[str, Any]], topic: str) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    for item in sorted(
        (e for e in evidence if topic in e["supports"]), key=lambda e: RANK[e["kind"]]
    ):
        unique.setdefault(
            item["url"],
            {
                "publisher": item["publisher"],
                "url": item["url"],
                "kind": item["kind"],
                "published": item.get("published"),
                "effective": item.get("effective"),
            },
        )
    return list(unique.values())


def public(row: dict[str, Any]) -> dict[str, Any]:
    """The facts the app needs: no quotes, no search notes."""
    topic = "free" if row["admission"] == "free" else "price"
    price_basis, price_as_of = basis_of(price_pages(row), topic, row["price_replaced_from"])
    hours_basis, hours_as_of = basis_of(
        [e for e in row["evidence"] if "hours" in e["supports"]], "hours"
    )
    if row["admission"] == "unverified":
        price_basis = price_as_of = None
    if not (row["hours"] or row["closed_days"] or row["hours_note_vi"] or row["last_entry"]):
        hours_basis = hours_as_of = None
    return {
        "poi_id": row["poi_id"],
        "admission": row["admission"],
        "operation": row["operation"],
        "price_basis": price_basis,
        "hours_basis": hours_basis,
        "tariffs": [{f: t[f] for f in TARIFF_FIELDS} for t in row["tariffs"]],
        "shared_ticket": row["shared_ticket"],
        "free_dates": sorted(row["free_dates"]),
        "price_note_vi": row["price_note_vi"],
        "extras": row["extras"],
        "hours": row["hours"],
        "closed_days": sorted(row["closed_days"]),
        "last_entry": row["last_entry"],
        "hours_note_vi": row["hours_note_vi"],
        "booking": row["booking"],
        "access_vi": row["access_vi"],
        "price_sources": sources(row["evidence"], "price") if price_basis else [],
        "hours_sources": sources(row["evidence"], "hours") if hours_basis else [],
        "access_sources": sources(row["evidence"], "access"),
        "price_as_of": price_as_of,
        "hours_as_of": hours_as_of,
        "checked_on": CHECKED_ON,
    }


def normalized(row: dict[str, Any]) -> dict[str, Any]:
    """Every field present, unknown ones as null, and no field the schema does not know."""
    tariffs = [{f: t.get(f) for f in TARIFF_FIELDS} for t in row.get("tariffs") or []]
    return {
        "poi_id": row["poi_id"],
        "admission": row["admission"],
        "operation": row.get("operation") or "unknown",
        "tariffs": tariffs,
        "shared_ticket": row.get("shared_ticket") or None,
        "free_dates": row.get("free_dates") or [],
        "price_note_vi": row.get("price_note_vi") or None,
        "price_replaced_from": row.get("price_replaced_from") or None,
        "extras": [
            {f: e.get(f) for f in ("name_vi", "price_vnd", "unit", "mandatory", "note_vi")}
            for e in row.get("extras") or []
        ],
        "hours": [
            {f: h.get(f) for f in ("days", "open", "close", "season_vi")}
            for h in row.get("hours") or []
        ],
        "closed_days": row.get("closed_days") or [],
        "last_entry": row.get("last_entry") or None,
        "hours_note_vi": row.get("hours_note_vi") or None,
        "booking": row.get("booking"),
        "access_vi": row.get("access_vi") or None,
        "evidence": row.get("evidence") or [],
        "conflicts": row.get("conflicts") or [],
        "searched": row.get("searched") or [],
        "notes": row.get("notes") or None,
    }


def only_price(tariffs: list[dict[str, Any]], who: set[str]) -> int | None:
    """One price when there is exactly one; several prices stay in the variants."""
    prices = {
        t["price_vnd"]
        for t in tariffs
        if t["scope"] == "entry" and t["who"] in who and t["nationality"] != "foreign"
    }
    return prices.pop() if len(prices) == 1 else None


def enriched(
    row: dict[str, Any], facts: dict[str, Any], place: dict[str, Any], patch: dict[str, Any] | None
) -> dict[str, Any]:
    """The full research record kept in the data workspace."""
    return {
        "poi_id": row["poi_id"],
        "name": place["name"],
        "cluster": place["cluster"],
        "admission_status": row["admission"],
        "operating_status": row["operation"],
        "adult_price_vnd": only_price(row["tariffs"], {"adult", "all"}),
        "child_price_vnd": only_price(row["tariffs"], {"child"}),
        "price_variants": row["tariffs"],
        "shared_ticket": row["shared_ticket"],
        "free_dates": row["free_dates"],
        "price_note_vi": row["price_note_vi"],
        "price_replaced_from": row["price_replaced_from"],
        "mandatory_extra_fees": [e for e in row["extras"] if e["mandatory"]],
        "optional_extra_fees": [e for e in row["extras"] if not e["mandatory"]],
        "operating_hours": row["hours"],
        "closed_days": row["closed_days"],
        "seasonal_conditions": sorted({h["season_vi"] for h in row["hours"] if h["season_vi"]}),
        "last_entry": row["last_entry"],
        "hours_note_vi": row["hours_note_vi"],
        "booking_required": row["booking"],
        "access_notes": row["access_vi"],
        "price_source": facts["price_sources"],
        "hours_source": facts["hours_sources"],
        "source_effective_date": {"price": facts["price_as_of"], "hours": facts["hours_as_of"]},
        "verified_at": CHECKED_ON,
        "confidence": {
            "price": CONFIDENCE[facts["price_basis"]],
            "hours": CONFIDENCE[facts["hours_basis"]],
        },
        "review_status": (
            "corrected" if patch else "unverified" if not row["evidence"] else "reviewed"
        ),
        "review_reason": patch["reason"] if patch else None,
        "evidence": row["evidence"],
        "conflicting_sources": row["conflicts"],
        "searched": row["searched"],
        "research_notes": row["notes"],
    }


def price_class(facts: dict[str, Any]) -> str:
    """The single column a sight is counted in. Old prices are not counted as verified."""
    if facts["admission"] == "unverified" or facts["price_basis"] is None:
        return "restricted" if facts["admission"] == "restricted" else "unknown"
    if facts["price_basis"] == "historical":
        return "outdated"
    return str(facts["admission"])


def tally(facts: list[dict[str, Any]]) -> dict[str, int]:
    classes = Counter(price_class(f) for f in facts)
    return {
        "sights": len(facts),
        **{
            name: classes[name]
            for name in ("paid", "free", "conditional", "restricted", "outdated", "unknown")
        },
        "price_official": sum(
            f["price_basis"] == "official" and price_class(f) in {"paid", "free", "conditional"}
            for f in facts
        ),
        "hours_official": sum(f["hours_basis"] == "official" and bool(f["hours"]) for f in facts),
        "hours_reported": sum(f["hours_basis"] == "reported" and bool(f["hours"]) for f in facts),
        "hours_unknown": sum(
            not f["hours"] or f["hours_basis"] in {None, "historical"} for f in facts
        ),
    }


def main(folder: Path) -> int:
    catalog = read(CATALOG)
    places = {row["place"]["id"]: row["place"] for row in catalog["attractions"]}
    areas = {
        (region["key"], area["key"]): area["province_code"]
        for region in catalog["regions"]
        for area in region["areas"]
    }
    provinces = {r["province_code"]: r["province_name"] for r in catalog["regions"]}
    research = read(folder / "enrichment/research.json")
    reviews = {r["poi_id"]: r for r in read(folder / "enrichment/review.json")}

    errors: list[str] = []
    rows: dict[str, dict[str, Any]] = {}
    for raw in research:
        identifier = raw["poi_id"]
        if identifier in rows:
            errors.append(f"{identifier}: listed twice")
        if identifier not in places:
            errors.append(f"{identifier}: not in the catalogue")
            continue
        patch = reviews.get(identifier)
        if patch is not None and not patch.get("reason"):
            errors.append(f"{identifier}: correction without a reason")
        row = normalized({**raw, **(patch["set"] if patch else {})})
        errors.extend(f"{identifier} {places[identifier]['name']}: {p}" for p in problems(row))
        rows[identifier] = row
    tickets: dict[str, tuple[Any, ...]] = {}
    for identifier, row in rows.items():
        if shared := row["shared_ticket"]:
            same = {k: v for k, v in shared.items() if k != "area"}
            terms = (same, only_price(row["tariffs"], {"adult", "all"}))
            if tickets.setdefault(shared["key"], terms) != terms:
                errors.append(f"{identifier}: shared ticket {shared['key']} has different terms")
    errors.extend(f"{i} {p['name']}: missing" for i, p in places.items() if i not in rows)
    errors.extend(f"{i}: correction for an unknown sight" for i in reviews if i not in places)
    if errors:
        print("\n".join(errors[:80]))
        print(f"{len(errors)} problems; nothing written")
        return 1

    facts = {i: public(rows[i]) for i in places}
    document: dict[str, Any] = {
        "version": VERSION,
        "catalog_batch": catalog["batch"],
        "catalog_sha256": catalog["content_sha256"],
        "checked_on": CHECKED_ON,
        "currency": "VND",
        "places": list(facts.values()),
    }
    document["content_sha256"] = digest(document)
    write(OUTPUT, document)

    write(
        folder / "enrichment/admission-hours-v1.json",
        {
            "version": VERSION,
            "catalog_batch": catalog["batch"],
            "catalog_sha256": catalog["content_sha256"],
            "published_sha256": document["content_sha256"],
            "verified_at": CHECKED_ON,
            "currency": "VND",
            "records": [enriched(rows[i], facts[i], places[i], reviews.get(i)) for i in places],
        },
    )
    by_province: dict[str, list[dict[str, Any]]] = {}
    by_region: dict[str, list[dict[str, Any]]] = {}
    for identifier, place in places.items():
        code = areas[(place["cluster"], place["area"])]
        by_province.setdefault(code, []).append(facts[identifier])
        by_region.setdefault(place["cluster"], []).append(facts[identifier])
    total = tally(list(facts.values()))
    write(
        folder / "enrichment/coverage.json",
        {
            "version": VERSION,
            "total": total,
            "provinces": [
                {"code": code, "name": provinces.get(code, code), **tally(found)}
                for code, found in sorted(by_province.items())
            ],
            "regions": [
                {"key": r["key"], "name": r["name"], **tally(by_region.get(r["key"], []))}
                for r in catalog["regions"]
            ],
        },
    )
    print(json.dumps(total, ensure_ascii=False))
    print(document["content_sha256"])
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(Path(sys.argv[1])))
