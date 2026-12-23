"""Explicit offline B02B-02 run, replay and inspection. No import or acquisition mode."""

import argparse
import ctypes
import json
import os
import secrets
import sys
import time
from pathlib import Path
from typing import Any

from travel_data.core import external_workspace
from travel_data.execution_safety import inspect_run
from travel_data.regional import contract, scope, scope_hash, verify, worker
from travel_data.regional_supervisor import Process, supervise
from travel_data.scale import atomic


def reject_conflicts(workspace: Path) -> None:
    for path in (workspace / "data01b02a-national-engineering").glob("*/execution.lock"):
        try:
            pid = json.loads(path.read_bytes())["pid"]
        except (ValueError, KeyError, TypeError) as error:
            raise RuntimeError("uncertain_existing_execution_lock") from error
        try:
            with Process(pid) as process:
                if process.running():
                    raise RuntimeError("conflicting_active_or_reused_pid")
        except OSError:
            if ctypes.get_last_error() != 87:
                raise RuntimeError("existing_lock_owner_unverifiable") from None


def execute(workspace: Path, number: int) -> dict[str, Any]:
    started = time.perf_counter()
    if number not in (1, 2):
        raise ValueError("only_two_approved_attempts")
    expected = contract(workspace)
    reject_conflicts(workspace)
    wave = workspace / "data01b02b02-regional-v1"
    wave.mkdir(exist_ok=True)
    admission = wave / "admission.lock"
    with admission.open("x") as lock:
        json.dump({"pid": os.getpid(), "no_stale_lock_theft": True}, lock)
    try:
        ledger_path = wave / "attempts.json"
        attempts = json.loads(ledger_path.read_bytes()) if ledger_path.exists() else []
        if len(attempts) != number - 1:
            raise ValueError("no_retry_or_out_of_sequence_attempt")
        if number == 2:
            first = attempts[0]
            if first["status"] != "COMPLETE" or first["warning"]:
                raise ValueError("repeat_not_admitted")
            verify(wave / "run-01/data", expected)
        root = wave / f"run-{number:02}"
        root.mkdir(exist_ok=False)
        token = secrets.token_hex(24)  # Local ownership nonce, not an external credential.
        attempts.append({"run": root.name, "status": "RUNNING", "contract": expected})
        atomic(ledger_path, attempts)  # Durable pre-call reservation; no failed-attempt retry.
        result: dict[str, Any]
        try:
            remaining = 300 - (time.perf_counter() - started)
            if remaining <= 0:
                raise TimeoutError("preflight_timeout")
            result = supervise(
                [
                    sys.executable,
                    "-B",
                    str(Path(__file__).resolve()),
                    "worker",
                    "--workspace",
                    str(workspace),
                    "--run",
                    str(number),
                    "--token",
                    token,
                ],
                root,
                token,
                timeout=remaining,
                wave=wave,
                approved_scope=expected["scope_sha256"],
            )
            if result["status"] != "COMPLETE":
                raise RuntimeError("regional_worker_failed:" + result["reason"])
            verify(root / "data", expected)
            metrics = json.loads((root / "data/metrics.json").read_bytes())
            result["peak_working_set"] = max(
                result["peak_working_set"], metrics["peak_working_set"]
            )
            result["warning"] |= result["peak_working_set"] >= int(1.6 * 1024**3)
            if result["peak_working_set"] > 2**31 or not result["host_cpu_samples"]:
                raise RuntimeError("memory_or_cpu_monitor_gate")
            if number == 2:
                first_manifest = json.loads((wave / "run-01/data/manifest.json").read_bytes())
                second_manifest = json.loads((root / "data/manifest.json").read_bytes())
                deterministic = [
                    name for name in first_manifest["outputs"] if name.startswith("grid")
                ]
                deterministic += [
                    "spool.sqlite",
                    "failures.json",
                    "review.json",
                    "accounting.json",
                    "boundary-evidence.json",
                    "partitions.json",
                    "materialized.json",
                ]
                if any(
                    first_manifest["outputs"][name] != second_manifest["outputs"][name]
                    for name in deterministic
                ):
                    raise ValueError("repeat_output_not_identical")
                result["deterministic_artifacts"] = deterministic
            result["wall_including_preflight"] = time.perf_counter() - started
            if result["wall_including_preflight"] > 300:
                raise TimeoutError("overall_wall_gate")
            attempts[-1].update(status="COMPLETE", warning=result["warning"], result=result)
        except BaseException as error:
            attempts[-1].update(status="FAILED", error=type(error).__name__ + ":" + str(error))
            atomic(ledger_path, attempts)
            raise
        atomic(ledger_path, attempts)
        return result
    finally:
        admission.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["run", "worker", "inspect", "replay", "scope"])
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--run", type=int, choices=[1, 2], default=1)
    parser.add_argument("--token")
    args = parser.parse_args()
    workspace = external_workspace(args.workspace)
    root = workspace / "data01b02b02-regional-v1" / f"run-{args.run:02}"
    if args.mode == "scope":
        print(json.dumps({"scope": scope(), "sha256": scope_hash(scope())}))
    elif args.mode == "worker":
        if not args.token or not (root.parent / "admission.lock").exists():
            raise ValueError("worker_requires_supervisor")
        worker(workspace, root, args.token)
    elif args.mode == "run":
        print(json.dumps(execute(workspace, args.run)))
    elif args.mode == "replay":
        verify(root / "data", contract(workspace))
        print(json.dumps({"status": "replay_identical", "run": args.run}))
    else:
        print(json.dumps(inspect_run(root / "data")))


if __name__ == "__main__":
    main()
