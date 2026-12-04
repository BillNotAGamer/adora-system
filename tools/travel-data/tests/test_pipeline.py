"""Synthetic fixtures only; never real POIs, cloud connections or live HTTP."""

import ast
import copy
import importlib.util
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from travel_data.acquire import Fetcher, osm
from travel_data.core import (
    AREAS,
    PROVINCES_34,
    REPO,
    category,
    clean_name,
    external_workspace,
    fingerprint,
    name_key,
    normalize,
    quality_summary,
    resolve,
)
from travel_data.geofabrik import extract_pbf


def fixture() -> dict[str, Any]:
    return {
        "source": "osm",
        "area": "dalat",
        **AREAS["dalat"],
        "release": "TEST ONLY SNAPSHOT",
        "retrieved_at": "2026-11-26T00:00:00Z",
        "record": {
            "type": "node",
            "id": 1,
            "lon": 108.44,
            "lat": 11.94,
            "tags": {"name": "TEST ONLY Đà Lạt", "name:en": "TEST ONLY Alias", "tourism": "museum"},
        },
    }


def test_unicode_and_vietnamese_preserved() -> None:
    value = "  Đa\u0300   La\u0323t  "
    assert clean_name(value) == "Đà Lạt"
    assert name_key(value) == "da lat"
    row = normalize(fixture())
    assert row["name"] == "TEST ONLY Đà Lạt"
    assert "TEST ONLY Alias" in row["aliases"]


@pytest.mark.parametrize(
    "lon,lat",
    [
        (None, 11.94),
        (181, 11.94),
        (108.44, -91),
        (True, 11.94),
        (float("nan"), 11.94),
        (108.44, float("inf")),
        ("108.44", 11.94),
    ],
)
def test_invalid_coordinates_quarantined(lon: Any, lat: Any) -> None:
    envelope = fixture()
    envelope["record"].update(lon=lon, lat=lat)
    row = normalize(envelope)
    assert row["quality_level"] == "R0"
    assert "invalid_or_missing_coordinates" in row["quarantine_reasons"]
    assert row["longitude"] is None
    fingerprint(row)  # NaN/Infinity cannot poison serialized quality reports.


def test_missing_name_and_outside_window() -> None:
    envelope = fixture()
    envelope["record"].update(lon=0, lat=0, tags={"tourism": "museum"})
    row = normalize(envelope)
    assert set(row["quarantine_reasons"]) == {"missing_identity", "outside_sampling_window"}


@pytest.mark.parametrize(
    "tax,expected",
    [
        ("hotel", "hotel"),
        ("hotel_supply_service", "other"),
        ("gas_station", "other"),
        ("police_station", "other"),
        ("nursery_and_gardening_store", "other"),
        ("train_station", "transport_hub"),
        ("historic_site", "attraction"),
    ],
)
def test_exact_taxonomy_mapping(tax: str, expected: str) -> None:
    assert category(tax) == expected


def test_current_overture_schema_and_field_licenses() -> None:
    envelope = fixture()
    envelope.update(source="overture", asset_url="https://example.invalid/TEST.parquet")
    envelope["record"] = {
        "id": "TEST ONLY GERS",
        "names": {"primary": "TEST ONLY", "common": {"vi": "TEST ONLY Việt"}},
        "taxonomy": {"primary": "hotel"},
        "longitude": 108.44,
        "latitude": 11.94,
        "sources": [
            {"dataset": "meta", "record_id": "TEST ONLY", "license": "CDLA-Permissive-2.0"},
            {
                "dataset": "Overture",
                "property": "/properties/confidence",
                "license": "CDLA-Permissive-2.0",
            },
        ],
    }
    row = normalize(envelope)
    assert row["quality_level"] == "R1"
    assert row["licenses"] == ["CDLA-Permissive-2.0"]
    assert row["lineage"] == envelope["record"]["sources"]
    assert "TEST ONLY" in row["aliases"]
    envelope["record"]["sources"] = [{"dataset": "TEST UNKNOWN"}]
    assert normalize(envelope)["quality_level"] == "R0"
    envelope["record"].pop("taxonomy")
    assert "missing_current_taxonomy" in normalize(envelope)["quarantine_reasons"]


def test_provenance_and_unknown_commercial_fields() -> None:
    row = normalize(fixture())
    assert row["external_id"] == "osm:node/1"
    assert row["licenses"] == ["ODbL-1.0"]
    assert row["srid"] == 4326
    assert row["commercial_status"] == "reference_only"
    assert all(
        row[key] is None
        for key in ("fees_vnd", "hotel_price_vnd", "transport_availability", "current_province")
    )
    assert not row["publication_approved"]


def test_exact_duplicates_and_deterministic_reruns() -> None:
    row = normalize(fixture())
    first = resolve([row, copy.deepcopy(row)])
    second = resolve([copy.deepcopy(row), row])
    assert first == second and first[2] == 1
    assert fingerprint(first) == fingerprint(second)


def test_ambiguous_name_geometry_never_automerges() -> None:
    first = fixture()
    second = copy.deepcopy(first)
    second["record"].update(id=2, lon=108.44001)
    entities, review, _ = resolve([normalize(first), normalize(second)])
    assert len(entities) == 2
    assert review[0]["reason"] == "name_geometry_candidate_requires_review"


def test_strong_id_geometry_and_correlated_evidence() -> None:
    first = fixture()
    first["record"]["tags"]["wikidata"] = "Q123456789"
    second = copy.deepcopy(first)
    second["record"]["id"] = 2
    entities, _, _ = resolve([normalize(first), normalize(second)])
    assert len(entities) == 1
    assert entities[0]["quality_level"] == "R1"
    assert not entities[0]["independent_evidence_verified"]
    second["record"]["lon"] += 0.1
    entities, review, _ = resolve([normalize(first), normalize(second)])
    assert len(entities) == 2
    assert any(r["reason"] == "strong_id_conflict_or_ambiguity" for r in review)


def test_same_source_identity_conflict_preserved_for_review() -> None:
    first = normalize(fixture())
    second = copy.deepcopy(first)
    second["name"] = "TEST ONLY DIFFERENT"
    entities, review, duplicates = resolve([first, second])
    assert duplicates == 0
    assert review[0]["reason"] == "conflicting_source_identity"
    assert entities[0]["quality_level"] == "R0"


def test_r0_to_r3_metrics_do_not_promote_discovery() -> None:
    row = normalize(fixture())
    entities, review, duplicates = resolve([row])
    summary = quality_summary([row], entities, review, duplicates)
    assert summary["quality_levels_records"] == {"R0": 0, "R1": 1, "R2": 0, "R3": 0}
    assert row["planning_gaps"]
    assert row["proposed_status"] == "hidden"
    assert quality_summary([], [], [], 0)["raw_candidates"] == 0


def test_workspace_isolation_and_admin_registry(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        external_workspace(REPO / "data/raw")
    assert external_workspace(tmp_path) == tmp_path.resolve()
    assert len(PROVINCES_34) == len(set(PROVINCES_34)) == 34
    assert "Quảng Nam" not in PROVINCES_34


def test_no_production_import_path() -> None:
    forbidden = {"app", "sqlalchemy", "psycopg", "google", "dotenv", "pydantic_settings"}
    for path in (REPO / "tools/travel-data").rglob("*.py"):
        if "tests" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".")[0] not in forbidden for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden


def test_bounded_fetch_and_partial_source_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "raw").mkdir()
    fetcher = Fetcher(tmp_path, budget=1024)
    responses = iter(
        [
            {"elements": [fixture()["record"]], "osm3s": {"timestamp_osm_base": "TEST ONLY"}},
            None,
        ]
    )

    def mock(request: httpx.Request) -> httpx.Response:
        value = next(responses)
        return (
            httpx.Response(502)
            if value is None
            else httpx.Response(200, stream=httpx.ByteStream(json.dumps(value).encode()))
        )

    fetcher.client.close()
    fetcher.client = httpx.Client(transport=httpx.MockTransport(mock))
    monkeypatch.setattr("travel_data.acquire.time.sleep", lambda _: None)
    rows, meta = osm(fetcher, AREAS)
    assert len(rows) == 1 and meta["partial"]
    assert len(fetcher.events) == 2
    with pytest.raises(ValueError):
        fetcher.fetch("http://127.0.0.1/production")
    fetcher.client.close()


def test_replay_detects_input_tampering(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("data_run", REPO / "tools/travel-data/run.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    (tmp_path / "input.json").write_text(json.dumps({"TEST ONLY": True}))
    with pytest.raises(ValueError, match="checksum"):
        module.verify_inputs(tmp_path, {"outputs": {"input.json": {"sha256": "wrong"}}})


def test_empty_source_and_download_budget(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "raw").mkdir()
    fetcher = Fetcher(tmp_path, budget=1000)
    fetcher.client.close()
    fetcher.client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                stream=httpx.ByteStream(b'{"elements":[],"osm3s":{"timestamp_osm_base":"TEST"}}'),
            )
        )
    )
    monkeypatch.setattr("travel_data.acquire.time.sleep", lambda _: None)
    rows, _ = osm(fetcher, AREAS)
    assert rows == []
    fetcher.budget = 1
    with pytest.raises(ValueError, match="budget"):
        fetcher.fetch("https://stac.overturemaps.org/TEST", cap=100)
    fetcher.client.close()


def test_native_node_filter_on_synthetic_osm(tmp_path: Path) -> None:
    path = tmp_path / "TEST-ONLY.osm"
    path.write_text(
        """<osm version="0.6" generator="TEST ONLY">
      <node id="1" lat="11.94" lon="108.44" version="1" timestamp="2026-11-26T00:00:00Z">
        <tag k="name" v="TEST ONLY Museum"/><tag k="tourism" v="museum"/>
      </node>
      <node id="2" lat="11.94" lon="108.44" version="1"/>
      <node id="3" lat="21.00" lon="100.00" version="1">
        <tag k="name" v="TEST ONLY Outside"/><tag k="tourism" v="hotel"/>
      </node>
    </osm>""",
        encoding="utf-8",
    )
    rows, counts, snapshot = extract_pbf(path, AREAS, "TEST", "TEST SNAPSHOT")
    assert len(rows) == 1 and rows[0]["record"]["id"] == 1
    assert counts == {"dalat|attraction": 1}
    assert snapshot == "TEST SNAPSHOT"
