"""Build the national attraction catalogue from the reviewed data workspace.

    python services/api/scripts/build_verified_attractions.py <workspace>/verified-attractions-v2

Keeps every record of the first release unchanged, adds the newly reviewed sights and regions,
applies every quality gate and only then writes:

- `data/verified-attractions/attractions-v2.json`, shipped with the API;
- `apps/web/src/lib/travel-regions.ts`, the same region list for the website;
- `manifest.json`, `poi-provenance.json` and `coverage.json`, kept beside the sources.

Nothing is downloaded and no database is touched. `measure_region_capacity.py` then checks with the
real planner that each region can fill the number of days it advertises.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
FIRST_RELEASE = REPO / "data/verified-attractions/attractions-v1.json"
OUTPUT = REPO / "data/verified-attractions/attractions-v2.json"
WEB_REGIONS = REPO / "apps/web/src/lib/travel-regions.ts"
BATCH = "adora-national-attractions-v2"

TAXONOMIES = {
    "attraction", "beach", "cave", "historic_site", "history_museum", "island", "lake", "monument",
    "mountain", "museum", "nature_reserve", "park", "theme_park", "viewpoint", "village",
    "waterfall", "zoo",
}  # fmt: skip
TOPIC = {"c": "culture", "n": "nature", "d": "discovery"}
PHOTO_LICENSES = re.compile(r"^(CC0( 1\.0)?|CC BY(-SA)? \d\.\d( [a-z]{2})?|Public domain)$")
FACT_LICENSES = {"CC0-1.0", "CC-BY-SA-4.0", "CDLA-Permissive-2.0"}
NOT_AN_ATTRACTION = re.compile(
    r"chung cư|căn hộ|apartment|homestay|khách sạn|hotel|resort|cửa hàng|\bshop\b|showroom|siêu thị"
    r"|văn phòng|công ty|nhà hàng|karaoke|\bspa\b",
    re.IGNORECASE,
)
# Neighbouring sights that really are separate places to visit.
CLOSE_PAIRS_METRES = 30
# The same name this near in another region means one sight was listed twice.
SAME_NAME_METRES = 30_000
# Further than this from the middle of its area, a position is a mistake or the area is wrong.
AREA_RADIUS_METRES = 110_000
VIETNAM = (8.0, 23.5, 102.0, 110.0)
DURATION_BASIS = (
    "Ước tính lập kế hoạch của ADORA theo loại hình và quy mô điểm tham quan; "
    "không phải giờ do nơi quản lý công bố."
)


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value: Any) -> None:
    body = json.dumps(value, ensure_ascii=False, indent=1) + "\n"
    path.write_text(body, encoding="utf-8", newline="\n")


def digest(value: Any) -> str:
    body = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


def fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(c for c in text if c.isalnum())


def metres(a: tuple[float, float], b: tuple[float, float]) -> float:
    dlat = (a[0] - b[0]) * 110_600
    dlon = (a[1] - b[1]) * 110_600 * math.cos(math.radians(a[0]))
    return math.hypot(dlat, dlon)


def point(place: dict[str, Any]) -> tuple[float, float]:
    return place["latitude"], place["longitude"]


def full_id(raw: str) -> str:
    return raw if ":" in raw else f"wikidata:{raw}"


def citation(identifier: str) -> str:
    kind, value = identifier.split(":", 1)
    if kind == "wikidata":
        return f"https://www.wikidata.org/wiki/{value}"
    if kind == "overture":
        return "https://docs.overturemaps.org/guides/places/"
    raise ValueError(identifier)


def build_place(
    row: dict[str, str],
    region: str,
    entity: dict[str, Any],
    position: dict[str, Any],
    page: str | None,
    photo: dict[str, Any] | None,
    release: dict[str, str],
) -> dict[str, Any]:
    identifier = full_id(row["id"])
    source = "Wikidata" if identifier.startswith("wikidata:") else "Overture Maps"
    version = str(entity.get("rev") or release["retrieved_on"])
    identity_license = "CC0-1.0" if source == "Wikidata" else "CDLA-Permissive-2.0"
    article = entity.get("viwiki")
    link = (
        "https://vi.wikipedia.org/wiki/" + article.replace(" ", "_")
        if article
        else page or citation(identifier)
    )
    return {
        "id": identifier,
        "name": unicodedata.normalize("NFC", row["name"]),
        "cluster": region,
        "area": row["area"],
        "latitude": round(float(position["latitude"]), 6),
        "longitude": round(float(position["longitude"]), 6),
        "taxonomy": row["taxonomy"],
        "topics": [TOPIC[c] for c in row["topics"]],
        "quality": "R2",
        "evidence_fields": ["category", "coordinates", "identity", "name_vi"],
        "verification": [
            {
                "url": link,
                "verified_fields": ["identity", "name_vi", "category"],
                "reviewed_at": release["reviewed_on"],
                "retrieved_at": release["retrieved_on"],
                "independence": (
                    "separately-edited-reference" if article or page else "identity-record-only"
                ),
                "uncertainty": "Giờ mở cửa, giá vé và lối vào chưa được kiểm tra tại chỗ.",
                "artifact_sha256": hashlib.sha256(
                    (entity.get("ext") or article or link).encode()
                ).hexdigest(),
            }
        ],
        "geometry_method": position["method"],
        "evidence": [
            {
                "source_id": identifier,
                "snapshot": version,
                "dataset": source,
                "provider_fields": [f"{source}/identity", f"{source}/coordinates"],
                "lineage": [
                    {
                        "provider": source,
                        "dataset": source,
                        "property": "identity",
                        "record_id": row["id"],
                        "version": version,
                        "license": identity_license,
                        "update_time": None,
                    },
                    {
                        "provider": position["provider"],
                        "dataset": source,
                        "property": "coordinates",
                        "record_id": position["record"],
                        "version": version,
                        "license": position["license"],
                        "update_time": None,
                    },
                ],
            }
        ],
        "licenses": sorted({identity_license, position["license"]}),
        "source_url": citation(identifier),
        "category_label": row["label"],
        "summary": row["summary"],
        "suggested_visit_minutes": int(row["minutes"]),
        "aliases": [a for a in row["aliases"].split(";") if a],
        "verified_on": release["reviewed_on"],
        "image": photo
        and {
            "url": photo["display_url"],
            "thumbnail_url": photo["thumbnail_url"],
            "alt": photo["alt"],
            "author": photo["author"],
            "license": photo["license"],
            "license_url": photo["license_url"],
            "source_url": photo["page"],
        },
    }


def record_problems(attractions: list[dict[str, Any]]) -> list[str]:
    """Checks on single sights and between pairs of sights."""
    found: list[str] = []
    ids: set[str] = set()
    names: dict[str, list[dict[str, Any]]] = {}
    pictures: dict[str, str] = {}
    by_area: dict[str, list[dict[str, Any]]] = {}
    south, north, west, east = VIETNAM
    for row in attractions:
        place = row["place"]
        tag = f"{place['id']} {place['name']}"
        by_area.setdefault(place["area"], []).append(place)
        if place["id"] in ids:
            found.append(f"duplicate id: {tag}")
        ids.add(place["id"])
        if not (south <= place["latitude"] <= north and west <= place["longitude"] <= east):
            found.append(f"outside Vietnam: {tag}")
        if place["taxonomy"] not in TAXONOMIES:
            found.append(f"unknown category: {tag}")
        if NOT_AN_ATTRACTION.search(place["name"]):
            found.append(f"not a sight: {tag}")
        if not 30 <= len(place["summary"]) <= 260:
            found.append(f"description length {len(place['summary'])}: {tag}")
        if not 15 <= place["suggested_visit_minutes"] <= 480:
            found.append(f"visit length: {tag}")
        if not set(place["licenses"]) <= FACT_LICENSES:
            found.append(f"licence of the facts: {tag}")
        for key in {fold(label) for label in [place["name"], *place["aliases"]]}:
            for other in names.setdefault(key, []):
                if (
                    other["cluster"] == place["cluster"]
                    or metres(point(other), point(place)) < SAME_NAME_METRES
                ):
                    found.append(f"name used twice: {tag} / {other['id']} {other['name']}")
            names[key].append(place)
        image = place["image"]
        if image:
            if not PHOTO_LICENSES.match(image["license"]) or not image["author"]:
                found.append(f"photo licence or author: {tag}")
            if pictures.setdefault(image["source_url"], tag) != tag:
                found.append(f"photo reused: {tag} / {pictures[image['source_url']]}")
    for area, places in by_area.items():
        middle = (
            sorted(p["latitude"] for p in places)[len(places) // 2],
            sorted(p["longitude"] for p in places)[len(places) // 2],
        )
        for index, place in enumerate(places):
            if metres(point(place), middle) > AREA_RADIUS_METRES:
                found.append(f"far from {area}: {place['name']}")
            for other in places[index + 1 :]:
                if metres(point(place), point(other)) < CLOSE_PAIRS_METRES:
                    found.append(f"same spot: {place['name']} / {other['name']}")
    return found


def region_problems(
    attractions: list[dict[str, Any]],
    regions: list[dict[str, Any]],
    provinces: list[dict[str, str]],
    positions: dict[str, Any],
) -> list[str]:
    found: list[str] = []
    names = {p["code"]: p["name"] for p in provinces}
    if len(names) != 34:
        found.append(f"{len(names)} provincial units instead of 34")
    sights = {row["place"]["id"]: row for row in attractions}
    areas = {a["key"]: a for r in regions for a in r["areas"]}
    if len({r["slug"] for r in regions}) != len(regions):
        found.append("region slug used twice")
    for identifier, row in sights.items():
        # The current province comes from the 34-unit boundaries, not from an old address.
        if position := positions.get(identifier):
            expected = names[areas[row["place"]["area"]]["province_code"]]
            if position["province"] not in expected:
                found.append(f"province {position['province']}: {row['place']['name']}")
    for region in regions:
        own = [r for r in attractions if r["place"]["cluster"] == region["key"]]
        planned = [r for r in own if not r.get("reading_only")]
        anchor = sights.get(region["stay_anchor"])
        if not own:
            found.append(f"empty region: {region['key']}")
        if {a["key"] for a in region["areas"]} != {r["place"]["area"] for r in own}:
            found.append(f"area without sights: {region['key']}")
        if anchor is None or anchor["place"]["cluster"] != region["key"]:
            found.append(f"stay anchor: {region['key']}")
        if region["status"] == "journey_ready":
            if not 2 <= region["max_days"] <= 7 or len(planned) < 2 * region["max_days"]:
                found.append(f"{region['key']}: {len(planned)} sights, {region['max_days']} days")
            if not 1 <= region["recommended_days"] <= region["max_days"]:
                found.append(f"recommended days: {region['key']}")
        elif region["status"] != "discovery_ready":
            found.append(f"status: {region['key']}")
    return found


def web_regions(regions: list[dict[str, Any]]) -> str:
    """The region list the website needs before any request, as TypeScript."""
    rows = [
        {
            "key": r["key"],
            "slug": r["slug"],
            "name": r["name"],
            "part": r["part"],
            "maxDays": r["max_days"] if r["status"] == "journey_ready" else 0,
            "mood": r["text"]["mood"],
            "regionLabel": r["text"]["region_label"],
            "line": r["text"]["line"],
            "journeyLine": r["text"]["journey_line"],
            "stay": r["web_stay"],
        }
        for r in regions
    ]
    areas = {a["key"]: a["label"] for r in regions for a in r["areas"]}

    def literal(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False)

    lines = [
        "// Generated by services/api/scripts/build_verified_attractions.py. Do not edit by hand.",
        "",
        "export type TravelRegion = {",
        "  key: string;",
        "  slug: string;",
        "  name: string;",
        '  part: "north" | "central" | "highlands" | "south";',
        "  /** Longest itinerary the checked sights can fill; 0 when there is none yet. */",
        "  maxDays: number;",
        '  mood: "highland" | "heritage" | "coastal" | "karst" | "discovery";',
        "  regionLabel: string;",
        "  line: string;",
        "  journeyLine: string;",
        "  stay: string[];",
        "};",
        "",
        "export const TRAVEL_REGIONS: readonly TravelRegion[] = [",
    ]
    for row in rows:
        lines.append("  {")
        lines += [f"    {key}: {literal(value)}," for key, value in row.items()]
        lines.append("  },")
    lines += ["];", "", "export const AREA_NAMES: Record<string, string> = {"]
    lines += [f"  {literal(key)}: {literal(label)}," for key, label in areas.items()]
    lines += ["};", ""]
    return "\n".join(lines)


def province_coverage(
    attractions: list[dict[str, Any]],
    regions: list[dict[str, Any]],
    provinces: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """What is published in each of the 34 provincial units."""
    areas = {a["key"]: (a, r) for r in regions for a in r["areas"]}
    matrix = []
    for province in provinces:
        rows = [
            r
            for r in attractions
            if areas[r["place"]["area"]][0]["province_code"] == province["code"]
        ]
        here = {areas[r["place"]["area"]][1]["key"]: areas[r["place"]["area"]][1] for r in rows}
        ready = [r for r in here.values() if r["status"] == "journey_ready"]
        matrix.append(
            {
                **province,
                "status": (
                    "journey_ready" if ready else "discovery_ready" if rows else "not_published"
                ),
                "regions": [
                    {"name": r["name"], "status": r["status"], "max_days": r["max_days"]}
                    for r in here.values()
                ],
                "sights": len(rows),
                "plannable": sum(
                    not r.get("reading_only")
                    and areas[r["place"]["area"]][1]["status"] == "journey_ready"
                    for r in rows
                ),
                "with_photo": sum(bool(r["place"]["image"]) for r in rows),
            }
        )
    return matrix


def provenance(
    attractions: list[dict[str, Any]],
    regions: list[dict[str, Any]],
    provinces: list[dict[str, str]],
    supersedes: dict[str, str],
    excluded: list[dict[str, Any]],
    first: set[str],
) -> list[dict[str, Any]]:
    """One readable record per published sight, for people who review the data."""
    names = {p["code"]: p["name"] for p in provinces}
    areas = {a["key"]: (a, r) for r in regions for a in r["areas"]}
    merged: dict[str, list[str]] = {}
    for row in excluded:
        if row["reason_code"] == "part_of":
            merged.setdefault(row["note"].removeprefix("Thuộc "), []).append(row["name"])
    records = []
    for row in attractions:
        place = row["place"]
        area, region = areas[place["area"]]
        check = place["verification"][0]
        second = check["independence"] != "identity-record-only"
        if row.get("reading_only") or region["status"] != "journey_ready":
            publication = "published_reading_only"
        else:
            publication = "published_plannable"
        records.append(
            {
                "id": place["id"],
                "release": "v1" if place["id"] in first else "v2",
                "name": place["name"],
                "aliases": place["aliases"],
                "province_code": area["province_code"],
                "province": names[area["province_code"]],
                "region": region["name"],
                "area": area["label"],
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "position_source": place["geometry_method"],
                "category": place["category_label"],
                "description": place["summary"],
                "visit_minutes": place["suggested_visit_minutes"],
                "visit_minutes_basis": DURATION_BASIS,
                "opening_hours": None,
                "ticket_price": None,
                "sources": sorted({place["source_url"], check["url"]}),
                "licenses_of_facts": place["licenses"],
                "verified_on": place["verified_on"],
                "confidence": "high" if second else "medium",
                "replaces": sorted(k for k, v in supersedes.items() if v == place["id"]),
                "includes": merged.get(place["name"], []),
                "publication": publication,
                "region_status": region["status"],
                "image": place["image"]
                and {k: place["image"][k] for k in ("source_url", "author", "license")},
            }
        )
    return records


def main(workspace: Path) -> int:
    sources, review = workspace / "sources", workspace / "review"
    release = read(sources / "release.json")
    entities, positions = read(sources / "entities.json"), read(sources / "coordinates.json")
    pages, exclusions = read(sources / "evidence.json"), read(sources / "exclusions.json")
    regions, provinces = read(sources / "regions.json"), read(sources / "provinces.json")
    supersedes = read(sources / "supersedes.json")
    photos = read(review / "photos.json") if (review / "photos.json").exists() else {}
    with (sources / "attractions.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    first = read(FIRST_RELEASE)
    if digest({k: v for k, v in first.items() if k != "content_sha256"}) != first["content_sha256"]:
        print("The first release was altered.")
        return 1
    region_of = {a["key"]: r["key"] for r in regions for a in r["areas"]}
    attractions: list[dict[str, Any]] = [*first["attractions"]]
    for row in rows:
        record: dict[str, Any] = {
            "place": build_place(
                row,
                region_of[row["area"]],
                entities.get(row["id"], {}),
                positions[row["id"]],
                pages.get(row["id"]),
                photos.get(row["id"]),
                release,
            ),
            "editorial": row["editorial"],
            "priority": int(row["priority"]),
        }
        if row["plan"] == "no":
            record["reading_only"] = True
        attractions.append(record)
    order = {r["key"]: i for i, r in enumerate(regions)}
    attractions.sort(key=lambda r: (order[r["place"]["cluster"]], -r["priority"], r["place"]["id"]))

    known = {r["place"]["id"] for r in attractions}
    by_id = {full_id(k): v for k, v in positions.items()}
    found = [
        *record_problems(attractions),
        *region_problems(attractions, regions, provinces, by_id),
        *(f"photo of an unknown sight: {k}" for k in photos if full_id(k) not in known),
        *(f"replaced by an unknown sight: {k}" for k, v in supersedes.items() if v not in known),
    ]
    if found:
        print("Not written. Problems:", *found, sep="\n  ")
        return 1

    document: dict[str, Any] = {
        "batch": BATCH,
        "version": release["version"],
        "reviewed_on": release["reviewed_on"],
        "retrieved_on": release["retrieved_on"],
        "facts_license": "Per record: see licenses",
        # A journey saved on the first release keeps working: all of its sights are still here.
        "includes": [first["content_sha256"]],
        "regions": [{k: v for k, v in r.items() if k != "web_stay"} for r in regions],
        "supersedes": supersedes,
        "attractions": attractions,
        "excluded": [
            *first["excluded"],
            *(
                {
                    "id": r["id"],
                    "cluster": region_of[r["area"]],
                    "name": r["name"],
                    "reason_code": r["reason_code"],
                }
                for r in exclusions
            ),
        ],
    }
    document["content_sha256"] = digest(document)
    write(OUTPUT, document)
    WEB_REGIONS.write_text(web_regions(regions), encoding="utf-8", newline="\n")

    first_ids = {r["place"]["id"] for r in first["attractions"]}
    matrix = province_coverage(attractions, regions, provinces)
    write(workspace / "coverage.json", {"provinces": matrix})
    write(
        workspace / "poi-provenance.json",
        provenance(attractions, regions, provinces, supersedes, exclusions, first_ids),
    )
    inputs = sorted([*sources.glob("*"), *review.glob("photos.json")])
    manifest = {
        "batch": BATCH,
        "version": release["version"],
        "content_sha256": document["content_sha256"],
        "includes_first_release": first["content_sha256"],
        "inputs": {
            str(path.relative_to(workspace)).replace("\\", "/"): hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            for path in inputs
        },
        "published": {
            "sights": len(attractions),
            "kept_from_first_release": len(first_ids),
            "added": len(rows),
            "reading_only_sights": sum(bool(r.get("reading_only")) for r in attractions),
            "with_photo": sum(bool(r["place"]["image"]) for r in attractions),
            "journey_ready_regions": sum(r["status"] == "journey_ready" for r in regions),
            "discovery_ready_regions": sum(r["status"] == "discovery_ready" for r in regions),
            "provinces_with_sights": sum(bool(m["sights"]) for m in matrix),
        },
        "not_published": dict(Counter(r["reason_code"] for r in exclusions)),
        "regions": [
            {
                "key": r["key"],
                "name": r["name"],
                "status": r["status"],
                "max_days": r["max_days"],
                "sights": sum(a["place"]["cluster"] == r["key"] for a in attractions),
                "with_photo": sum(
                    a["place"]["cluster"] == r["key"] and bool(a["place"]["image"])
                    for a in attractions
                ),
            }
            for r in regions
        ],
        "photo_licenses": dict(Counter(p["license"] for p in photos.values())),
        "photo_rights_notes": {
            k: v["rights_note"] for k, v in photos.items() if v.get("rights_note")
        },
    }
    write(workspace / "manifest.json", manifest)
    print(json.dumps(manifest["published"], ensure_ascii=False), document["content_sha256"])
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    raise SystemExit(main(Path(sys.argv[1])))
