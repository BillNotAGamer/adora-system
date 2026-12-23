"""Synthetic, nonproduction fixtures; live evidence is evaluated only by explicit batch builds."""

import copy
import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any

import duckdb
import pytest
from shapely.geometry import Polygon, box, mapping

from travel_data.administration import assign_province, boundary_edges, load_boundaries
from travel_data.core import normalize, resolve
from travel_data.coverage import (
    geometry_from_way,
    poi_category,
    relation_geometry,
    stratified_sample,
)
from travel_data.hardening import TAXONOMY_REVIEW, assess_hardened, reviewed_evidence
from travel_data.sampling import overture_query


def envelope(identifier: int = 1, kind: str = "way") -> dict[str, Any]:
    return {
        "source": "osm",
        "area": "dalat",
        "cluster": "dalat",
        "bbox": [108.38, 11.88, 108.50, 12.02],
        "release": "TEST ONLY",
        "retrieved_at": "2026-11-26T00:00:00Z",
        "record_type": "attraction",
        "record": {
            "id": identifier,
            "type": kind,
            "lon": 108.44,
            "lat": 11.94,
            "tags": {"name": "TEST ONLY museum", "tourism": "museum"},
        },
    }


def test_complete_way_point_is_in_polygon_not_verified_entrance() -> None:
    locations = {1: (0.0, 0.0), 2: (3.0, 0.0), 3: (0.0, 3.0)}
    geometry = geometry_from_way([1, 2, 3, 1], locations)
    assert geometry.covers(geometry.representative_point())
    assert geometry.geom_type == "Polygon"
    assert geometry_from_way([1, 2], locations).geom_type == "LineString"


@pytest.mark.parametrize("refs", [[1, 9], [1], []])
def test_incomplete_way_never_invents_coordinates(refs: list[int]) -> None:
    with pytest.raises(ValueError):
        geometry_from_way(refs, {1: (0.0, 0.0)})


def test_multipolygon_hole_and_missing_member() -> None:
    coords = {
        1: (0.0, 0.0),
        2: (4.0, 0.0),
        3: (4.0, 4.0),
        4: (0.0, 4.0),
        5: (1.0, 1.0),
        6: (2.0, 1.0),
        7: (2.0, 2.0),
        8: (1.0, 2.0),
    }
    ways = {10: {"refs": [1, 2, 3, 4, 1]}, 11: {"refs": [5, 6, 7, 8, 5]}}
    shape = relation_geometry([(10, "outer"), (11, "inner")], ways, coords)
    assert shape.area == 15
    with pytest.raises(ValueError, match="incomplete"):
        relation_geometry([(99, "outer")], ways, coords)


def test_relation_dangling_edges_fail_closed() -> None:
    with pytest.raises(ValueError, match="unclosed"):
        relation_geometry([(1, "outer")], {1: {"refs": [1, 2]}}, {1: (0.0, 0.0), 2: (1.0, 1.0)})


def test_mixed_osm_namespaces_do_not_merge() -> None:
    rows = [normalize(envelope(1, kind)) for kind in ("node", "way", "relation")]
    entities, queue, duplicates = resolve(rows)
    assert len(entities) == 3 and duplicates == 0
    assert len(queue) == 3  # Coincident names produce review pairs, not automatic merges.


def test_stratified_selection_is_order_invariant_and_not_prefix() -> None:
    rows = [envelope(i) for i in range(30)]
    selected = stratified_sample(rows, 3)
    assert selected == stratified_sample(list(reversed(rows)), 3)
    assert len(selected) == 3
    assert selected != rows[:3]
    rows[-1]["record"]["lon"] = 108.49
    assert len(stratified_sample(rows, 3)) == 4


@pytest.mark.parametrize(
    "tags,expected",
    [
        ({"tourism": "museum"}, "attraction"),
        ({"historic": "prison"}, "attraction"),
        ({"building": "hotel"}, "hotel"),
        ({"amenity": "police_station"}, "other"),
        ({"shop": "hotel_supply_service"}, "other"),
        ({"leisure": "garden"}, "attraction"),
    ],
)
def test_category_filter(tags: dict[str, str], expected: str) -> None:
    assert poi_category(tags) == expected


def provinces() -> list[tuple[dict[str, Any], Any]]:
    return [
        ({"adm1_name1": "TEST WEST", "adm1_pcode": "T1"}, box(0, 0, 1, 1)),
        ({"adm1_name1": "TEST EAST", "adm1_pcode": "T2"}, box(1, 0, 2, 1)),
    ]


def test_shared_border_clearance_offshore_and_island() -> None:
    assert assign_province(0.5, 0.5, provinces())["current_province_code"] == "T1"
    assert assign_province(1, 0.5, provinces())["current_province"] is None
    assert (
        assign_province(0.99999, 0.5, provinces())["province_assignment"]
        == "border_clearance_review"
    )
    assert assign_province(9, 9, provinces())["current_province"] is None
    islands = provinces() + [({"adm1_name1": "TEST ISLAND", "adm1_pcode": "TI"}, box(3, 3, 4, 4))]
    assert assign_province(3.5, 3.5, islands)["current_province_code"] == "TI"


def test_overlapping_boundaries_unresolved() -> None:
    overlapping = provinces() + [({"adm1_name1": "TEST OVERLAP"}, box(0.2, 0.2, 0.8, 0.8))]
    assert assign_province(0.5, 0.5, overlapping)["matching_provinces"] == 2


def boundary_archive(
    path: Path, *, count: int = 34, crs: str = "urn:ogc:def:crs:OGC:1.3:CRS84"
) -> None:
    features = [
        {
            "properties": {
                "adm1_pcode": f"VN{i}",
                "adm0_pcode": "VN",
                "version": "v02",
                "valid_on": "TEST ONLY",
            },
            "geometry": mapping(box(i, 0, i + 0.5, 1)),
        }
        for i in range(count)
    ]
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "vnm_admin1.geojson",
            json.dumps({"crs": {"properties": {"name": crs}}, "features": features}),
        )


def test_boundary_count_crs_and_exact_edge_guard(tmp_path: Path) -> None:
    path = tmp_path / "boundaries.zip"
    boundary_archive(path)
    polygons, audit = load_boundaries(path)
    assert len(polygons) == audit["valid_features"] == 34
    assert boundary_edges(box(0, 0, 1, 1)) == boundary_edges(
        Polygon([(1, 1), (1, 0), (0, 0), (0, 1)])
    )
    boundary_archive(path, count=63)
    with pytest.raises(ValueError, match="34"):
        load_boundaries(path)
    boundary_archive(path, crs="EPSG:3857")
    with pytest.raises(ValueError, match="CRS84"):
        load_boundaries(path)


def evidence(tmp_path: Path) -> dict[str, Any]:
    payload = b"<p>TEST ONLY museum in Da Lat</p>"
    (tmp_path / "page.html").write_bytes(payload)
    return {
        "external_id": "osm:way/1",
        "file": "page.html",
        "sha256": hashlib.sha256(payload).hexdigest(),
        "decision": "verified_identity",
        "independence": "first_party_independent_of_osm",
        "http_status": 200,
        "reviewer": "TEST REVIEW",
        "reviewed_at": "TEST DATE",
        "verified_fields": ["identity", "category", "locality"],
        "required_text": ["TEST ONLY museum"],
        "record_type": "attraction",
        "cluster": "dalat",
    }


def test_unreviewed_correlated_failed_and_conflicting_evidence_never_promotes(
    tmp_path: Path,
) -> None:
    review = evidence(tmp_path)
    assert reviewed_evidence(review, tmp_path)
    for key, value in [
        ("decision", "candidate"),
        ("http_status", 403),
        ("reviewer", ""),
        ("independence", "correlated_osm"),
        ("coordinate_conflict", True),
    ]:
        changed = {**review, key: value}
        assert not reviewed_evidence(changed, tmp_path)
    with pytest.raises(ValueError, match="checksum"):
        reviewed_evidence({**review, "sha256": "bad"}, tmp_path)


def test_reviewed_r2_is_field_scoped_not_r3_or_publication(tmp_path: Path) -> None:
    review = evidence(tmp_path)
    shape = [({"adm1_name1": "TEST PROVINCE", "adm1_pcode": "TEST"}, box(108, 11, 109, 13))]
    source = [envelope()]
    before = copy.deepcopy(source)
    records, _, _, summary = assess_hardened(source, shape, [review], tmp_path)
    assert source == before
    assert records[0]["quality_level"] == "R2"
    assert records[0]["publication_approved"] is False
    assert records[0]["fees_vnd"] is None and records[0]["proposed_status"] == "hidden"
    assert summary["quality_levels_records"]["R3"] == 0
    assert summary["independent_evidence_coverage"] == 1
    assert records == assess_hardened(source, shape, [review], tmp_path)[0]
    assert assess_hardened([], shape, [], tmp_path)[3]["raw_candidates"] == 0
    rejected = {**review, "decision": "candidate"}
    assert assess_hardened(source, shape, [rejected], tmp_path)[0][0]["quality_level"] == "R1"


def test_quarantine_coverage_not_silently_reclassified() -> None:
    assert len(TAXONOMY_REVIEW) == 12
    assert "unmapped" in TAXONOMY_REVIEW["beer_garden"]
    assert "false_positive" in TAXONOMY_REVIEW["police_station"]


def test_overture_query_executes_on_local_parquet_and_rejects_false_positives(
    tmp_path: Path,
) -> None:
    connection = duckdb.connect()
    path = tmp_path / "synthetic.parquet"
    connection.execute("""CREATE TABLE sample AS SELECT range::VARCHAR id, 1 AS version,
        {'primary':'TEST ONLY'} AS names,
        {'primary': CASE WHEN range=0 THEN 'gas_station'
              WHEN range=1 THEN 'beer_garden' ELSE 'hotel' END} AS taxonomy,
        'TEST ONLY' basic_category, .1 confidence, 'unknown' operating_status,
        [] sources, [] addresses, {'xmin':108.44,'ymin':11.94} bbox,
        from_hex('010100000000000000000000000000000000000000') geometry FROM range(30)""")
    connection.execute("COPY sample TO ? (FORMAT PARQUET)", [str(path)])
    query = overture_query([108.38, 11.88, 108.50, 12.02])
    rows = connection.execute(query, [[str(path)], 108.38, 108.50, 11.88, 12.02]).fetchall()
    assert len(rows) == 8
    assert not {"0", "1"} & {r[0] for r in rows}
    assert rows == connection.execute(query, [[str(path)], 108.38, 108.50, 11.88, 12.02]).fetchall()
    connection.close()


def test_overture_invalid_rectangle_rejected() -> None:
    with pytest.raises(ValueError):
        overture_query([0, 0, float("nan"), 1])
