"""Validated COD-AB boundaries and conservative offline point assignment."""

import json
import math
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any


def boundary_edges(geometry: Any) -> Counter[tuple[tuple[float, ...], ...]]:
    """Exact undirected nonzero segment multiset: bounded, no quadratic Hausdorff scan."""
    result: Counter[tuple[tuple[float, ...], ...]] = Counter()
    polygons = [geometry] if geometry.geom_type == "Polygon" else list(geometry.geoms)
    for polygon in polygons:
        if polygon.geom_type != "Polygon":
            raise ValueError("Nonpolygonal repair output requires manual review")
        for ring in [polygon.exterior, *polygon.interiors]:
            points = list(ring.coords)
            for first, second in zip(points, points[1:], strict=False):
                if first != second:
                    result[tuple(sorted((first, second)))] += 1
    return result


def load_boundaries(path: Path) -> tuple[list[tuple[dict[str, Any], Any]], dict[str, Any]]:
    import shapely
    from shapely.geometry import shape
    from shapely.validation import explain_validity

    with zipfile.ZipFile(path) as archive:
        member = archive.getinfo("vnm_admin1.geojson")
        if member.file_size > 60_000_000:
            raise ValueError("Boundary member size cap exceeded")
        document = json.loads(archive.read(member))
    if document.get("crs", {}).get("properties", {}).get("name") != "urn:ogc:def:crs:OGC:1.3:CRS84":
        raise ValueError("Explicit longitude/latitude CRS84 required")
    features = document["features"]
    if len(features) != 34 or len({f["properties"]["adm1_pcode"] for f in features}) != 34:
        raise ValueError("Exactly 34 unique province codes required")
    polygons, repairs = [], []
    for feature in features:
        properties = feature["properties"]
        if properties.get("version") != "v02" or properties.get("adm0_pcode") != "VN":
            raise ValueError("Unexpected boundary identity/version")
        geometry = shape(feature["geometry"])
        if not geometry.is_valid:
            reason = explain_validity(geometry)
            derived = shapely.make_valid(geometry)
            area_delta = abs(derived.area - geometry.area) / geometry.area
            same_edges = boundary_edges(geometry) == boundary_edges(derived)
            if area_delta > 1e-10 or not same_edges:
                raise ValueError("Boundary repair materially changes geometry; review required")
            repairs.append(
                {
                    "code": properties["adm1_pcode"],
                    "reason": reason,
                    "method": "GEOS make_valid linework",
                    "relative_area_delta": area_delta,
                    "exact_boundary_segment_multiset_preserved": same_edges,
                }
            )
            geometry = derived
        if (
            geometry.geom_type not in ("Polygon", "MultiPolygon")
            or not geometry.is_valid
            or geometry.is_empty
        ):
            raise ValueError("Valid polygonal province geometry required")
        if not (
            -180 <= geometry.bounds[0] <= geometry.bounds[2] <= 180
            and -90 <= geometry.bounds[1] <= geometry.bounds[3] <= 90
        ):
            raise ValueError("Invalid WGS84 boundary extent")
        polygons.append((properties, geometry))
    return polygons, {
        "features": len(polygons),
        "valid_features": 34,
        "crs": "CRS84",
        "source_version": "v02",
        "valid_on": sorted({p["valid_on"] for p, _ in polygons}),
        "geos_version": shapely.geos_version_string,
        "repairs": repairs,
        "derived_geometry_not_official_accuracy_certification": True,
        "multipart_features": sum(g.geom_type == "MultiPolygon" for _, g in polygons),
    }


def assign_province(
    lon: float,
    lat: float,
    polygons: list[tuple[dict[str, Any], Any]],
    clearance_meters: float = 60,
) -> dict[str, Any]:
    from shapely.geometry import Point
    from shapely.ops import nearest_points

    point = Point(lon, lat)
    matches = [(properties, g) for properties, g in polygons if g.covers(point)]
    if len(matches) != 1:
        return {
            "current_province": None,
            "province_assignment": "outside_or_ambiguous",
            "matching_provinces": len(matches),
        }
    properties, geometry = matches[0]
    near = nearest_points(point, geometry.boundary)[1]
    separation = math.hypot(
        (lon - near.x) * 111320 * math.cos(math.radians(lat)), (lat - near.y) * 110574
    )
    if separation <= clearance_meters:
        return {
            "current_province": None,
            "province_assignment": "border_clearance_review",
            "approx_boundary_distance_meters": round(separation, 2),
        }
    return {
        "current_province": properties["adm1_name1"],
        "current_province_code": properties["adm1_pcode"],
        "province_assignment": "COD_AB_v02_derived_geometry_unique_interior",
        "approx_boundary_distance_meters": round(separation, 2),
    }
