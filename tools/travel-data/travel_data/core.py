"""Pure normalization, conservative resolution and proposed ADORA quality levels."""

import hashlib
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, cast

REPO = Path(__file__).resolve().parents[3]
AREAS = {
    "hanoi": {"cluster": "hanoi", "bbox": [105.75, 20.95, 105.90, 21.10]},
    "dalat": {"cluster": "dalat", "bbox": [108.38, 11.88, 108.50, 12.02]},
    "danang": {"cluster": "danang-hoian", "bbox": [108.12, 15.98, 108.29, 16.13]},
    "hoian": {"cluster": "danang-hoian", "bbox": [108.25, 15.82, 108.40, 15.95]},
}
LICENSES = {
    "meta": "CDLA-Permissive-2.0",
    "microsoft": "CDLA-Permissive-2.0",
    "brightquery": "CDLA-Permissive-2.0",
    "pinmeto": "CDLA-Permissive-2.0",
    "krick": "CDLA-Permissive-2.0",
    "dac": "CDLA-Permissive-2.0",
    "birdeye": "CDLA-Permissive-2.0",
    "renderseo": "CDLA-Permissive-2.0",
    "uberall": "CDLA-Permissive-2.0",
    "opentravel": "CDLA-Permissive-2.0",
    "alltheplaces": "CC0-1.0",
    "foursquare": "Apache-2.0",
}
PROVINCES_34 = (
    "Hà Nội",
    "Huế",
    "Hải Phòng",
    "Đà Nẵng",
    "Hồ Chí Minh",
    "Cần Thơ",
    "Lai Châu",
    "Điện Biên",
    "Sơn La",
    "Lạng Sơn",
    "Cao Bằng",
    "Tuyên Quang",
    "Lào Cai",
    "Thái Nguyên",
    "Phú Thọ",
    "Bắc Ninh",
    "Hưng Yên",
    "Ninh Bình",
    "Quảng Ninh",
    "Thanh Hóa",
    "Nghệ An",
    "Hà Tĩnh",
    "Quảng Trị",
    "Quảng Ngãi",
    "Gia Lai",
    "Khánh Hòa",
    "Lâm Đồng",
    "Đắk Lắk",
    "Đồng Nai",
    "Tây Ninh",
    "Vĩnh Long",
    "Đồng Tháp",
    "Cà Mau",
    "An Giang",
)


def fingerprint(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()


def external_workspace(path: Path) -> Path:
    resolved = path.resolve()
    if resolved == REPO or resolved.is_relative_to(REPO) or (resolved / ".git").exists():
        raise ValueError("Data workspace must be outside the application repository")
    return resolved


def clean_name(value: Any) -> str:
    return " ".join(unicodedata.normalize("NFC", value).split()) if isinstance(value, str) else ""


def name_key(value: str) -> str:
    # Matching key only, never substitute this for the retained Vietnamese display name.
    value = clean_name(value).casefold().replace("đ", "d")
    return " ".join(
        re.findall(
            r"[^\W_]+",
            "".join(
                c for c in unicodedata.normalize("NFD", value) if unicodedata.category(c) != "Mn"
            ),
        )
    )


def valid_coordinates(lon: Any, lat: Any) -> bool:
    return (
        all(
            isinstance(v, (float, int)) and not isinstance(v, bool) and math.isfinite(v)
            for v in (lon, lat)
        )
        and -180 <= lon <= 180
        and -90 <= lat <= 90
    )


def inside(lon: float, lat: float, bbox: list[float]) -> bool:
    return bbox[0] <= lon <= bbox[2] and bbox[1] <= lat <= bbox[3]


def distance(a: dict[str, Any], b: dict[str, Any]) -> float:
    lat1, lat2 = math.radians(a["latitude"]), math.radians(b["latitude"])
    dlat = lat2 - lat1
    dlon = math.radians(b["longitude"] - a["longitude"])
    return (
        6371008.8
        * 2
        * math.asin(
            min(
                1,
                math.sqrt(
                    math.sin(dlat / 2) ** 2
                    + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
                ),
            )
        )
    )


def category(taxonomy: str) -> str:
    value = taxonomy.casefold()
    if value in {
        "hotel",
        "hostel",
        "guest_house",
        "guesthouse",
        "resort",
        "lodging",
        "motel",
        "bed_and_breakfast",
    }:
        return "hotel"
    if value in {
        "airport",
        "international_airport",
        "regional_airport",
        "aerodrome",
        "bus_station",
        "bus_terminal",
        "train_station",
        "railway_station",
        "station",
        "railroad_station",
        "ferry_terminal",
        "transport_hub",
        "metro_station",
        "subway_station",
    }:
        return "transport_hub"
    if value in {
        "attraction",
        "tourist_attraction",
        "museum",
        "history_museum",
        "historic_site",
        "landmark",
        "monument",
        "temple",
        "buddhist_temple",
        "pagoda",
        "park",
        "garden",
        "botanical_garden",
        "beach",
        "viewpoint",
        "theme_park",
        "amusement_park",
        "zoo",
        "nature_reserve",
        "national_park",
        "cultural_center",
    }:
        return "attraction"
    return "other"


def normalize(envelope: dict[str, Any]) -> dict[str, Any]:
    source, row = envelope["source"], envelope["record"]
    aliases: list[str] = []
    strong: list[str] = []
    reasons: list[str] = []
    point: dict[str, Any]
    if source == "osm":
        tags = row.get("tags", {})
        name = tags.get("name:vi") or tags.get("name") or tags.get("name:en")
        aliases = [
            v for k, v in tags.items() if k.startswith("name:") or k in ("alt_name", "old_name")
        ]
        point = row if "lon" in row else row.get("center", {})
        lon, lat = point.get("lon"), point.get("lat")
        external_id = f"osm:{row['type']}/{row['id']}"
        qid = tags.get("wikidata", "")
        if re.fullmatch(r"Q[1-9][0-9]*", qid):
            strong.append("wikidata:" + qid)
        tax = (
            tags.get("tourism")
            or tags.get("railway")
            or tags.get("aeroway")
            or tags.get("amenity")
            or tags.get("highway")
            or tags.get("place")
            or "unknown"
        )
        kind = "destination" if tags.get("place") in ("city", "town") else category(tax)
        licenses = ["ODbL-1.0"]
        lineage = [{"dataset": "OpenStreetMap", "record_id": external_id}]
        source_url = f"https://www.openstreetmap.org/{row['type']}/{row['id']}"
        method = "source_point" if "lon" in row else "source_bbox_center"
        hours = tags.get("opening_hours")
        status = "unknown" if not tags.get("disused") else "possibly_closed"
    elif source == "overture":
        names = row.get("names") or {}
        common = names.get("common") or {}
        name = common.get("vi") or names.get("primary")
        aliases = list(common.values()) + [names.get("primary")]
        lon, lat = row.get("longitude"), row.get("latitude")
        external_id = "overture:" + str(row["id"])
        taxonomy = row.get("taxonomy")
        if not isinstance(taxonomy, dict) or not taxonomy.get("primary"):
            reasons.append("missing_current_taxonomy")
        tax = (taxonomy or {}).get("primary", "unknown")
        kind = category(tax)
        lineage = row.get("sources") or []
        allowed = {"CDLA-Permissive-2.0", "Apache-2.0", "CC0-1.0"}
        licenses = sorted(
            {
                code if code in allowed else "UNKNOWN"
                for s in lineage
                for code in [s.get("license") or LICENSES.get(str(s.get("dataset", "")).casefold())]
            }
        )
        if not licenses:
            licenses = ["UNKNOWN"]
        source_url = envelope["asset_url"]
        method, hours, status = (
            "source_wkb_point",
            None,
            row.get("operating_status", "unknown"),
        )
    elif source == "wikidata":
        names = row.get("labels", {})
        name = (names.get("vi") or names.get("en") or {}).get("value")
        aliases = [
            item["value"]
            for language in ("vi", "en")
            for item in row.get("aliases", {}).get(language, [])
        ]
        aliases += [v["value"] for k, v in names.items() if k in ("vi", "en")]
        coords = [
            c.get("mainsnak", {}).get("datavalue", {}).get("value", {})
            for c in row.get("claims", {}).get("P625", [])
            if c.get("rank") != "deprecated"
        ]
        point = next((c for c in coords if c.get("globe", "").endswith("Q2")), {})
        lon, lat = point.get("longitude"), point.get("latitude")
        external_id = "wikidata:" + row["id"]
        strong = [external_id]
        kind, tax = envelope.get("record_type", "other"), "wikidata_identity"
        licenses = ["CC0-1.0"]
        lineage = [
            {
                "dataset": "Wikidata",
                "record_id": row["id"],
                "revision": row.get("lastrevid"),
            }
        ]
        source_url = "https://www.wikidata.org/wiki/" + row["id"]
        method, hours, status = "source_P625", None, "unknown"
    else:
        raise ValueError("Unsupported source")
    name = clean_name(name)
    if kind == "other":
        reasons.append("taxonomy_requires_manual_mapping")
    if not name:
        reasons.append("missing_identity")
    coordinate_valid = valid_coordinates(lon, lat)
    if not coordinate_valid:
        reasons.append("invalid_or_missing_coordinates")
    elif not inside(cast(float, lon), cast(float, lat), envelope["bbox"]):
        reasons.append("outside_sampling_window")
    if "UNKNOWN" in licenses:
        reasons.append("unresolved_source_license")
    if status == "permanently_closed":
        reasons.append("source_reports_permanently_closed")
    return {
        "external_id": external_id,
        "source": source,
        "source_release": envelope["release"],
        "cluster": envelope["cluster"],
        "area": envelope["area"],
        "record_type": kind,
        "name": name,
        "aliases": sorted(
            {clean_name(v) for v in aliases if clean_name(v) and clean_name(v) != name}
        ),
        "name_key": name_key(name),
        "longitude": lon if coordinate_valid else None,
        "latitude": lat if coordinate_valid else None,
        "srid": 4326,
        "coordinate_valid": coordinate_valid,
        "geometry_method": method,
        "taxonomy": tax,
        "source_url": source_url,
        "lineage": lineage,
        "source_addresses": row.get("addresses") if source == "overture" else None,
        "licenses": licenses,
        "license_eligible_internal": "UNKNOWN" not in licenses,
        "publication_approved": False,
        "retrieved_at": envelope["retrieved_at"],
        "strong_ids": strong,
        "source_operating_status": status,
        "opening_hours_raw": hours,
        "fees_vnd": None,
        "hotel_price_vnd": None,
        "transport_availability": None,
        "current_province": None,
        "province_assignment": "unresolved_no_boundary_join",
        "quality_level": "R0" if reasons else "R1",
        "quarantine_reasons": reasons,
        "independent_evidence_verified": False,
        "planning_gaps": [
            "destination_fk_unresolved",
            "fresh_verification_missing",
            "intensity_not_evidenced",
            "minimum_duration_not_evidenced",
        ],
        "proposed_status": "hidden",
        "commercial_status": "reference_only",
    }


def resolve(
    records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    grouped: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for row in records:
        grouped[row["external_id"]][fingerprint(row)] = row
    unique = {key: dict(sorted(values.items())[0][1]) for key, values in grouped.items()}
    rows = sorted(unique.values(), key=lambda r: r["external_id"])
    entities: list[dict[str, Any]] = []
    review: list[dict[str, Any]] = []
    for key, variants in sorted(grouped.items()):
        if len(variants) > 1:
            unique[key]["quarantine_reasons"] = sorted(
                set(unique[key]["quarantine_reasons"] + ["conflicting_source_identity"])
            )
            unique[key]["quality_level"] = "R0"
            review.append(
                {
                    "id": key,
                    "reason": "conflicting_source_identity",
                    "variant_hashes": sorted(variants),
                }
            )
    for row in rows:
        matches = [e for e in entities if set(row["strong_ids"]) & set(e["strong_ids"])]
        safe = [
            e
            for e in matches
            if row["coordinate_valid"]
            and e["coordinate_valid"]
            and distance(row, e) <= 100
            and row["record_type"] == e["record_type"]
        ]
        if len(matches) == len(safe) == 1 and not row["quarantine_reasons"]:
            target = safe[0]
            target["members"].append(row)
            target["strong_ids"] = sorted(set(target["strong_ids"] + row["strong_ids"]))
            # Shared QID is identity evidence, not independent factual verification.
            target["resolution"] = "strong_id_compatible_geometry"
        else:
            if matches:
                review.append(
                    {
                        "id": row["external_id"],
                        "reason": "strong_id_conflict_or_ambiguity",
                    }
                )
            entity = dict(row)
            entity["members"] = [row]
            entity["resolution"] = "unmerged"
            entities.append(entity)
    for i, first in enumerate(entities):
        for second in entities[i + 1 :]:
            if (
                first["name_key"]
                and first["name_key"] == second["name_key"]
                and first["record_type"] == second["record_type"]
                and first["coordinate_valid"]
                and second["coordinate_valid"]
                and distance(first, second) <= 150
            ):
                review.append(
                    {
                        "ids": [first["external_id"], second["external_id"]],
                        "reason": "name_geometry_candidate_requires_review",
                    }
                )
    return entities, review, len(records) - sum(len(variants) for variants in grouped.values())


def quality_summary(
    records: list[dict[str, Any]],
    entities: list[dict[str, Any]],
    review: list[dict[str, Any]],
    exact_duplicates: int,
) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        groups[f"{row['source']}|{row['cluster']}|{row['record_type']}"].append(row)
    return {
        "raw_candidates": len(records),
        "unique_candidates": len(entities),
        "exact_source_duplicates": exact_duplicates,
        "strong_id_merges": len({r["external_id"] for r in records}) - len(entities),
        "ambiguous_review_items": len(review),
        "license_eligible_internal": sum(r["license_eligible_internal"] for r in records),
        "valid_coordinate_rate": sum(r["coordinate_valid"] for r in records) / len(records)
        if records
        else 0,
        "identity_rate": sum(bool(r["name"]) for r in records) / len(records) if records else 0,
        "quality_levels_records": {
            level: sum(r["quality_level"] == level for r in records)
            for level in ("R0", "R1", "R2", "R3")
        },
        "quality_levels_entities": {
            level: sum(r["quality_level"] == level for r in entities)
            for level in ("R0", "R1", "R2", "R3")
        },
        "independent_evidence_coverage": 0,
        "quarantined": sum(bool(r["quarantine_reasons"]) for r in records),
        "quarantine_reasons": dict(
            Counter(reason for r in records for reason in r["quarantine_reasons"])
        ),
        "missing_fields": {
            key: sum(r.get(key) is None for r in records)
            for key in (
                "current_province",
                "description",
                "minimum_minutes",
                "intensity",
                "destination_uuid",
                "opening_hours_raw",
                "fees_vnd",
                "hotel_price_vnd",
                "transport_availability",
            )
        },
        "by_source_cluster_type": {
            key: {
                "raw": len(rows),
                "license_eligible": sum(r["license_eligible_internal"] for r in rows),
                "quality": dict(Counter(r["quality_level"] for r in rows)),
            }
            for key, rows in sorted(groups.items())
        },
        "supabase_writes": 0,
        "gemini_calls": 0,
    }
