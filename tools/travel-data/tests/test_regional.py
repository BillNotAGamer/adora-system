"""Synthetic regional fixtures and owned Windows child controls; never real extraction."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from shapely.geometry import box

from travel_data import regional
from travel_data.execution_safety import inspect_run
from travel_data.regional_supervisor import Process, ownership, supervise, terminate_owned
from travel_data.scale import atomic, sha


def test_scope_order_and_unauthorized_changes() -> None:
    original = regional.scope()
    reverse = {**original, "windows": dict(reversed(list(original["windows"].items())))}
    assert regional.scope_hash(original) == regional.scope_hash(reverse)
    for mutation in [
        {**original, "version": "national"},
        {**original, "windows": {"VN79": [106.5, 10, 108, 12]}},
    ]:
        with pytest.raises(ValueError, match="unauthorized"):
            regional.scope_hash(mutation)


def test_source_pins_and_contract_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    expected = fixture(tmp_path)
    boundary = tmp_path / "data01b01-discovery/boundaries.zip"
    boundary.parent.mkdir()
    boundary.write_bytes(b"SYNTHETIC BOUNDARY")
    with pytest.raises(ValueError, match="pin"):
        regional.contract(tmp_path)
    monkeypatch.setattr(regional, "PBF_HASH", expected["inputs"]["TEST"])
    monkeypatch.setattr(regional, "BOUNDARY_HASH", sha(boundary))
    first = regional.contract(tmp_path)
    assert first["scope_sha256"] == regional.scope_hash(regional.scope())
    assert "run_geometry_r1.py" in first["policies"]
    boundary.write_bytes(b"CORRUPT TEST")
    with pytest.raises(ValueError, match="pin"):
        regional.contract(tmp_path)


@pytest.mark.parametrize("case", ["memory", "disk", "allocation", "timeout"])
def test_admission_fails_before_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    from travel_data import regional_supervisor as module

    def forbidden(*a: Any, **kw: Any) -> Any:
        raise AssertionError("must_not_launch")

    monkeypatch.setattr("travel_data.regional_supervisor.subprocess.Popen", forbidden)
    if case == "memory":
        monkeypatch.setattr(module, "available_memory", lambda: 1024**3)
    elif case == "disk":
        monkeypatch.setattr(
            "travel_data.regional_supervisor.shutil.disk_usage", lambda _: SimpleNamespace(free=0)
        )
    elif case == "allocation":
        monkeypatch.setattr(module, "file_sizes", lambda _: (225 * 1024**2, 0))
    with pytest.raises((RuntimeError, OverflowError, ValueError)):
        supervise(
            ["NO EXECUTION"],
            tmp_path,
            "TEST",
            wave=tmp_path,
            timeout=301 if case == "timeout" else 300,
        )


def fixture(workspace: Path) -> dict[str, Any]:
    import osmium

    source = workspace / "pilot-20261126-c/raw/vietnam.osm.pbf"
    source.parent.mkdir(parents=True)
    xml = workspace / "TEST-ONLY.osm"
    xml.write_text(
        """<osm version="0.6" generator="TEST ONLY">
    <node id="14000000001" lon="106.65" lat="10.88" version="1"/>
    <node id="14000000002" lon="107.05" lat="10.88" version="1"/>
    <node id="14000000003" lon="107.05" lat="10.90" version="1"/>
    <way id="1" version="1"><nd ref="14000000001"/><nd ref="14000000002"/>
    <nd ref="14000000003"/><nd ref="14000000001"/>
    <tag k="name" v="TEST ONLY"/><tag k="tourism" v="museum"/></way>
    <relation id="1" version="1"><member type="way" ref="1" role="outer"/>
    <tag k="type" v="multipolygon"/><tag k="tourism" v="museum"/>
    <tag k="name" v="TEST ONLY"/></relation></osm>""",
        encoding="utf8",
    )
    with osmium.SimpleWriter(source) as output:
        for feature in osmium.FileProcessor(xml):
            output.add(feature)
    return {
        "schema": "TEST-ONLY",
        "inputs": {"TEST": sha(source)},
        "policies": {"TEST": "SYNTHETIC"},
        "scope": regional.scope(),
        "scope_sha256": regional.scope_hash(regional.scope()),
        "windows": regional.scope()["windows"],
        "sample_only": True,
        "quality_promotion": False,
    }


def test_adapter_real_native_fixture_replay_and_old_compat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = fixture(tmp_path)
    monkeypatch.setattr(regional, "contract", lambda _: expected)
    monkeypatch.setattr(
        regional,
        "load_boundaries",
        lambda _: (
            [({"adm1_name1": "TEST", "adm1_pcode": "TEST"}, box(100, 0, 110, 24))],
            {"synthetic": True},
        ),
    )
    digests = []
    for name in ["a", "b"]:
        run = tmp_path / name
        run.mkdir()
        atomic(run / "admit.flag", {"synthetic": True})
        regional.worker(tmp_path, run, "TEST")
        root = run / "data"
        manifest = regional.verify(root, expected)
        before = {p.name: sha(p) for p in root.iterdir()}
        assert inspect_run(root)["complete"]
        assert regional.verify(root, expected) == manifest
        assert before == {p.name: sha(p) for p in root.iterdir()}
        accounting = json.loads((root / "accounting.json").read_bytes())
        assert accounting["namespaces"] == {"way": 1, "relation": 1}
        assert accounting["cross_tile_records"] == 2
        assert accounting["per_window"] == {"VN04": 0, "VN22": 0, "VN79": 2}
        digests.append({p: h for p, h in manifest["outputs"].items() if p.startswith("grid")})
        with pytest.raises(ValueError, match="mismatch"):
            regional.verify(root, {**expected, "scope_sha256": "OTHER"})
        artifact = next(root.glob("grid*.jsonl"))
        artifact.write_bytes(b"CORRUPT TEST")
        with pytest.raises(ValueError):
            regional.verify(root, expected)
    assert digests[0] == digests[1]
    # Imports/call contracts of the historical runner remain available and unpatched.
    import run_geometry_r1

    assert run_geometry_r1.__dict__["WINDOWS"]["hanoi-dense"] == [105.75, 20.95, 105.90, 21.10]


def command(root: Path, mode: str) -> list[str]:
    script = str(Path(__file__).resolve())
    base = str(Path(__file__).resolve().parents[1])
    code = (
        f"import runpy,sys;sys.path.insert(0,{base!r});"
        f"sys.argv={[script, str(root), mode]!r};runpy.run_path({script!r},run_name='__main__')"
    )
    return [sys.executable, "-B", "-c", code]


@pytest.mark.parametrize(
    "mode,reason",
    [
        ("normal", "normal"),
        ("timeout", "timeout"),
        ("cancel", "operator_cancel"),
        ("disk", "file_or_reserve_cap"),
    ],
)
def test_supervised_children(tmp_path: Path, mode: str, reason: str) -> None:
    result = supervise(command(tmp_path, mode), tmp_path, "TEST", timeout=2)
    assert result["reason"] == reason
    assert result["identity"]["pid"] != os.getpid()
    assert result["samples"] > 0 and result["peak_working_set"] > 0
    assert (tmp_path / "monitor.jsonl").exists() and (tmp_path / "supervisor.json").exists()
    assert result["status"] == ("COMPLETE" if mode == "normal" else "FAILED")
    if mode != "normal":
        assert not (tmp_path / "data/manifest.json").exists()


def test_unrelated_identity_cannot_be_terminated(tmp_path: Path) -> None:
    child = subprocess.Popen(command(tmp_path, "protected"))
    try:
        deadline = time.perf_counter() + 10
        while not (tmp_path / "identity.json").exists():
            assert time.perf_counter() < deadline
            time.sleep(0.02)
        identity = json.loads((tmp_path / "identity.json").read_bytes())
        with Process(identity["pid"]) as process:
            for altered in [
                {**identity, "token": "WRONG"},
                {**identity, "creation": identity["creation"] + 1},
            ]:
                with pytest.raises(ValueError, match="identity"):
                    terminate_owned(process, altered, child.pid, "TEST")
                assert process.running()
            with pytest.raises(ValueError, match="descendant"):
                ownership(process, identity, 0, "TEST")
            assert process.running()
    finally:
        atomic(tmp_path / "stop.flag", {"test_cleanup": True})
        child.wait(timeout=15)  # Own synthetic child exits itself; no unrelated termination.


def test_reservation_failure_blocks_retry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import run_regional

    expected = fixture(tmp_path)
    monkeypatch.setattr(run_regional, "contract", lambda _: expected)
    monkeypatch.setattr(
        run_regional,
        "supervise",
        lambda *a, **kw: {
            "status": "FAILED",
            "reason": "TEST failure",
        },
    )
    with pytest.raises(RuntimeError):
        run_regional.execute(tmp_path, 1)
    ledger = tmp_path / "data01b02b02-regional-v1/attempts.json"
    assert json.loads(ledger.read_bytes())[-1]["status"] == "FAILED"
    with pytest.raises(ValueError):
        run_regional.execute(tmp_path, 1)
    with pytest.raises(ValueError):
        run_regional.execute(tmp_path, 2)


def child() -> None:
    root, mode = Path(sys.argv[1]), sys.argv[2]
    with Process(os.getpid()) as process:
        atomic(
            root / "identity.json",
            {
                "pid": os.getpid(),
                "parent": os.getppid(),
                "creation": process.creation,
                "token": "TEST",
            },
        )
    until = time.perf_counter() + 15
    while time.perf_counter() < until:
        if (root / "stop.flag").exists():
            return
        if (root / "admit.flag").exists():
            if mode == "normal":
                time.sleep(0.3)
                return
            if mode == "cancel" and not (root / "cancel.flag").exists():
                atomic(root / "cancel.flag", {"synthetic": True})
            if mode == "disk" and not (root / "TEST-SPARSE").exists():
                with (root / "TEST-SPARSE").open("wb") as stream:
                    stream.truncate(28 * 1024**2 + 1)
        time.sleep(0.02)


if __name__ == "__main__":
    child()
