"""Windows supervisor: only identity-verified owned workers may be terminated."""

import ctypes
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from benchmark_scale import available_memory
from travel_data.scale import atomic

KERNEL = ctypes.WinDLL("kernel32", use_last_error=True)
KERNEL.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
KERNEL.OpenProcess.restype = ctypes.c_void_p
KERNEL.CloseHandle.argtypes = [ctypes.c_void_p]
KERNEL.GetProcessTimes.argtypes = [ctypes.c_void_p] * 5
KERNEL.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
KERNEL.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
PSAPI = ctypes.WinDLL("psapi")
PSAPI.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]


def parent_pid(pid: int) -> int:
    class Entry(ctypes.Structure):
        _fields_ = [
            ("size", ctypes.c_ulong),
            ("usage", ctypes.c_ulong),
            ("pid", ctypes.c_ulong),
            ("heap", ctypes.c_size_t),
            ("module", ctypes.c_ulong),
            ("threads", ctypes.c_ulong),
            ("parent", ctypes.c_ulong),
            ("priority", ctypes.c_long),
            ("flags", ctypes.c_ulong),
            ("exe", ctypes.c_wchar * 260),
        ]

    KERNEL.CreateToolhelp32Snapshot.argtypes = [ctypes.c_ulong, ctypes.c_ulong]
    KERNEL.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    KERNEL.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    KERNEL.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    handle = KERNEL.CreateToolhelp32Snapshot(2, 0)
    if handle in (None, ctypes.c_void_p(-1).value):
        raise OSError("process_snapshot_unavailable")
    try:
        entry = Entry()
        entry.size = ctypes.sizeof(entry)
        found = KERNEL.Process32FirstW(handle, ctypes.byref(entry))
        while found:
            if entry.pid == pid:
                return int(entry.parent)
            found = KERNEL.Process32NextW(handle, ctypes.byref(entry))
        raise ProcessLookupError("worker_not_in_snapshot")
    finally:
        KERNEL.CloseHandle(handle)


class Process:
    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.handle = KERNEL.OpenProcess(0x101411, False, pid)
        if not self.handle:
            raise OSError("process_monitor_unavailable")
        self.creation = self.times()[0]

    def __enter__(self) -> "Process":
        return self

    def __exit__(self, *args: Any) -> None:
        KERNEL.CloseHandle(self.handle)

    def times(self) -> tuple[int, float]:
        creation, exit_time, kernel, user = (ctypes.c_ulonglong() for _ in range(4))
        if not KERNEL.GetProcessTimes(
            self.handle,
            ctypes.byref(creation),
            ctypes.byref(exit_time),
            ctypes.byref(kernel),
            ctypes.byref(user),
        ):
            raise OSError("process_time_unavailable")
        return creation.value, (kernel.value + user.value) / 10**7

    def running(self) -> bool:
        code = ctypes.c_ulong()
        if not KERNEL.GetExitCodeProcess(self.handle, ctypes.byref(code)):
            raise OSError("exit_status_unavailable")
        return code.value == 259

    def sample(self) -> dict[str, Any]:
        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
                (n, ctypes.c_size_t)
                for n in ("peak", "working", "pqp", "qp", "pqnp", "qnp", "page", "peakpage")
            ]

        c = Counters()
        c.cb = ctypes.sizeof(c)
        if not PSAPI.GetProcessMemoryInfo(self.handle, ctypes.byref(c), c.cb):
            raise OSError("worker_memory_unavailable")
        return {
            "working_set": c.working,
            "peak_working_set": c.peak,
            "private_committed": c.page,
            "cpu_seconds": self.times()[1],
        }


def ownership(process: Process, identity: dict[str, Any], launch: int, token: str) -> None:
    if (
        identity.get("pid") != process.pid
        or identity.get("creation") != process.creation
        or identity.get("token") != token
        or process.times()[0] != process.creation
    ):
        raise ValueError("worker_identity_mismatch")
    if process.pid != launch and parent_pid(process.pid) != launch:
        raise ValueError("worker_not_owned_descendant")


def terminate_owned(process: Process, identity: dict[str, Any], launch: int, token: str) -> None:
    ownership(process, identity, launch, token)
    if process.running() and not KERNEL.TerminateProcess(process.handle, 94):
        raise OSError("owned_worker_termination_failed")


def host_cpu() -> tuple[int, int]:
    idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
    if not KERNEL.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        raise OSError("host_cpu_unavailable")
    return idle.value, kernel.value + user.value


def file_sizes(root: Path) -> tuple[int, int]:
    total, transient = 0, 0
    for path in root.rglob("*"):
        try:
            if path.is_file():
                size = path.stat().st_size
                total += size
                if path.name.endswith((".pending", "-journal", "-wal")):
                    transient += size
        except FileNotFoundError:
            pass  # Atomic pending-to-final rename; the next sample accounts for it.
    return total, transient


def supervise(
    command: list[str],
    run: Path,
    token: str,
    *,
    timeout: float = 300,
    wave: Path | None = None,
    approved_scope: str | None = None,
) -> dict[str, Any]:
    if not 0 < timeout <= 300:
        raise ValueError("timeout_may_only_be_lowered")
    with Process(os.getpid()) as own:
        own.sample()  # Fail before launch if essential Windows APIs cannot be used.
    host_cpu()
    if available_memory() < 3 * 1024**3 or shutil.disk_usage(run).free < 1024**3:
        raise RuntimeError("admission_memory_or_disk")
    if wave is not None and file_sizes(wave)[0] >= 256 * 1024**2 - 32 * 1024**2:
        raise OverflowError("evidence_allocation_admission")
    started = time.perf_counter()
    reason = "normal"
    warning = False
    peak, high_water, transient_high = 0, 0, 0
    samples = 0
    cpu_samples: list[float] = []
    cpu_last, cpu_time = host_cpu(), started
    identity: dict[str, Any] | None = None
    with (run / "worker.log").open("wb") as log:
        launcher = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        while not (run / "identity.json").exists():
            if launcher.poll() is not None or time.perf_counter() - started > min(timeout, 10):
                atomic(
                    run / "supervisor.json", {"status": "FAILED", "reason": "no_verified_identity"}
                )
                raise RuntimeError("worker_identity_unavailable_no_guessed_termination")
            time.sleep(0.02)
        identity = json.loads((run / "identity.json").read_bytes())
        with Process(identity["pid"]) as worker:
            ownership(worker, identity, launcher.pid, token)
            if approved_scope is not None and identity.get("scope_sha256") != approved_scope:
                raise ValueError("worker_scope_not_approved")
            worker.sample()
            atomic(run / "admit.flag", {"token": token})
            with (run / "monitor.jsonl").open("wb") as trace:
                while worker.running():
                    # The retained handle pins the verified process object, preventing PID reuse.
                    try:
                        measured = worker.sample()
                    except OSError:
                        if not worker.running():
                            break
                        raise
                    elapsed = time.perf_counter() - started
                    size, transient = file_sizes(run)
                    host_memory = available_memory()
                    peak = max(peak, measured["peak_working_set"])
                    high_water, transient_high = (
                        max(high_water, size),
                        max(transient_high, transient),
                    )
                    warning |= peak >= int(1.6 * 1024**3)
                    cpu_percent = None
                    if time.perf_counter() - cpu_time >= 1:
                        current = host_cpu()
                        delta = current[1] - cpu_last[1]
                        value = 100 * (1 - (current[0] - cpu_last[0]) / delta) if delta > 0 else -1
                        if 0 <= value <= 100:
                            cpu_samples.append(value)
                            cpu_percent = value
                        cpu_last, cpu_time = current, time.perf_counter()
                    from travel_data.scale import encoded

                    trace.write(
                        encoded(
                            {
                                "elapsed": elapsed,
                                **measured,
                                "host_available": host_memory,
                                "host_cpu_percent": cpu_percent,
                                "logical_bytes": size,
                                "transient_bytes": transient,
                            }
                        )
                    )
                    trace.flush()
                    samples += 1
                    reason = (
                        "timeout"
                        if elapsed > timeout
                        else "memory_cap"
                        if peak > 2**31
                        else "host_memory_floor"
                        if host_memory < 1024**3
                        else "file_or_reserve_cap"
                        if size > 28 * 1024**2
                        else "disk_floor"
                        if shutil.disk_usage(run).free < 128 * 1024**2
                        else "wave_allocation"
                        if wave is not None and file_sizes(wave)[0] > 256 * 1024**2
                        else "operator_cancel"
                        if (run / "cancel.flag").exists()
                        else "normal"
                    )
                    if reason != "normal":
                        atomic(run / "cancel.flag", {"reason": reason})
                        deadline = time.perf_counter() + 2
                        while worker.running() and time.perf_counter() < deadline:
                            time.sleep(0.02)
                        if worker.running():
                            terminate_owned(worker, identity, launcher.pid, token)
                        break
                    time.sleep(0.1)
            final = worker.sample() if worker.running() else {"cpu_seconds": worker.times()[1]}
        exit_code = launcher.wait(timeout=10)
    result = {
        "status": "COMPLETE" if exit_code == 0 and reason == "normal" else "FAILED",
        "reason": reason,
        "exit": exit_code,
        "identity": identity,
        "launcher_pid": launcher.pid,
        "samples": samples,
        "warning": warning,
        "peak_working_set": peak,
        "logical_high_water": high_water,
        "transient_high_water": transient_high,
        "worker_cpu_seconds": final["cpu_seconds"],
        "wall_seconds": time.perf_counter() - started,
        "host_cpu_samples": cpu_samples,
        "physical_io": "not measured",
        "hard_os_quota": False,
    }
    atomic(run / "supervisor.json", result)
    return result
