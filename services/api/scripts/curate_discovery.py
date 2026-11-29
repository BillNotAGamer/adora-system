"""Offline, explicit geographic-reference selection. No crawler or Catalog importer.

Requires the retained GeoNames VN snapshot and accepted COD zip; publishes only
the 155 reviewed IDs below. Never selects arbitrary rows to fill a quota.
"""

import argparse
import hashlib
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/travel-data"))
from travel_data.administration import assign_province, load_boundaries  # noqa: E402

SNAPSHOT = "b02cdd564f97ad0a72953d3c4928505345389672bb2df0fbfee0eb2a36ef4c32"
COD = "0a74e8ee18eb84b21f980fa4bd2a3135d2bc42fbd6e31450472368ff48abe41b"
SELECTED = {
    "VN04": "8476903 1586185 1563704 1569779 9901119",
    "VN08": "8523172 8523173 1563287 1581349 1582467",
    "VN11": "10190084 10190085 10190088 10190111 10190113",
    "VN12": "9981494 8456741 8456727 1567878 1570815",
    "VN14": "1574561 1567681 10314511 10314687 9979189",
    "VN15": "1941664 1591522 1576303 1574362 1560349",
    "VN19": "1591566 1941662 1569093 9870058 1566319",
    "VN20": "1576633 1591435 1575896 8310990 9889681",
    "VN22": "1580410 1574507 8596063 1562118 1562590",
    "VN24": "8340753 8376651 8376652 9871416 9871614",
    "VN25": "8200850 1941659 13414697 1563229 8609247",
    "VN31": "1581298 8595206 8607262 8607267 8607268",
    "VN33": "8569691 1580142 1566346 1572508 1568540",
    "VN37": "8553344 8553380 11790575 11790584 11790610",
    "VN38": "10372294 10372288 10372295 1572614 1566166",
    "VN40": "1562798 1573524 1584909 10178226 8335436",
    "VN42": "8637684 8637570 10275134 8637569 10275080",
    "VN44": "1570837 10281266 13712904 13732545 8650938",
    "VN46": "11790585 11790588 11790946 11791565 13732518",
    "VN51": "8673428 1578500 1568770 8673396 1577892",
    "VN52": "1578624 1587924 1566106 8708574 8708580",
    "VN56": "8743151 13732507 1564770 8743152 1892831",
    "VN66": "8725173 7909755 1563281 1586896 1567723",
    "VN75": "9075811 9078327 9075941 9078358 9078359",
    "VN79": "6269574 6269588 6269583 8336098 8336058",
    "VN80": "1591409 1591594 9081460 8338035 8338036",
    "VN82": "8337952 9289657 9289658 1566838 8337674",
    "VN86": "1570332 8312599 8312598 1563926 1562693",
    "VN91": "8337074 9280704 1587761 1584393 1573620",
    "VN92": "1575948 1586203 1567788 1570864 8337039",
    "VN96": "9781876 1579291 1583016 8341103 1586443",
}
CULTURE = {"MUS", "MNMT", "HSTS", "RUIN", "TMPL", "PGDA"}
NATURAL = {"CAVE", "WTRF", "PRK", "RESN", "RESW", "PK", "MT", "LK", "BCH", "ISL"}


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def build(workspace: Path, snapshot: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    boundary = workspace / "data01b01-discovery/boundaries.zip"
    if (
        hashlib.sha256(snapshot.read_bytes()).hexdigest() != SNAPSHOT
        or hashlib.sha256(boundary.read_bytes()).hexdigest() != COD
    ):
        raise ValueError("Source snapshot mismatch")
    polygons, audit = load_boundaries(boundary)
    with zipfile.ZipFile(snapshot) as archive:
        member = archive.getinfo("VN.txt")
        if member.file_size > 40 * 1024**2:
            raise ValueError("Source member exceeds budget")
        lines = archive.read(member).decode("utf-8").splitlines()
    rows = {line.split("\t")[0]: (line.split("\t"), line) for line in lines}
    # Preserve the accepted 15 source records byte-for-field; obtain baseline from Git
    # through a caller-provided immutable copy, never silently regenerate old data.
    data = json.loads(
        (workspace / "backend-finalization-20261129/discovery-baseline.json").read_text(
            encoding="utf-8"
        )
    )
    if (
        hashlib.sha256(
            (workspace / "backend-finalization-20261129/discovery-baseline.json").read_bytes()
        ).hexdigest()
        != "7f811ad3ecca7c9bd2676e87d90f6aa948b0ae4e6be3b612ccbba9d34265a787"
        or len(data["entries"]) != 15
    ):
        raise ValueError("Expected accepted pilot discovery")
    proofs = {}
    for province, identifiers in SELECTED.items():
        for identifier in identifiers.split():
            row, original = rows[identifier]
            if row[8] != "VN" or row[7] not in CULTURE | NATURAL | {"PPLA", "PPLA2"}:
                raise ValueError("Unreviewed source type")
            lon, lat = float(row[5]), float(row[4])
            assignment = assign_province(lon, lat, polygons)
            if assignment.get("current_province_code") != province:
                raise ValueError(f"Ambiguous or conflicting province: {identifier}")
            tags = (
                ["culture", "discovery"]
                if row[7] in CULTURE
                else ["nature", "relaxation", "discovery"]
                if row[7] in NATURAL
                else ["discovery"]
            )
            entry = {
                "id": "geonames:" + identifier,
                "name": row[1],
                "familiar_name": row[1],
                "cluster": "discovery-only",
                "province_code": province,
                "province_name": assignment["current_province"],
                "latitude": lat,
                "longitude": lon,
                "entity_type": row[7],
                "source_url": f"https://www.geonames.org/{identifier}/",
                "source_record_id": identifier,
                "snapshot": SNAPSHOT,
                "observed": "2026-11-29",
                "source_modified": row[18],
                "geometry_method": "GeoNames WGS84 named-feature reference point; not an entrance",
                "licenses": ["CC-BY-4.0"],
                "license_url": "https://download.geonames.org/export/dump/readme.txt",
                "attribution": (
                    "GeoNames geographical database (CC BY 4.0); provincial "
                    "assignment derived from HDX COD-AB v02 (CC BY 3.0 IGO)"
                ),
                "provider_lineage": [
                    {"provider": "GeoNames", "dataset": "VN.zip", "source_id": identifier}
                ],
                "field_evidence": {
                    "name": "GeoNames column 2",
                    "coordinates": "GeoNames columns 5/6, WGS84",
                    "entity_type": "GeoNames column 8; not independently reclassified",
                    "province": assignment,
                    "boundary_sha256": COD,
                    "source_row_sha256": hashlib.sha256(original.encode()).hexdigest(),
                },
                "quality": "R1",
                "review_status": "geographic-reference-fields-reviewed",
                "review_scope": [
                    "snapshot row identity",
                    "name",
                    "coordinate range",
                    "unique COD interior >60m",
                    "feature class",
                    "license",
                    "editorial tags",
                ],
                "independent_entity_verification": False,
                "planning_eligible": False,
                "intent_tags": tags,
                "intent_basis": (
                    "Editorial inference from source feature code only; a town is "
                    "a geographic exploration anchor, not a verified attraction"
                ),
                "internal_only": True,
                "public_publication_eligible": False,
                "uncertainty": (
                    "Gazetteer reference, not independent field verification or popularity "
                    "ranking. Feature extents/access/operating status unknown. Legacy settlement "
                    "labels retained as source names, not current administrative status. No R2/R3, "
                    "entrance, hours, price, schedule, availability or booking claim."
                ),
            }
            data["entries"].append(entry)
            proofs[entry["id"]] = digest(entry)
    names = [(e["province_code"], e["name"].casefold()) for e in data["entries"]]
    if len(names) != len(set(names)):
        raise ValueError("Same-name identity requires review")
    counts = Counter(e["province_code"] for e in data["entries"])
    for province in data["provinces"]:
        province.update(
            entry_count=counts[province["code"]],
            shortfall=5 - counts[province["code"]],
            shortfall_reason=None,
        )
    data.update(
        version="backend-discovery-v2", verified_source_identity_entries=len(data["entries"])
    )
    return data, {
        "version": "geographic-field-review-v1",
        "source_sha256": SNAPSHOT,
        "boundary_sha256": COD,
        "boundary_audit": audit,
        "entry_digests": proofs,
        "source_rows": len(rows),
        "new_entries": len(proofs),
        "scope": "Private geographic discovery only; no independent R2 or operational eligibility",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--write-reviewed", action="store_true")
    args = parser.parse_args()
    data, review = build(args.workspace.resolve(), args.snapshot.resolve())
    if args.write_reviewed:
        for name, value in [("discovery.json", data), ("discovery-review.json", review)]:
            (ROOT / "data/demo05" / name).write_bytes(
                (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
            )
    print(
        json.dumps(
            {
                "entries": len(data["entries"]),
                "new": review["new_entries"],
                "units": len(data["provinces"]),
                "counts": {p["code"]: p["entry_count"] for p in data["provinces"]},
            }
        )
    )


if __name__ == "__main__":
    main()
