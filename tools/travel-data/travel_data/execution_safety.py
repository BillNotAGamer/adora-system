"""R2 local-run telemetry and read-only recovery decisions; never an importer."""

import ctypes
import json
import os
import time
from pathlib import Path
from typing import Any

from travel_data.scale import atomic, sha


def memory_sample() -> dict[str, int]:
    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
            (name, ctypes.c_size_t)
            for name in ("peak", "working", "pqp", "qp", "pqnp", "qnp", "page", "peakpage")
        ]

    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    psapi = ctypes.WinDLL("psapi")
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    if not psapi.GetProcessMemoryInfo(
        kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
    ):
        raise OSError("process_memory_unavailable")
    return {
        "working_set": counters.working,
        "peak_working_set": counters.peak,
        "private_commit": counters.page,
    }


class Telemetry:
    def __init__(self, root: Path, fault: str | None = None) -> None:
        self.root = root
        self.fault = fault
        self.started = time.perf_counter()
        self.events: list[dict[str, Any]] = []

    def event(self, phase: str) -> None:
        self.events.append(
            {
                "phase": phase,
                "elapsed_seconds": time.perf_counter() - self.started,
                "cpu_seconds": time.process_time(),
                **memory_sample(),
            }
        )
        atomic(self.root / "phases.json", self.events)
        if phase == self.fault:
            # Explicit diagnostic children only. Simulates loss of finally/atexit handlers.
            os._exit(93)


def _artifact(root: Path, name: str) -> Path:
    if Path(name).name != name or "/" in name or "\\" in name:
        raise ValueError("unsafe_artifact_reference")
    path = root / name
    if path.is_symlink():
        raise ValueError("symlink_artifact")
    return path


def inspect_run(root: Path) -> dict[str, Any]:
    """Never acquires/removes a lock, writes a checkpoint or adopts an orphan."""
    if not root.is_dir():
        raise ValueError("run_missing")
    result: dict[str, Any] = {
        "run": root.name,
        "lock_present": (root / "execution.lock").exists(),
        "decision": "OPERATOR_REVIEW_NEW_RUN",
        "complete": False,
        "partitions": {},
    }
    try:
        lock = root / "execution.lock"
        if lock.exists():
            try:
                pid = json.loads(lock.read_bytes())["pid"]
                kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel.OpenProcess.restype = ctypes.c_void_p
                handle = kernel.OpenProcess(0x1000, False, pid)
                if handle:
                    code = ctypes.c_ulong()
                    kernel.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
                    queried = kernel.GetExitCodeProcess(handle, ctypes.byref(code))
                    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
                    kernel.CloseHandle(handle)
                    result["lock_owner"] = (
                        "NOT_PRESENT"
                        if queried and code.value != 259
                        else "PRESENT_OR_PID_REUSED_REVIEW"
                    )
                else:
                    result["lock_owner"] = (
                        "NOT_PRESENT" if ctypes.get_last_error() == 87 else "UNKNOWN_REVIEW"
                    )
            except (ValueError, KeyError, TypeError):
                result["lock_owner"] = "UNKNOWN_REVIEW"
        scan_path = root / "scan.json"
        scan = json.loads(scan_path.read_bytes()) if scan_path.exists() else {}
        result["source_stage"] = scan.get("status", "NOT_CHECKPOINTED")
        staged = root / "materialized.json"
        if staged.exists():
            marker = json.loads(staged.read_bytes())
            if sha(root / "spool.sqlite") != marker["spool_sha256"]:
                raise ValueError("staged_spool_checksum_mismatch")
            result["source_stage"] = "MATERIALIZED_UNPUBLISHED"
        ledger_path = root / "partitions.json"
        ledger = json.loads(ledger_path.read_bytes()) if ledger_path.exists() else {}
        if not isinstance(ledger, dict):
            raise ValueError("invalid_partition_ledger")
        for key, state in ledger.items():
            path = _artifact(root, key.replace(":", "_") + ".jsonl")
            pending = path.with_suffix(".pending")
            status = state["status"]
            expected = state.get("output_sha256")
            if status == "COMPLETE":
                if not path.is_file() or sha(path) != expected:
                    raise ValueError("corrupt_or_missing_complete_output")
                disposition = "COMPLETE_IMMUTABLE"
            elif path.exists():
                disposition = "RENAMED_ORPHAN_REQUIRES_REVIEW"
            elif pending.exists():
                if expected is None or sha(pending) != expected:
                    raise ValueError("corrupt_or_unattested_pending_output")
                disposition = "CHECKPOINTED_UNPUBLISHED"
            else:
                disposition = "INCOMPLETE_PARTITION"
            result["partitions"][key] = {"status": status, "disposition": disposition}
        manifest_path = root / "manifest.json"
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_bytes())
            if manifest["status"] != "COMPLETE_SAMPLE" or not ledger:
                raise ValueError("invalid_completion_manifest")
            if (
                scan.get("status") != "CHECKPOINTED"
                or scan.get("contract") != manifest["contract"]
                or manifest["contract"].get("sample_only") is not True
                or manifest["contract"].get("quality_promotion") is not False
            ):
                raise ValueError("invalid_source_completion_or_quality_scope")
            if any(s["status"] != "COMPLETE" for s in ledger.values()):
                raise ValueError("incomplete_partition_in_complete_manifest")
            if any(s["contract"] != manifest["contract"] for s in ledger.values()):
                raise ValueError("partition_contract_mismatch")
            outputs = manifest["outputs"]
            required = {"scan.json", "partitions.json", "spool.sqlite", "metrics.json"}
            required.update(s["artifact"] for s in ledger.values())
            if not required.issubset(outputs):
                raise ValueError("missing_manifest_artifacts")
            for name, digest in outputs.items():
                path = _artifact(root, name)
                if not path.is_file() or sha(path) != digest:
                    raise ValueError("artifact_checksum_mismatch")
            result.update(complete=True, decision="VERIFY_ONLY_NEVER_OVERWRITE")
        elif scan.get("status") == "RUNNING":
            result["decision"] = "INCOMPLETE_SOURCE_RESTART_NEW_RUN"
        elif scan.get("status") in ("FAILED", "INCOMPLETE_CAP"):
            result["decision"] = "FAILED_OR_CAPPED_RESTART_NEW_RUN"
        else:
            result["decision"] = "UNPUBLISHED_REVIEW_RESTART_NEW_RUN"
    except (ValueError, KeyError, TypeError, OSError) as error:
        result.update(complete=False, decision="CORRUPT_REVIEW_NEW_RUN", error=str(error))
    return result
