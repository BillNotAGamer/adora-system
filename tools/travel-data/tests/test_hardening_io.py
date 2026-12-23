"""Native synthetic OSM and bounded mocked acquisition; no live service calls."""

import hashlib
import json
from pathlib import Path

import httpx
import pytest

from collect_boundaries import METADATA, bounded_get
from extract_nodes import extract_nodes
from harden import compute
from travel_data.coverage import extract_coverage


def test_native_mixed_geometry_extraction_and_incomplete_geometry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "synthetic.osm"
    path.write_text(
        """<osm version="0.6" generator="TEST ONLY">
      <node id="1" lon="108.44" lat="11.94" version="1"/>
      <node id="2" lon="108.441" lat="11.94" version="1"/>
      <node id="3" lon="108.441" lat="11.941" version="1"/>
      <node id="4" lon="108.44" lat="11.941" version="1"/>
      <way id="1" version="1"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="1"/>
        <tag k="name" v="TEST ONLY museum"/><tag k="tourism" v="museum"/></way>
      <way id="2" version="1"><nd ref="1"/><nd ref="999"/>
        <tag k="name" v="TEST ONLY incomplete hotel"/><tag k="tourism" v="hotel"/></way>
      <relation id="1" version="1"><member type="way" ref="1" role="outer"/>
        <tag k="type" v="multipolygon"/><tag k="name" v="TEST ONLY site"/>
        <tag k="tourism" v="attraction"/></relation>
    </osm>""",
        encoding="utf-8",
    )
    # Pin the test-only fixture rather than weakening the production checksum guard.
    monkeypatch.setattr(
        "travel_data.coverage.PBF_HASH", hashlib.sha256(path.read_bytes()).hexdigest()
    )
    rows, metadata = extract_coverage(path, "TEST ONLY", tmp_path / "pool.json")
    assert {(r["record"]["type"], r["record"]["id"]) for r in rows} == {("way", 1), ("relation", 1)}
    assert metadata["referenced_nodes"] == 5 and metadata["located_nodes"] == 4
    assert any(r["reason"] == "incomplete_node_locations" for r in metadata["issues"])
    assert all(
        r["representative_point_method"] == "point_on_surface_not_verified_entrance" for r in rows
    )
    retained = json.loads((tmp_path / "pool.json").read_text())
    key = lambda row: (row["record"]["type"], row["record"]["id"])  # noqa: E731
    assert sorted(retained, key=key) == sorted(json.loads(json.dumps(rows)), key=key)


def test_pin_mismatch_rejected_before_native_reader(tmp_path: Path) -> None:
    path = tmp_path / "wrong.pbf"
    path.write_bytes(b"TEST ONLY")
    with pytest.raises(ValueError, match="checksum"):
        extract_coverage(path, "TEST ONLY")


def test_future_node_sampling_native_determinism_and_false_positive_filter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "nodes.osm"
    path.write_text(
        '<osm version="0.6" generator="TEST ONLY">'
        + "".join(
            f'<node id="{i}" version="1" lon="108.44" lat="11.94">'
            f'<tag k="name" v="TEST ONLY {i}"/><tag k="tourism" v="museum"/></node>'
            for i in range(1, 31)
        )
        + '<node id="99" version="1" lon="108.44" lat="11.94">'
        '<tag k="name" v="TEST ONLY GAS"/><tag k="amenity" v="gas_station"/></node></osm>'
    )
    monkeypatch.setattr("extract_nodes.PBF_HASH", hashlib.sha256(path.read_bytes()).hexdigest())
    first = extract_nodes(path, "TEST ONLY")
    assert first == extract_nodes(path, "TEST ONLY")
    assert len(first) == 8 and all(r["record"]["id"] != 99 for r in first)
    assert [r["record"]["id"] for r in first] != list(range(1, 9))


def test_boundary_http_caps_failures_and_no_arbitrary_hosts(tmp_path: Path) -> None:
    with httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"TEST"))
    ) as client:
        result = bounded_get(client, METADATA, tmp_path / "ok", 4)
        assert result["bytes"] == 4
        with pytest.raises(ValueError, match="cap"):
            bounded_get(client, METADATA, tmp_path / "too-big", 3)
        with pytest.raises(ValueError, match="endpoints"):
            bounded_get(client, "https://example.com/anything", tmp_path / "bad", 4)
    with (
        httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(503))) as client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        bounded_get(client, METADATA, tmp_path / "failed", 100)
    assert not (tmp_path / "failed").exists()


def test_hardened_replay_rejects_escaped_or_modified_inputs(tmp_path: Path) -> None:
    (tmp_path / "manifests").mkdir()
    manifest = tmp_path / "manifests/batch.json"
    manifest.write_text(json.dumps({"inputs": [{"path": "../../escaped", "sha256": "wrong"}]}))
    with pytest.raises(ValueError, match="Input"):
        compute(tmp_path, tmp_path)
    (tmp_path / "input").write_text("TEST ONLY")
    manifest.write_text(json.dumps({"inputs": [{"path": "input", "sha256": "wrong"}]}))
    with pytest.raises(ValueError, match="Input"):
        compute(tmp_path, tmp_path)
