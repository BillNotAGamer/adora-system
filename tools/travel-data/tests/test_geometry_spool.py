"""R1 synthetic join, partition, index and recovery tests; no network or application DB."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from shapely.geometry import MultiPolygon

from travel_data.geometry_spool import (
    connect,
    disk_guard,
    indexed_review,
    initialize,
    publish_partitions,
    reconstruct,
    record_partition_failure,
    shared_scan,
)
from travel_data.scale import encoded, sha


def spool(tmp_path: Path) -> Any:
    db = connect(tmp_path / "fixture.sqlite")
    initialize(db)
    return db


def test_native_shared_geometry_join_and_missing_nodes(tmp_path: Path) -> None:
    source = tmp_path / "TEST-ONLY.osm"
    source.write_text(
        """<osm version="0.6" generator="TEST ONLY">
    <node id="1" lon="108.44" lat="11.94" version="1"/>
    <node id="2" lon="108.45" lat="11.94" version="1"/>
    <node id="3" lon="108.45" lat="11.95" version="1"/>
    <way id="1" version="1"><nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="1"/>
    <tag k="name" v="TEST ONLY Museum"/><tag k="tourism" v="museum"/></way>
    <way id="2" version="1"><nd ref="1"/><nd ref="999"/>
    <tag k="name" v="TEST ONLY Broken"/><tag k="tourism" v="museum"/></way>
    <relation id="1" version="1"><member type="way" ref="1" role="outer"/>
    <tag k="name" v="TEST ONLY Site"/><tag k="tourism" v="museum"/>
    <tag k="type" v="multipolygon"/></relation></osm>""",
        encoding="utf-8",
    )
    db = spool(tmp_path)
    before = sha(source)
    counts = shared_scan(source, db, lambda: None)
    assert counts["decode_passes"] == 3 and counts["located_nodes"] == 3
    assert reconstruct(db, "way", 1).equals(reconstruct(db, "relation", 1))
    assert shared_scan(source, db, lambda: None) == counts
    with pytest.raises(ValueError, match="incomplete"):
        reconstruct(db, "way", 2)
    db.execute("UPDATE relations SET members=? WHERE id=1", (json.dumps([["r", 2, "outer"]]),))
    with pytest.raises(ValueError, match="unsupported"):
        reconstruct(db, "relation", 1)
    assert sha(source) == before
    db.close()


def test_multipart_with_hole_on_disk(tmp_path: Path) -> None:
    db = spool(tmp_path)
    rings = [
        [(0, 0), (4, 0), (4, 4), (0, 4), (0, 0)],
        [(1, 1), (2, 1), (2, 2), (1, 2), (1, 1)],
        [(6, 0), (7, 0), (7, 1), (6, 1), (6, 0)],
    ]
    members = []
    for i, ring in enumerate(rings, 1):
        refs = list(range(i * 10, i * 10 + 4)) + [i * 10]
        db.execute("INSERT INTO ways VALUES(?,?,?,?)", (i, "{}", json.dumps(refs), 0))
        db.executemany(
            "INSERT INTO nodes VALUES(?,?,?)",
            [(r, *p) for r, p in zip(refs[:-1], ring[:-1], strict=True)],
        )
        members.append(["w", i, "inner" if i == 2 else "outer"])
    db.execute("INSERT INTO relations VALUES(1,'{}',?)", (json.dumps(members),))
    g = reconstruct(db, "relation", 1)
    assert isinstance(g, MultiPolygon) and g.area == 16
    assert sum(len(p.interiors) for p in g.geoms) == 1
    db.close()


def insert_feature(db: Any, key: str, x: float = 108.2, qid: str = "Q123") -> None:
    payload = encoded({"id": key, "quality": "UNASSESSED", "price_vnd": None}).decode()
    db.execute(
        "INSERT INTO features VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            key,
            "grid1-v1:+108:+16",
            payload,
            "test only",
            "attraction",
            qid,
            x,
            16.0,
            int(x / 0.002),
            8000,
        ),
    )
    db.commit()


def test_indexed_blocking_order_and_pair_cap(tmp_path: Path) -> None:
    results = []
    for reverse in (False, True):
        folder = tmp_path / str(reverse)
        folder.mkdir()
        db = spool(folder)
        for key in sorted(["osm:way/1", "osm:relation/1"], reverse=reverse):
            insert_feature(db, key)
        assert indexed_review(db) == 1
        results.append(list(db.execute("SELECT * FROM review ORDER BY a,b")))
        assert results[-1][0][2] == "compatible_strong_id_requires_review"
        db.execute("DELETE FROM review")
        with pytest.raises(OverflowError, match="pair_cap"):
            indexed_review(db, pair_cap=0)
        db.close()
    assert results[0] == results[1]


def test_partition_interrupt_relocation_and_corrupt_output(tmp_path: Path) -> None:
    db = spool(tmp_path)
    insert_feature(db, "osm:way/1")
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    contract = {"inputs": {"logical-source": "TEST HASH"}, "policy": "TEST POLICY"}
    with pytest.raises(RuntimeError):
        publish_partitions(a, db, contract, interrupt=True)
    ledger = json.loads((a / "partitions.json").read_bytes())
    assert next(iter(ledger.values()))["status"] == "FAILED"
    assert next(iter(ledger.values()))["last_successful_checkpoint"] == "pending"
    first = publish_partitions(a, db, contract)
    assert publish_partitions(a, db, contract) == first
    assert publish_partitions(b, db, contract) == first
    with pytest.raises(ValueError, match="identity"):
        publish_partitions(a, db, {"policy": "OTHER"})
    artifact = a / next(iter(first.values()))["artifact"]
    artifact.write_bytes(b"CORRUPT")
    with pytest.raises(ValueError, match="corrupt"):
        publish_partitions(a, db, contract)
    db.close()


@pytest.mark.parametrize("reason", ["memory", "cancel", "disk", "space"])
def test_resource_guards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reason: str) -> None:
    if reason == "disk":
        with (tmp_path / "large").open("wb") as stream:
            stream.truncate(29 * 1024**2)
    if reason == "space":
        monkeypatch.setattr(
            "travel_data.geometry_spool.shutil.disk_usage", lambda _: SimpleNamespace(free=0)
        )
    guard = disk_guard(
        tmp_path, lambda: 3 * 1024**3 if reason == "memory" else 0, lambda: reason == "cancel"
    )
    with pytest.raises((OverflowError, InterruptedError)):
        guard()


def test_bad_checkpoint_and_orphan_partition_fail_closed(tmp_path: Path) -> None:
    db = spool(tmp_path)
    insert_feature(db, "osm:way/1")
    (tmp_path / "partitions.json").write_bytes(b"CORRUPT")
    with pytest.raises(ValueError):
        publish_partitions(tmp_path, db, {})
    db.close()


def test_empty_requested_partition_and_failure_ledger(tmp_path: Path) -> None:
    db = spool(tmp_path)
    contract = {"windows": {"TEST": [108.1, 16.1, 108.2, 16.2]}}
    ledger = publish_partitions(tmp_path, db, contract)
    assert next(iter(ledger.values()))["candidates"] == 0
    assert next(iter(ledger.values()))["status"] == "COMPLETE"
    other = tmp_path / "failed"
    other.mkdir()
    record_partition_failure(other, contract, OverflowError("TEST CAP"))
    state = next(iter(json.loads((other / "partitions.json").read_bytes()).values()))
    assert state["status"] == "INCOMPLETE_CAP" and not state["candidate_counts_complete"]
    record_partition_failure(tmp_path, contract, RuntimeError("OTHER FAILURE"))
    assert publish_partitions(tmp_path, db, contract) == ledger
    db.close()
