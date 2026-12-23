"""Local OSM geometry coverage and deterministic geographic/category sampling."""

import hashlib
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, cast

from travel_data.core import AREAS, category, inside

PBF_HASH = "57eb223a549739f402c0911ac6db3450470d651e76003c6b2049f34446ba1ccc"


def poi_category(tags: dict[str, str]) -> str:
    for key in ("tourism", "leisure", "historic", "railway", "aeroway", "amenity", "building"):
        value = tags.get(key, "")
        result = category(value)
        if result != "other":
            return result
        if key == "historic" and value in {
            "castle",
            "memorial",
            "ruins",
            "archaeological_site",
            "prison",
        }:
            return "attraction"
    return "other"


def stratified_sample(rows: list[dict[str, Any]], per_cell_type: int = 8) -> list[dict[str, Any]]:
    """4x4 equal-angle cells per window; stable SHA rank, never source-prefix order."""
    buckets: dict[tuple[str, str, int, int], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        x1, y1, x2, y2 = cast(list[float], AREAS[row["area"]]["bbox"])
        col = min(3, max(0, int((row["record"]["lon"] - x1) / (x2 - x1) * 4)))
        line = min(3, max(0, int((row["record"]["lat"] - y1) / (y2 - y1) * 4)))
        buckets[(row["area"], row["record_type"], col, line)].append(row)
    chosen = []
    for _key, values in sorted(buckets.items()):
        chosen += sorted(
            values,
            key=lambda r: hashlib.sha256(
                f"{r['record']['type']}/{r['record']['id']}".encode()
            ).hexdigest(),
        )[:per_cell_type]
    return sorted(chosen, key=lambda r: (r["area"], r["record"]["type"], r["record"]["id"]))


def geometry_from_way(refs: list[int], locations: dict[int, tuple[float, float]]) -> Any:
    from shapely.geometry import LineString, Polygon

    if not refs or any(ref not in locations for ref in refs):
        raise ValueError("incomplete_node_locations")
    points = [locations[ref] for ref in refs]
    if len(points) >= 4 and refs[0] == refs[-1]:
        geometry = Polygon(points)
    elif len(points) >= 2:
        geometry = LineString(points)
    else:
        raise ValueError("insufficient_way_nodes")
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("invalid_way_geometry")
    return geometry


def relation_geometry(
    members: list[tuple[int, str]],
    ways: dict[int, dict[str, Any]],
    locations: dict[int, tuple[float, float]],
) -> Any:
    from shapely.geometry import LineString
    from shapely.ops import polygonize_full, unary_union

    rings: dict[str, list[Any]] = {"outer": [], "inner": []}
    for identifier, role in members:
        if identifier not in ways or role not in ("", "outer", "inner"):
            raise ValueError("incomplete_or_unsupported_relation_members")
        refs = ways[identifier]["refs"]
        if any(ref not in locations for ref in refs):
            raise ValueError("incomplete_relation_locations")
        rings["inner" if role == "inner" else "outer"].append(
            LineString([locations[r] for r in refs])
        )
    if not rings["outer"]:
        raise ValueError("missing_outer_ring")
    results = {}
    for role, lines in rings.items():
        if not lines:
            continue
        polygons, cuts, dangles, invalid = polygonize_full(lines)
        if not cuts.is_empty or not dangles.is_empty or not invalid.is_empty:
            raise ValueError("unclosed_relation_rings")
        results[role] = unary_union(polygons)
    geometry = results["outer"]
    if "inner" in results:
        if not geometry.covers(results["inner"]):
            raise ValueError("inner_outside_outer")
        geometry = geometry.difference(results["inner"])
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("invalid_relation_geometry")
    return geometry


def extract_coverage(
    path: Path, retrieved_at: str, candidate_output: Path | None = None
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    import osmium
    from shapely.geometry import box, mapping

    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != PBF_HASH:
            raise ValueError("Pinned PBF checksum mismatch")
    ways: dict[int, dict[str, Any]] = {}
    relations: dict[int, dict[str, Any]] = {}
    needed_members: set[int] = set()
    issues: list[dict[str, Any]] = []
    caps = {"national_named_geometries": 30000, "referenced_nodes": 600000, "relations": 1000}

    class Candidates(osmium.SimpleHandler):
        def way(self, way: Any) -> None:
            tags = dict(way.tags)
            if not (tags.get("name") or tags.get("name:vi")) or poi_category(tags) == "other":
                return
            if len(ways) >= caps["national_named_geometries"]:
                raise ValueError("named_geometry_cap_exceeded")
            ways[way.id] = {
                "id": way.id,
                "type": "way",
                "version": way.version,
                "timestamp": str(way.timestamp),
                "tags": tags,
                "refs": [n.ref for n in way.nodes],
            }

        def relation(self, relation: Any) -> None:
            tags = dict(relation.tags)
            if not (tags.get("name") or tags.get("name:vi")) or poi_category(tags) == "other":
                return
            if tags.get("type") not in ("multipolygon", "site"):
                return
            if len(relations) >= caps["relations"]:
                raise ValueError("relation_cap_exceeded")
            if any(m.type != "w" for m in relation.members):
                issues.append(
                    {"id": f"osm:relation/{relation.id}", "reason": "unsupported_non_way_members"}
                )
                return
            members = [(m.ref, m.role) for m in relation.members]
            needed_members.update(identifier for identifier, _ in members)
            relations[relation.id] = {
                "id": relation.id,
                "type": "relation",
                "version": relation.version,
                "timestamp": str(relation.timestamp),
                "tags": tags,
                "members": members,
            }

    reader = osmium.io.Reader(str(path), osmium.osm.WAY | osmium.osm.RELATION)
    snapshot = reader.header().get("osmosis_replication_timestamp")
    try:
        osmium.apply(
            reader,
            osmium.filter.KeyFilter(
                "tourism", "leisure", "historic", "railway", "aeroway", "amenity", "building"
            ),
            Candidates(),
        )
    finally:
        reader.close()

    class Members(osmium.SimpleHandler):
        def way(self, way: Any) -> None:
            ways.setdefault(
                way.id,
                {"id": way.id, "type": "way", "tags": {}, "refs": [n.ref for n in way.nodes]},
            )

    if needed_members:
        reader = osmium.io.Reader(str(path), osmium.osm.WAY)
        try:
            osmium.apply(reader, osmium.filter.IdFilter(list(needed_members)), Members())
        finally:
            reader.close()
    refs = {ref for way in ways.values() for ref in way["refs"]}
    if len(refs) > caps["referenced_nodes"]:
        raise ValueError("referenced_node_cap_exceeded")
    locations: dict[int, tuple[float, float]] = {}

    class Locations(osmium.SimpleHandler):
        def node(self, node: Any) -> None:
            if node.location.valid():
                locations[node.id] = (node.location.lon, node.location.lat)

    reader = osmium.io.Reader(str(path), osmium.osm.NODE)
    try:
        osmium.apply(reader, osmium.filter.IdFilter(list(refs)), Locations())
    finally:
        reader.close()
    rows = []
    area_boxes = {key: box(*value["bbox"]) for key, value in AREAS.items()}
    for row in [*ways.values(), *relations.values()]:
        kind = poi_category(row["tags"])
        if kind == "other":
            continue
        try:
            geometry = (
                geometry_from_way(row["refs"], locations)
                if row["type"] == "way"
                else relation_geometry(row["members"], ways, locations)
            )
        except ValueError as error:
            issues.append({"id": f"osm:{row['type']}/{row['id']}", "reason": str(error)})
            continue
        point = geometry.representative_point()
        for area, config in AREAS.items():
            if not geometry.intersects(area_boxes[area]):
                continue
            if not inside(point.x, point.y, cast(list[float], config["bbox"])):
                issues.append(
                    {
                        "id": f"osm:{row['type']}/{row['id']}",
                        "area": area,
                        "reason": "geometry_intersects_but_representative_point_outside",
                    }
                )
                continue
            record = {k: v for k, v in row.items() if k not in ("refs", "members")}
            record.update(lon=point.x, lat=point.y)
            rows.append(
                {
                    "source": "osm",
                    "area": area,
                    **config,
                    "release": snapshot,
                    "retrieved_at": retrieved_at,
                    "record_type": kind,
                    "record": record,
                    "geometry": mapping(geometry),
                    "original_geometry_type": geometry.geom_type,
                    "representative_point_method": "point_on_surface_not_verified_entrance",
                }
            )
    selected = stratified_sample(rows)
    if candidate_output is not None:
        import json

        with candidate_output.open("x", encoding="utf-8") as output:
            json.dump(rows, output, ensure_ascii=False, sort_keys=True)
    return selected, {
        "caps": caps,
        "national_way_candidates": len(ways),
        "national_relation_candidates": len(relations),
        "referenced_nodes": len(refs),
        "located_nodes": len(locations),
        "in_window_candidates": len(rows),
        "selected": len(selected),
        "sampling": "4x4 cells x category, cap8, SHA256 rank",
        "by_geometry": dict(Counter(r["record"]["type"] for r in selected)),
        "issues": issues,
        "snapshot": snapshot,
    }
