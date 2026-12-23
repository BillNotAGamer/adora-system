"""R2 isolated subprocess/CLI fixtures. No real-source override is exposed by the CLI."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from travel_data.execution_safety import inspect_run
from travel_data.scale import encoded, sha


def prepare(workspace: Path) -> None:
    import osmium

    directory = workspace / "pilot-20261126-c/raw"
    directory.mkdir(parents=True)
    (workspace / "data01b01-discovery").mkdir()
    (workspace / "data01b01-discovery/boundaries.zip").write_bytes(b"SYNTHETIC NOT COD")
    xml = directory / "TEST-ONLY.osm"
    xml.write_text(
        '<osm version="0.6" generator="R2 TEST ONLY">'
        '<node id="14000000001" lon="105.80" lat="21.05" version="1"/>'
        '<node id="14000000002" lon="105.81" lat="21.05" version="1"/>'
        '<node id="14000000003" lon="105.81" lat="21.06" version="1"/>'
        '<way id="1" version="1"><nd ref="14000000001"/><nd ref="14000000002"/>'
        '<nd ref="14000000003"/><nd ref="14000000001"/>'
        '<tag k="tourism" v="museum"/><tag k="name" v="TEST ONLY Museum"/></way>'
        '<relation id="1" version="1"><member type="way" ref="1" role="outer"/>'
        '<tag k="name" v="TEST ONLY Relation"/><tag k="tourism" v="museum"/>'
        '<tag k="type" v="multipolygon"/></relation></osm>',
        encoding="utf-8",
    )
    with osmium.SimpleWriter(directory / "vietnam.osm.pbf") as writer:
        for feature in osmium.FileProcessor(xml):
            writer.add(feature)


def cli(workspace: Path, *args: str, expected: int = 0) -> dict[str, Any]:
    process = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), str(workspace), *args],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
    )
    log = {
        "arguments": list(args),
        "exit": process.returncode,
        "stdout": process.stdout,
        "stderr": process.stderr,
        "synthetic_only": True,
    }
    logs = workspace / "cli-evidence"
    logs.mkdir(exist_ok=True)
    (logs / f"{len(list(logs.iterdir())):03}.json").write_bytes(encoded(log))
    assert process.returncode == expected, log
    return log


@pytest.mark.parametrize(
    "cap",
    [
        "ways",
        "relations",
        "members",
        "nodes",
        "way-refs",
        "record",
        "fanout",
        "disk",
        "cancel",
    ],
)
def test_full_cli_caps_cannot_complete(tmp_path: Path, cap: str) -> None:
    prepare(tmp_path)
    cli(tmp_path, "run", "--run", "r2-cap", "--diagnostic-cap", cap, expected=1)
    root = tmp_path / "data01b02a-national-engineering/r2-cap"
    result = inspect_run(root)
    assert not result["complete"] and not (root / "manifest.json").exists()
    assert not result["lock_present"]
    states = json.loads((root / "partitions.json").read_bytes())
    assert {s["status"] for s in states.values()} == (
        {"FAILED"} if cap == "cancel" else {"INCOMPLETE_CAP"}
    )
    assert all(not s["candidate_counts_complete"] for s in states.values())


@pytest.mark.parametrize(
    "fault, disposition",
    [
        ("initialized", "INCOMPLETE_SOURCE_RESTART_NEW_RUN"),
        ("discovery-complete", "INCOMPLETE_SOURCE_RESTART_NEW_RUN"),
        ("scan-checkpoint", "UNPUBLISHED_REVIEW_RESTART_NEW_RUN"),
        ("materialized", "UNPUBLISHED_REVIEW_RESTART_NEW_RUN"),
        ("partition-pending", "UNPUBLISHED_REVIEW_RESTART_NEW_RUN"),
        ("partition-renamed", "UNPUBLISHED_REVIEW_RESTART_NEW_RUN"),
    ],
)
def test_child_crash_inspection_and_explicit_fresh_restart(
    tmp_path: Path, fault: str, disposition: str
) -> None:
    prepare(tmp_path)
    cli(tmp_path, "run", "--run", "r2-crash", "--diagnostic-fault", fault, expected=93)
    root = tmp_path / "data01b02a-national-engineering/r2-crash"
    before = {p.name: sha(p) for p in root.iterdir() if p.is_file()}
    result = inspect_run(root)
    assert result["decision"] == disposition and result["lock_present"]
    assert result["lock_owner"] == "NOT_PRESENT"
    cli(tmp_path, "inspect", "--run", "r2-crash")
    assert {p.name: sha(p) for p in root.iterdir() if p.is_file()} == before
    if fault in ("partition-pending", "partition-renamed"):
        expected = (
            "CHECKPOINTED_UNPUBLISHED"
            if fault == "partition-pending"
            else "RENAMED_ORPHAN_REQUIRES_REVIEW"
        )
        assert expected in {s["disposition"] for s in result["partitions"].values()}
    cli(tmp_path, "run", "--run", "r2-refused", "--restart-from", "r2-crash", expected=1)
    cli(
        tmp_path,
        "run",
        "--run",
        "r2-restarted",
        "--restart-from",
        "r2-crash",
        "--authorize-restart",
    )
    restarted = root.parent / "r2-restarted"
    assert inspect_run(restarted)["complete"]
    assert {p.name: sha(p) for p in root.iterdir() if p.is_file()} == before
    cli(tmp_path, "replay", "--run", "r2-restarted")
    cli(tmp_path, "run", "--run", "r2-restarted", expected=1)
    cli(
        tmp_path,
        "run",
        "--run",
        "r2-another",
        "--restart-from",
        "r2-restarted",
        "--authorize-restart",
        expected=1,
    )


def test_corrupt_complete_pending_and_forged_completion(tmp_path: Path) -> None:
    prepare(tmp_path)
    cli(tmp_path, "run", "--run", "r2-good")
    root = tmp_path / "data01b02a-national-engineering/r2-good"
    assert inspect_run(root)["complete"]
    manifest = json.loads((root / "manifest.json").read_bytes())
    ledger = json.loads((root / "partitions.json").read_bytes())
    key = next(iter(ledger))
    artifact = root / ledger[key]["artifact"]
    original = artifact.read_bytes()
    artifact.write_bytes(b"CORRUPT TEST")
    assert inspect_run(root)["decision"] == "CORRUPT_REVIEW_NEW_RUN"
    cli(tmp_path, "replay", "--run", "r2-good", expected=1)
    artifact.write_bytes(original)
    ledger[key]["status"] = "INCOMPLETE_CAP"
    (root / "partitions.json").write_bytes(encoded(ledger))
    manifest["outputs"]["partitions.json"] = sha(root / "partitions.json")
    (root / "manifest.json").write_bytes(encoded(manifest))
    assert not inspect_run(root)["complete"]
    (root / "partitions.json").write_bytes(b"BROKEN CHECKPOINT")
    assert inspect_run(root)["decision"] == "CORRUPT_REVIEW_NEW_RUN"
    cli(
        tmp_path,
        "run",
        "--run",
        "r2-pending",
        "--diagnostic-fault",
        "partition-pending",
        expected=93,
    )
    pending_root = root.parent / "r2-pending"
    next(pending_root.glob("grid*.pending")).write_bytes(b"CORRUPT PENDING")
    assert inspect_run(pending_root)["decision"] == "CORRUPT_REVIEW_NEW_RUN"


def test_full_cli_actual_disk_budget_and_active_lock(tmp_path: Path) -> None:
    prepare(tmp_path)
    cli(tmp_path, "run", "--run", "r2-actual-disk", "--test-fill-disk", expected=1)
    root = tmp_path / "data01b02a-national-engineering/r2-actual-disk"
    assert not inspect_run(root)["complete"]
    water = json.loads((root / "high-water.json").read_bytes())
    assert water["limit"] == 28 * 1024**2 and water["bytes"] > water["limit"]
    assert sum(p.stat().st_size for p in root.iterdir()) < 32 * 1024**2
    cli(tmp_path, "run", "--run", "r2-dead", "--diagnostic-fault", "initialized", expected=93)
    dead = root.parent / "r2-dead"
    (dead / "execution.lock").write_bytes(encoded({"pid": os.getpid()}))
    cli(
        tmp_path,
        "run",
        "--run",
        "r2-new",
        "--restart-from",
        "r2-dead",
        "--authorize-restart",
        expected=1,
    )
    assert not (root.parent / "r2-new").exists()


def child() -> None:
    """Synthetic-only process wrapper; production CLI never accepts these overrides."""
    from shapely.geometry import box

    import run_geometry_r1 as runner

    workspace = Path(sys.argv[1])
    patch = pytest.MonkeyPatch()
    patch.setattr(runner, "PBF_HASH", sha(workspace / "pilot-20261126-c/raw/vietnam.osm.pbf"))
    patch.setattr(runner, "BOUNDARY_HASH", sha(workspace / "data01b01-discovery/boundaries.zip"))

    def boundaries(_: Path) -> tuple[list[tuple[dict[str, Any], Any]], dict[str, Any]]:
        return (
            [({"adm1_name1": "TEST ONLY", "adm1_pcode": "TEST"}, box(100, 10, 110, 24))],
            {"synthetic_only": True},
        )

    patch.setattr(runner, "load_boundaries", boundaries)
    args = sys.argv[2:]
    if "--test-fill-disk" in args:
        args.remove("--test-fill-disk")
        original = runner.__dict__["disk_guard"]

        def filled(root: Path, *a: Any, **kw: Any) -> Any:
            with (root / "TEST-SPARSE-LOGICAL-SIZE").open("wb") as stream:
                stream.truncate(28 * 1024**2 + 1)
            return original(root, *a, **kw)

        patch.setattr(runner, "disk_guard", filled)
    sys.argv = [str(Path(runner.__file__)), *args, "--workspace", str(workspace)]
    runner.main()


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    child()
