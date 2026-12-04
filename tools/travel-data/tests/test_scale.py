"""Synthetic scaling tests. Never source new records or touch accepted batch paths."""

import json
from pathlib import Path
from typing import Any

import pytest
from shapely.geometry import MultiPolygon, box

from travel_data.scale import atomic, encoded, identity, ownership, process, sha


def row(i: int = 1, kind: str = "node") -> dict[str, Any]:
    return {
        "source": "osm",
        "source_type": kind,
        "source_id": i,
        "quality_level": "R0",
        "provenance": {"license": "ODbL-1.0", "snapshot": "TEST ONLY"},
        "price_vnd": None,
    }


def inputs(tmp_path: Path) -> dict[Path, str]:
    source = tmp_path / "synthetic-source"
    source.write_bytes(b"TEST ONLY FIXTURE")
    return {source: sha(source)}


def test_partition_and_multipart_ownership() -> None:
    owner, refs = ownership(box(105.9, 20.9, 106.1, 21.1))
    assert owner in refs and len(refs) == 4
    assert (
        ownership(MultiPolygon([box(105.1, 20.1, 105.2, 20.2), box(106.1, 21.1, 106.2, 21.2)]))[0]
        in refs
    )
    assert ownership(box(105.9, 20.9, 106.1, 21.1)) == (owner, refs)


def test_namespace_and_order_independence(tmp_path: Path) -> None:
    source = inputs(tmp_path)
    rows = [row(1, kind) for kind in ("node", "way", "relation")]
    a = process(tmp_path / "a", source, ["TEST"], rows + rows)
    b = process(tmp_path / "b", source, ["TEST"], reversed(rows + rows))
    assert a["retained"] == 3 and a["duplicate_observations"] == 3
    assert a["output_sha256"] == b["output_sha256"]
    assert len({identity(r) for r in rows}) == 3


@pytest.mark.parametrize("failure", ["before_checkpoint", "staging", "publication"])
def test_interruptions_resume_without_duplicate_output(tmp_path: Path, failure: str) -> None:
    source = inputs(tmp_path)
    root = tmp_path / "run"
    with pytest.raises(RuntimeError):
        process(root, source, ["TEST"], [row()], fail_at=failure)
    assert not (root / "records.jsonl").exists()
    state = process(root, source, ["TEST"], [row()])
    assert state["status"] == "COMPLETE" and state["retained"] == 1
    assert process(root, source, ["TEST"], []) == state


@pytest.mark.parametrize("target", ["checkpoint.json", "stage.sqlite", "records.jsonl"])
def test_corrupt_completed_state_rejected(tmp_path: Path, target: str) -> None:
    source = inputs(tmp_path)
    root = tmp_path / "run"
    process(root, source, ["TEST"], [row()])
    (root / target).write_bytes(b"CORRUPT")
    with pytest.raises((ValueError, KeyError)):
        process(root, source, ["TEST"], [])


def test_missing_intermediate_and_wrong_input(tmp_path: Path) -> None:
    source = inputs(tmp_path)
    root = tmp_path / "run"
    process(root, source, ["TEST"], [])
    (root / "stage.sqlite").unlink()
    with pytest.raises(FileNotFoundError):
        process(root, source, ["TEST"], [])
    with pytest.raises(ValueError, match="input_hash"):
        process(tmp_path / "wrong", {next(iter(source)): "bad"}, [], [])


def test_policy_identity_and_duplicate_execution(tmp_path: Path) -> None:
    source = inputs(tmp_path)
    root = tmp_path / "run"
    process(root, source, ["TEST"], [])
    checkpoint = json.loads((root / "checkpoint.json").read_bytes())
    checkpoint["contract"]["policy_sha256"] = "OTHER POLICY"
    (root / "checkpoint.json").write_bytes(encoded(checkpoint))
    with pytest.raises(ValueError, match="incompatible"):
        process(root, source, ["TEST"], [])
    (root / "execution.lock").write_bytes(b"OTHER EXECUTION")
    with pytest.raises(FileExistsError):
        process(root, source, ["TEST"], [])


@pytest.mark.parametrize("kwargs", [{"cap": 0}, {"disk_cap": 1}])
def test_caps_are_incomplete_not_success(tmp_path: Path, kwargs: dict[str, int]) -> None:
    source = inputs(tmp_path)
    root = tmp_path / "run"
    with pytest.raises(OverflowError):
        process(
            root,
            source,
            ["TEST"],
            [row()],
            cap=kwargs.get("cap", 5000),
            disk_cap=kwargs.get("disk_cap", 32 * 1024 * 1024),
        )
    assert json.loads((root / "checkpoint.json").read_bytes())["status"] == "INCOMPLETE_CAP"
    assert not (root / "records.jsonl").exists()


def test_conflicts_preserve_all_claims_no_quality_promotion(tmp_path: Path) -> None:
    source = inputs(tmp_path)
    root = tmp_path / "run"
    state = process(root, source, ["A", "B"], [row(), {**row(), "name": "CONFLICT"}])
    assert state["conflicting_identities"] == 1 and state["retained"] == 1
    output = json.loads((root / "records.jsonl").read_bytes())
    assert output["review_required"] and len(output["observations"]) == 2
    assert all(
        r["price_vnd"] is None and r["provenance"]["license"] == "ODbL-1.0"
        for r in output["observations"]
    )
    with pytest.raises(ValueError, match="promotion"):
        process(tmp_path / "promotion", source, ["TEST"], [{**row(), "quality_level": "R2"}])


def test_canonical_serialization_and_historical_bytes(tmp_path: Path) -> None:
    a, b = {"vi": "Đà Lạt", "n": 1}, {"n": 1, "vi": "Đà Lạt"}
    assert encoded(a) == encoded(b) and b"\r" not in encoded(a)
    lf = tmp_path / "lf"
    crlf = tmp_path / "crlf"
    lf.write_bytes(encoded(a))
    crlf.write_bytes(encoded(a).replace(b"\n", b"\r\n"))
    original = crlf.read_bytes()
    assert sha(lf) != sha(crlf)
    assert encoded(json.loads(lf.read_bytes())) == encoded(json.loads(crlf.read_bytes()))
    assert crlf.read_bytes() == original


def test_atomic_interruption_keeps_prior_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "checkpoint.json"
    atomic(path, {"status": "PENDING"})
    before = path.read_bytes()

    def interrupt(*args: Any) -> None:
        raise OSError("TEST ONLY interrupt before replace")

    monkeypatch.setattr("travel_data.scale.os.replace", interrupt)
    with pytest.raises(OSError):
        atomic(path, {"status": "COMPLETE"})
    assert path.read_bytes() == before and path.with_suffix(".json.pending").exists()


def test_empty_replay_adapter_change_and_orphan_output(tmp_path: Path) -> None:
    source = inputs(tmp_path)
    state = process(tmp_path / "empty", source, ["TEST"], [], implementation_hash="ADAPTER1")
    assert state["retained"] == 0 and state["status"] == "COMPLETE"
    assert (
        process(tmp_path / "empty", source, ["TEST"], [], implementation_hash="ADAPTER1") == state
    )
    with pytest.raises(ValueError, match="incompatible"):
        process(tmp_path / "empty", source, ["TEST"], [], implementation_hash="ADAPTER2")
    orphan = tmp_path / "orphan"
    orphan.mkdir()
    (orphan / "records.jsonl").write_bytes(b"TEST ONLY UNACCEPTED")
    with pytest.raises(ValueError, match="orphan"):
        process(orphan, source, ["TEST"], [])
