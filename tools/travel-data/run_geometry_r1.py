"""Bounded R1 real geometry reconstruction. Local retained inputs only; no import command."""

import argparse
import json
import os
import sqlite3
import time
from pathlib import Path

from benchmark_scale import WINDOWS, available_memory
from harden import BOUNDARY_HASH, peak_working_set
from travel_data.administration import load_boundaries
from travel_data.core import external_workspace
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
from travel_data.scale import atomic, sha


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["run", "replay", "inspect"])
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--restart-from")
    parser.add_argument("--authorize-restart", action="store_true")
    parser.add_argument(
        "--diagnostic-fault",
        choices=[
            "initialized",
            "source-staging",
            "discovery-complete",
            "scan-checkpoint",
            "materialized",
            "partition-pending",
            "partition-renamed",
        ],
    )
    parser.add_argument(
        "--diagnostic-cap",
        choices=[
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
    args = parser.parse_args()
    workspace = external_workspace(args.workspace)
    if not args.run.replace("-", "").isalnum():
        raise ValueError("Simple run identity required")
    root = workspace / "data01b02a-national-engineering" / args.run
    if args.mode == "inspect":
        print(json.dumps(inspect_run(root), ensure_ascii=False, indent=2))
        return
    if (args.diagnostic_fault or args.diagnostic_cap) and (
        args.mode != "run" or not args.run.startswith("r2-")
    ):
        raise ValueError("diagnostics_require_new_r2_run")
    if args.authorize_restart != bool(args.restart_from):
        raise ValueError("restart_requires_explicit_authorization_and_source")
    restart = None
    if args.restart_from:
        if args.mode != "run" or not args.restart_from.replace("-", "").isalnum():
            raise ValueError("invalid_restart_identity")
        old = root.parent / args.restart_from
        restart = inspect_run(old)
        if restart["complete"]:
            raise ValueError("complete_run_is_immutable_verify_only")
        if restart.get("lock_owner", "NOT_PRESENT") != "NOT_PRESENT":
            raise ValueError("lock_owner_not_proven_absent_operator_review_required")
        # No stale-lock deletion or partial SQLite adoption. Explicit operator action
        # always pays for a fresh, checksum-verified three-pass source reconstruction.
        restart["operator_authorized_new_run"] = True
    sources = {
        "vietnam-pbf": workspace / "pilot-20261126-c/raw/vietnam.osm.pbf",
        "cod-v02": workspace / "data01b01-discovery/boundaries.zip",
    }
    expected = {"vietnam-pbf": PBF_HASH, "cod-v02": BOUNDARY_HASH}
    for key, path in sources.items():
        if sha(path) != expected[key]:
            raise ValueError("input_hash_mismatch")
    base = Path(__file__).parent
    policies = {
        str(p.relative_to(base)): sha(p)
        for p in [
            Path(__file__),
            base / "benchmark_scale.py",
            base / "travel_data/geometry_spool.py",
            base / "travel_data/coverage.py",
            base / "travel_data/core.py",
            base / "travel_data/administration.py",
            base / "travel_data/scale.py",
            base / "travel_data/execution_safety.py",
        ]
    }
    contract = {
        "schema": "geometry-r2-v1",
        "inputs": expected,
        "policies": policies,
        "windows": WINDOWS,
        "sample_only": True,
        "quality_promotion": False,
        "diagnostic_cap": args.diagnostic_cap,
        "diagnostic_fault": args.diagnostic_fault,
    }
    if args.restart_from:
        old_contract = json.loads((old / "plan.json").read_bytes())["contract"]
        for key in ("inputs", "policies", "windows", "schema"):
            if old_contract[key] != contract[key]:
                raise ValueError("restart_source_or_policy_mismatch_new_identity_review_required")
    if args.mode == "run":
        root.mkdir(parents=True, exist_ok=False)
    lock = root / "execution.lock"
    with lock.open("x") as stream:
        json.dump({"pid": os.getpid(), "run": args.run, "stale_lock": "never steal"}, stream)
    db = None
    try:
        if args.mode == "replay":
            if not inspect_run(root)["complete"]:
                raise ValueError("run_not_complete_or_corrupt")
            manifest = json.loads((root / "manifest.json").read_bytes())
            if manifest["contract"] != contract:
                raise ValueError("incompatible_policy_or_inputs")
            for name, expected_hash in manifest["outputs"].items():
                if sha(root / name) != expected_hash:
                    raise ValueError("artifact_checksum_mismatch")
            db = sqlite3.connect(f"file:{(root / 'spool.sqlite').as_posix()}?mode=ro", uri=True)
            publish_partitions(root, db, contract)
            print(json.dumps({"status": "replay_identical", "run": args.run}))
            return
        memory = available_memory()
        if memory < 3 * 1024**3:
            raise RuntimeError("Insufficient available memory")
        atomic(
            root / "plan.json",
            {
                "contract": contract,
                "available_memory": memory,
                "memory_ceiling": 2 * 1024**3,
                "disk_ceiling": 32 * 1024**2,
                "reserve": 4 * 1024**2,
                "workers": 1,
                "candidate_ways": 6000,
                "relations": 256,
                "nodes": 200000,
                "source_hash_passes": 1,
                "restart": restart,
            },
        )
        telemetry = Telemetry(root, args.diagnostic_fault)
        guard = disk_guard(
            root,
            lambda: peak_working_set() or 0,
            lambda: args.diagnostic_cap == "cancel",
            file_limit=0 if args.diagnostic_cap == "disk" else 28 * 1024**2,
        )
        guard()
        started, cpu = time.perf_counter(), time.process_time()
        atomic(
            root / "scan.json",
            {
                "status": "RUNNING",
                "contract": contract,
                "restart": "restart full three-pass scan into fresh run, never offset seek",
            },
        )
        db = connect(root / "spool.sqlite")
        initialize(db)
        telemetry.event("initialized")
        counts = shared_scan(
            sources["vietnam-pbf"],
            db,
            guard,
            event=telemetry.event,
            diagnostic_cap=args.diagnostic_cap,
        )
        atomic(
            root / "scan.json", {"status": "CHECKPOINTED", "contract": contract, "counts": counts}
        )
        telemetry.event("scan-checkpoint")
        provinces, boundary_evidence = load_boundaries(sources["cod-v02"])
        telemetry.event("boundaries-complete")
        atomic(root / "boundary-evidence.json", boundary_evidence)
        counts.update(
            materialize(db, WINDOWS, provinces, guard, diagnostic_cap=args.diagnostic_cap)
        )
        telemetry.event("materialize-complete")
        counts["review_pairs"] = indexed_review(db)
        telemetry.event("review-complete")
        atomic(
            root / "failures.json", list(db.execute("SELECT id,reason FROM failures ORDER BY id"))
        )
        atomic(root / "review.json", list(db.execute("SELECT * FROM review ORDER BY a,b,reason")))
        atomic(
            root / "materialized.json",
            {"contract": contract, "spool_sha256": sha(root / "spool.sqlite")},
        )
        telemetry.event("materialized")
        ledger = publish_partitions(root, db, contract, event=telemetry.event, guard=guard)
        guard()
        counts["unresolved_provinces"] = sum(
            json.loads(r[0])["province"]["current_province"] is None
            for r in db.execute("SELECT payload FROM features")
        )
        counts["partitions"] = len(ledger)
        atomic(
            root / "metrics.json",
            {
                "counts": counts,
                "elapsed_seconds": time.perf_counter() - started,
                "cpu_seconds": time.process_time() - cpu,
                "peak_working_set": peak_working_set(),
                "spool_bytes": (root / "spool.sqlite").stat().st_size,
                "source_hash_passes": 1,
                "cache": "OS cache uncontrolled; warm-cache eligible",
                "physical_io": "not measured",
                "province_adapter": "accepted COD v02 + 60m clearance",
            },
        )
        db.close()
        db = None
        atomic(
            root / "manifest.json",
            {
                "contract": contract,
                "status": "COMPLETE_SAMPLE",
                "outputs": {
                    p.name: sha(p)
                    for p in sorted(root.iterdir())
                    if p.is_file() and p.name not in ("execution.lock", "manifest.json")
                },
            },
        )
        print((root / "metrics.json").read_text())
    except Exception as error:
        if args.mode == "run":
            record_partition_failure(root, contract, error)
            atomic(
                root / "scan.json",
                {
                    "contract": contract,
                    "status": "INCOMPLETE_CAP" if isinstance(error, OverflowError) else "FAILED",
                    "failure": type(error).__name__ + ":" + str(error),
                },
            )
        raise
    finally:
        if db is not None:
            db.close()
        lock.unlink()


if __name__ == "__main__":
    main()
