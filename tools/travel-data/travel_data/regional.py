"""Versioned B02B-02 sample adapter; accepted historical adapters remain immutable."""

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

from benchmark_scale import available_memory
from harden import BOUNDARY_HASH, peak_working_set
from travel_data.administration import load_boundaries
from travel_data.coverage import PBF_HASH
from travel_data.execution_safety import Telemetry, inspect_run
from travel_data.geometry_spool import (
    connect,
    disk_guard,
    indexed_review,
    initialize,
    materialize,
    publish_partitions,
    record_partition_failure,
    shared_scan,
)
from travel_data.scale import atomic, encoded, sha


def scope() -> dict[str, Any]:
    return {
        "version": "b02b02-regional-v1",
        "windows": {
            "VN04": [106.181, 22.663, 106.331, 22.813],
            "VN22": [107.438, 20.893, 107.588, 21.043],
            "VN79": [106.590, 10.836, 106.740, 10.986],
        },
    }


def scope_hash(value: dict[str, Any]) -> str:
    if value != scope():
        raise ValueError("unauthorized_scope")
    return hashlib.sha256(encoded(value)).hexdigest()


def contract(workspace: Path) -> dict[str, Any]:
    base = Path(__file__).resolve().parents[1]
    names = [
        "run_regional.py",
        "benchmark_scale.py",
        "run_geometry_r1.py",
        "harden.py",
        "travel_data/regional.py",
        "travel_data/regional_supervisor.py",
        "travel_data/scale.py",
        "travel_data/geometry_spool.py",
        "travel_data/execution_safety.py",
        "travel_data/administration.py",
        "travel_data/core.py",
        "travel_data/coverage.py",
    ]
    inputs = {
        "pilot-20261126-c/raw/vietnam.osm.pbf": PBF_HASH,
        "data01b01-discovery/boundaries.zip": BOUNDARY_HASH,
    }
    for name, digest in inputs.items():
        if sha(workspace / name) != digest:
            raise ValueError("source_pin_mismatch")
    return {
        "schema": "b02b02-geometry-v1",
        "scope": scope(),
        "scope_sha256": scope_hash(scope()),
        "windows": scope()["windows"],
        "inputs": inputs,
        "policies": {name: sha(base / name) for name in sorted(names)},
        "sample_only": True,
        "quality_promotion": False,
    }


def verify(root: Path, expected: dict[str, Any]) -> dict[str, Any]:
    if not inspect_run(root)["complete"]:
        raise ValueError("incomplete_or_corrupt_sample")
    manifest: dict[str, Any] = json.loads((root / "manifest.json").read_bytes())
    if manifest["contract"] != expected:
        raise ValueError("scope_policy_or_input_mismatch")
    db = sqlite3.connect(f"file:{(root / 'spool.sqlite').as_posix()}?mode=ro", uri=True)
    try:
        publish_partitions(root, db, expected)  # COMPLETE branches verify only.
    finally:
        db.close()
    return manifest


def worker(workspace: Path, run: Path, token: str) -> None:
    from travel_data.regional_supervisor import Process

    root = run / "data"
    root.mkdir(exist_ok=False)
    with Process(os.getpid()) as process:
        atomic(
            run / "identity.json",
            {
                "pid": os.getpid(),
                "parent": os.getppid(),
                "token": token,
                "creation": process.creation,
                "scope_sha256": scope_hash(scope()),
            },
        )
    deadline = time.perf_counter() + 10
    while not (run / "admit.flag").exists():
        if time.perf_counter() > deadline:
            raise RuntimeError("supervisor_admission_missing")
        time.sleep(0.02)
    expected = contract(workspace)
    atomic(
        root / "plan.json",
        {
            "contract": expected,
            "workers": 1,
            "memory": 2**31,
            "logical_files": 32 * 1024**2,
            "reserve": 4 * 1024**2,
        },
    )
    atomic(root / "execution.lock", {"pid": os.getpid(), "token": token})
    telemetry = Telemetry(root)
    disk = disk_guard(root, lambda: peak_working_set() or 0, lambda: (run / "cancel.flag").exists())

    def guard() -> None:
        disk()
        if available_memory() < 1024**3:
            raise OverflowError("host_available_memory_floor")

    db = None
    started, cpu = time.perf_counter(), time.process_time()
    try:
        guard()
        atomic(root / "scan.json", {"contract": expected, "status": "RUNNING"})
        db = connect(root / "spool.sqlite")
        initialize(db)
        counts = shared_scan(
            workspace / "pilot-20261126-c/raw/vietnam.osm.pbf", db, guard, event=telemetry.event
        )
        atomic(
            root / "scan.json", {"contract": expected, "status": "CHECKPOINTED", "counts": counts}
        )
        provinces, audit = load_boundaries(workspace / "data01b01-discovery/boundaries.zip")
        atomic(root / "boundary-evidence.json", audit)
        telemetry.event("boundaries-complete")
        counts.update(materialize(db, expected["windows"], provinces, guard))
        counts["review_pairs"] = indexed_review(db)
        atomic(
            root / "failures.json", list(db.execute("SELECT id,reason FROM failures ORDER BY id"))
        )
        atomic(root / "review.json", list(db.execute("SELECT * FROM review ORDER BY a,b,reason")))
        atomic(
            root / "materialized.json",
            {"contract": expected, "spool_sha256": sha(root / "spool.sqlite")},
        )
        ledger = publish_partitions(root, db, expected, event=telemetry.event, guard=guard)
        rows = [
            json.loads(row[0]) for row in db.execute("SELECT payload FROM features ORDER BY id")
        ]
        from collections import Counter

        from shapely.geometry import box, shape

        accounting = {
            "namespaces": dict(Counter(row["source"]["type"] for row in rows)),
            "geometry_types": dict(Counter(row["geometry_type"] for row in rows)),
            "provinces": dict(Counter(str(row["province"]["current_province"]) for row in rows)),
            "per_window": {
                name: sum(shape(row["geometry"]).intersects(box(*bounds)) for row in rows)
                for name, bounds in expected["windows"].items()
            },
            "cross_tile_records": sum(len(row["references"]) > 1 for row in rows),
            "unique_source_identities": len({row["source_identity"] for row in rows}),
            "per_tile": {key: state["candidates"] for key, state in ledger.items()},
            "unresolved_provinces": sum(
                row["province"]["current_province"] is None for row in rows
            ),
        }
        if accounting["unique_source_identities"] != len(rows):
            raise ValueError("duplicate_source_identity")
        atomic(root / "accounting.json", accounting)
        guard()
        telemetry.event("published")
        atomic(
            root / "metrics.json",
            {
                "counts": counts,
                "elapsed_seconds": time.perf_counter() - started,
                "cpu_seconds": time.process_time() - cpu,
                "peak_working_set": peak_working_set(),
            },
        )
        db.close()
        db = None
        atomic(
            root / "manifest.json",
            {
                "contract": expected,
                "status": "COMPLETE_SAMPLE",
                "outputs": {
                    p.name: sha(p)
                    for p in sorted(root.iterdir())
                    if p.is_file() and p.name not in ("execution.lock", "manifest.json")
                },
            },
        )
        verify(root, expected)
    except BaseException as error:
        record_partition_failure(
            root,
            expected,
            error if isinstance(error, Exception) else RuntimeError(type(error).__name__),
        )
        atomic(
            root / "scan.json",
            {
                "contract": expected,
                "status": "INCOMPLETE_CAP" if isinstance(error, OverflowError) else "FAILED",
                "failure": type(error).__name__ + ":" + str(error),
            },
        )
        raise
    finally:
        if db is not None:
            db.close()
        (root / "execution.lock").unlink()
