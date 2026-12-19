"""Build the verified-attraction catalogue from the reviewed data workspace.

    python services/api/scripts/build_verified_attractions.py <workspace>/verified-attractions-v1

Reads the reviewed sources, applies every quality gate and only then writes
`data/verified-attractions/attractions-v1.json` (shipped with the API) and
`manifest.json` (kept beside the sources). Nothing is downloaded and no database is touched.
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
OUTPUT = REPO / "data/verified-attractions/attractions-v1.json"
BATCH = "adora-verified-attractions-v1"

CLUSTER = {"hanoi": "hanoi", "danang": "danang-hoian", "hoian": "danang-hoian", "dalat": "dalat"}
PROVINCE = {"hanoi": "Hà Nội", "danang": "Đà Nẵng", "hoian": "Đà Nẵng", "dalat": "Lâm Đồng"}
# south, north, west, east: the area a one-day outing from the centre can reach.
BOUNDS = {
    "hanoi": (20.90, 21.15, 105.70, 105.96),
    "danang": (15.93, 16.25, 107.95, 108.36),
    "hoian": (15.74, 15.95, 108.08, 108.40),
    "dalat": (11.64, 12.25, 108.20, 108.75),
}
TAXONOMIES = {
    "attraction", "beach", "historic_site", "history_museum", "monument", "museum", "park",
    "theme_park", "viewpoint", "waterfall", "zoo",
}  # fmt: skip
TOPIC = {"c": "culture", "n": "nature", "d": "discovery"}
PHOTO_LICENSES = re.compile(r"^(CC0( 1\.0)?|CC BY(-SA)? \d\.\d( [a-z]{2})?|Public domain)$")
NOT_AN_ATTRACTION = re.compile(
    r"chung cư|căn hộ|apartment|homestay|khách sạn|hotel|resort|cửa hàng|shop|showroom|siêu thị"
    r"|văn phòng|công ty|nhà hàng|karaoke|spa\b",
    re.IGNORECASE,
)
# Neighbouring sights that really are separate places to visit.
CLOSE_PAIRS_METRES = 30
MINIMUM_PER_CLUSTER = 35
MINIMUM_PER_INTEREST = 7
MINIMUM_PHOTO_SHARE = 0.9


def digest(value: Any) -> str:
    body = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


def fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(c for c in text if c.isalnum())


def metres(a: dict[str, Any], b: dict[str, Any]) -> float:
    dlat = (a["latitude"] - b["latitude"]) * 110_600
    dlon = (a["longitude"] - b["longitude"]) * 110_600 * math.cos(math.radians(a["latitude"]))
    return math.hypot(dlat, dlon)


def citation(identifier: str) -> str:
    kind, value = identifier.split(":", 1)
    if kind == "wikidata":
        return f"https://www.wikidata.org/wiki/{value}"
    return f"https://commons.wikimedia.org/?curid={value}"


def build_place(
    row: dict[str, str],
    entity: dict[str, Any],
    override: dict[str, Any] | None,
    photo: dict[str, Any] | None,
    reviewed_on: str,
    retrieved_on: str,
) -> dict[str, Any]:
    raw_id = row["id"]
    identifier = raw_id if ":" in raw_id else f"wikidata:{raw_id}"
    source = "Wikidata" if identifier.startswith("wikidata:") else "Wikimedia Commons"
    version = str(entity.get("rev") or retrieved_on)
    if override:
        latitude, longitude = override["latitude"], override["longitude"]
        method = override["method"]
    else:
        latitude, longitude = entity["coord"][0]
        method = "wikidata-coordinate"
    lineage = [
        {
            "provider": source,
            "dataset": source,
            "property": prop,
            "record_id": raw_id,
            "version": version,
            "license": "CC0-1.0",
            "update_time": None,
        }
        for prop in ("identity", "coordinates")
    ]
    if override:
        lineage[1] |= {"provider": override["provider"], "record_id": override["record"]}
    article = entity.get("viwiki")
    checked = article or entity.get("cat") or row["name"]
    verification = [
        {
            "url": (
                "https://vi.wikipedia.org/wiki/" + article.replace(" ", "_")
                if article
                else citation(identifier)
            ),
            "verified_fields": ["identity", "name_vi", "category"],
            "reviewed_at": reviewed_on,
            "retrieved_at": retrieved_on,
            "independence": "separately-edited-reference",
            "uncertainty": "Giờ mở cửa, giá vé và lối vào chưa được kiểm tra tại chỗ.",
            "artifact_sha256": hashlib.sha256((entity.get("ext") or checked).encode()).hexdigest(),
        }
    ]
    image = None
    if photo:
        image = {
            "url": photo["display_url"],
            "thumbnail_url": photo["thumbnail_url"],
            "alt": photo["alt"],
            "author": photo["author"],
            "license": photo["license"],
            "license_url": photo["license_url"],
            "source_url": photo["page"],
        }
    return {
        "id": identifier,
        "name": unicodedata.normalize("NFC", row["name"]),
        "cluster": CLUSTER[row["area"]],
        "area": row["area"],
        "latitude": round(float(latitude), 6),
        "longitude": round(float(longitude), 6),
        "taxonomy": row["taxonomy"],
        "topics": [TOPIC[c] for c in row["topics"]],
        "quality": "R2",
        "evidence_fields": ["category", "coordinates", "identity", "name_vi"],
        "verification": verification,
        "geometry_method": method,
        "evidence": [
            {
                "source_id": identifier,
                "snapshot": version,
                "dataset": source,
                "provider_fields": [f"{source}/identity", f"{source}/coordinates"],
                "lineage": lineage,
            }
        ],
        "licenses": ["CC0-1.0"],
        "source_url": citation(identifier),
        "category_label": row["label"],
        "summary": row["summary"],
        "suggested_visit_minutes": int(row["minutes"]),
        "aliases": [a for a in row["aliases"].split(";") if a],
        "verified_on": reviewed_on,
        "image": image,
    }


def problems(attractions: list[dict[str, Any]], photos: dict[str, Any]) -> list[str]:
    found: list[str] = []
    names: dict[str, str] = {}
    seen: set[str] = set()
    for row in attractions:
        place = row["place"]
        tag = f"{place['id']} {place['name']}"
        if place["id"] in seen:
            found.append(f"duplicate id: {tag}")
        seen.add(place["id"])
        south, north, west, east = BOUNDS[place["area"]]
        if not (south <= place["latitude"] <= north and west <= place["longitude"] <= east):
            found.append(f"outside {place['area']}: {tag}")
        if place["taxonomy"] not in TAXONOMIES:
            found.append(f"unknown category: {tag}")
        if NOT_AN_ATTRACTION.search(place["name"]):
            found.append(f"not a sight: {tag}")
        if not 30 <= len(place["summary"]) <= 260:
            found.append(f"description length: {tag}")
        if not 15 <= place["suggested_visit_minutes"] <= 480:
            found.append(f"visit length: {tag}")
        for label in [place["name"], *place["aliases"]]:
            key = f"{place['cluster']}/{fold(label)}"
            if names.setdefault(key, place["id"]) != place["id"]:
                found.append(f"name used twice: {tag} / {names[key]}")
        if place["image"] and not PHOTO_LICENSES.match(place["image"]["license"]):
            found.append(f"photo licence {place['image']['license']}: {tag}")
        if place["image"] and not place["image"]["author"]:
            found.append(f"photo has no author: {tag}")
    for index, row in enumerate(attractions):
        for other in attractions[index + 1 :]:
            a, b = row["place"], other["place"]
            if a["cluster"] == b["cluster"] and metres(a, b) < CLOSE_PAIRS_METRES:
                found.append(f"same spot: {a['name']} / {b['name']} {metres(a, b):.0f} m")
    used = Counter(p["sha1"] for p in photos.values())
    found += [f"photo reused: {sha}" for sha, count in used.items() if count > 1]
    for cluster in sorted(set(CLUSTER.values())):
        rows = [r["place"] for r in attractions if r["place"]["cluster"] == cluster]
        if len(rows) < MINIMUM_PER_CLUSTER:
            found.append(f"{cluster}: only {len(rows)} attractions")
        share = sum(bool(p["image"]) for p in rows) / max(1, len(rows))
        if share < MINIMUM_PHOTO_SHARE:
            found.append(f"{cluster}: photos {share:.0%}")
        for topic in TOPIC.values():
            if sum(topic in p["topics"] for p in rows) < MINIMUM_PER_INTEREST:
                found.append(f"{cluster}: too few {topic} places")
    return found


def main(workspace: Path) -> int:
    sources, review = workspace / "sources", workspace / "review"
    release = json.loads((sources / "release.json").read_text(encoding="utf-8"))
    entities = json.loads((sources / "entities.json").read_text(encoding="utf-8"))
    overrides = json.loads((sources / "coordinates.json").read_text(encoding="utf-8"))
    exclusions = json.loads((sources / "exclusions.json").read_text(encoding="utf-8"))
    photos = json.loads((review / "photos.json").read_text(encoding="utf-8"))
    with (sources / "attractions.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    attractions = [
        {
            "place": build_place(
                row,
                entities.get(row["id"], {}),
                overrides.get(row["id"]),
                photos.get(row["id"]),
                release["reviewed_on"],
                release["retrieved_on"],
            ),
            "editorial": row["editorial"],
            "priority": int(row["priority"]),
        }
        for row in rows
    ]
    attractions.sort(key=lambda r: (r["place"]["cluster"], -r["priority"], r["place"]["id"]))
    known = {r["id"] for r in rows}
    found = problems(attractions, {k: v for k, v in photos.items() if k in known})
    if found:
        print("Not written. Problems:", *found, sep="\n  ")
        return 1

    document: dict[str, Any] = {
        "batch": BATCH,
        "version": release["version"],
        "reviewed_on": release["reviewed_on"],
        "retrieved_on": release["retrieved_on"],
        "facts_license": "CC0-1.0",
        "attractions": attractions,
        "excluded": exclusions,
    }
    document["content_sha256"] = digest(document)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )

    coverage = {}
    for area in BOUNDS:
        places = [r["place"] for r in attractions if r["place"]["area"] == area]
        coverage[area] = {
            "province": PROVINCE[area],
            "attractions": len(places),
            "with_photo": sum(bool(p["image"]) for p in places),
            "by_category": dict(Counter(p["category_label"] for p in places).most_common()),
        }
    manifest = {
        "batch": BATCH,
        "version": release["version"],
        "status": "qualified",
        "content_sha256": document["content_sha256"],
        "inputs": {
            str(path.relative_to(workspace)).replace("\\", "/"): hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            for path in sorted([*sources.glob("*"), review / "photos.json"])
        },
        "coverage": coverage,
        "excluded": len(exclusions),
        "photo_licenses": dict(
            Counter(photos[r["id"]]["license"] for r in rows if r["id"] in photos)
        ),
        "photo_rights_notes": {
            k: v["rights_note"] for k, v in photos.items() if v.get("rights_note")
        },
        "rollback": "Set ADORA_CLOUD_CATALOG_PROFILE back to its previous value.",
    }
    (workspace / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    summary = {"sha256": document["content_sha256"], "coverage": coverage}
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    raise SystemExit(main(Path(sys.argv[1])))
