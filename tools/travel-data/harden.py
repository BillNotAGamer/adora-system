"""Explicit offline immutable DATA-01B-01 build/replay. No acquisition or import command."""

import argparse
import ctypes
import json
import os
import time
from pathlib import Path
from typing import Any

from run import file_hash, save, verify_inputs
from travel_data.administration import load_boundaries
from travel_data.core import external_workspace, fingerprint
from travel_data.coverage import PBF_HASH
from travel_data.hardening import assess_hardened

BOUNDARY_HASH = "0a74e8ee18eb84b21f980fa4bd2a3135d2bc42fbd6e31450472368ff48abe41b"
PARENT_DIGEST = "2410c2acc940b22b1e36f7ddf79508b2863f4a0697988404360ab34d801a3ef2"


def peak_working_set() -> int | None:
    if os.name != "nt":
        return None

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
            (name, ctypes.c_size_t)
            for name in ("peak", "working", "pqp", "qp", "pqnp", "qnp", "page", "peakpage")
        ]

    counts = Counters()
    counts.cb = ctypes.sizeof(counts)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counts), counts.cb):
        raise OSError("Unable to measure working set")
    return int(counts.peak)


def compute(batch: Path, workspace: Path) -> dict[str, Any]:
    manifest = json.loads((batch / "manifests/batch.json").read_text(encoding="utf-8"))
    for reference in manifest["inputs"]:
        path = (workspace / reference["path"]).resolve()
        if not path.is_relative_to(workspace) or file_hash(path) != reference["sha256"]:
            raise ValueError("Input hash/location mismatch")
    for relative, expected in manifest["policy_hashes"].items():
        if file_hash(Path(__file__).parent / relative) != expected:
            raise ValueError("Policy hash mismatch; do not mutate an immutable batch")
    parent = workspace / manifest["parent"]["id"]
    verify_inputs(parent, json.loads((parent / "manifests/batch.json").read_text(encoding="utf-8")))
    if file_hash(parent / "manifests/batch.json") != manifest["parent"]["manifest_sha256"]:
        raise ValueError("Parent manifest mismatch")
    polygons, boundary_audit = load_boundaries(workspace / manifest["boundaries"])
    envelopes = json.loads((batch / "staging/envelopes.json").read_text(encoding="utf-8"))
    reviews = json.loads((batch / "staging/reviews.json").read_text(encoding="utf-8"))
    records, entities, queue, summary = assess_hardened(
        envelopes, polygons, reviews, workspace / manifest["discovery"]
    )
    summary["normalized_sha256"] = fingerprint(records)
    summary["curated_sha256"] = fingerprint(entities)
    return {
        "normalized/records.json": records,
        "curated/entities.json": entities,
        "curated/review-queue.json": queue,
        "reports/quality-summary.json": summary,
        "reports/boundary-audit.json": boundary_audit,
    }


def build(
    workspace: Path, batch: Path, discovery: Path, reviews_file: Path, geometry_source: Path
) -> None:
    started = time.perf_counter()
    parent = workspace / "pilot-20261126-final-v1"
    parent_manifest = json.loads((parent / "manifests/batch.json").read_text(encoding="utf-8"))
    verify_inputs(parent, parent_manifest)
    expected = json.loads((parent / "reports/quality-summary.json").read_text(encoding="utf-8"))
    if expected["curated_sha256"] != PARENT_DIGEST:
        raise ValueError("Unexpected baseline digest")
    if file_hash(discovery / "boundaries.zip") != BOUNDARY_HASH:
        raise ValueError("Unexpected COD-AB archive")
    pbf = workspace / "pilot-20261126-c/raw/vietnam.osm.pbf"
    if file_hash(pbf) != PBF_HASH:
        raise ValueError("Unexpected PBF")
    inherited = json.loads((parent / "staging/envelopes.json").read_text(encoding="utf-8"))
    geometry = json.loads((geometry_source / "geometry-envelopes.json").read_text(encoding="utf-8"))
    pool = json.loads((geometry_source / "all-geometry-envelopes.json").read_text(encoding="utf-8"))
    extraction_metrics = json.loads(
        (geometry_source / "geometry-metrics.json").read_text(encoding="utf-8")
    )
    stratified_count = len(geometry)
    selected_ids = {(r["record"]["type"], r["record"]["id"]) for r in geometry}
    # Explicit purposive review stratum, separate from representative sampling.
    for row in pool:
        if (
            row["record"]["type"] == "way"
            and row["record"]["id"] in (302872188, 340128580)
            and ("way", row["record"]["id"]) not in selected_ids
        ):
            row["selection_reason"] = "purposive_first_party_identity_review_not_random_sample"
            geometry.append(row)
    batch.mkdir(exist_ok=False)
    for folder in ("staging", "normalized", "curated", "manifests", "reports"):
        (batch / folder).mkdir()
    save(batch / "staging/envelopes.json", inherited + geometry)
    save(batch / "staging/reviews.json", json.loads(reviews_file.read_text(encoding="utf-8")))
    input_paths = sorted(p for p in discovery.iterdir() if p.is_file() and p.suffix != ".py")
    input_paths += [pbf, batch / "staging/envelopes.json", batch / "staging/reviews.json"]
    input_paths += sorted(
        p for p in geometry_source.iterdir() if p.is_file() and p.suffix == ".json"
    )
    manifest = {
        "schema": "adora-data01b01-v1",
        "parent": {
            "id": parent.name,
            "manifest_sha256": file_hash(parent / "manifests/batch.json"),
            "curated_sha256": PARENT_DIGEST,
        },
        "inputs": [
            {
                "path": p.relative_to(workspace).as_posix(),
                "sha256": file_hash(p),
                "bytes": p.stat().st_size,
            }
            for p in input_paths
        ],
        "policy_hashes": {
            p.relative_to(Path(__file__).parent).as_posix(): file_hash(p)
            for p in sorted(
                [
                    *(Path(__file__).parent / "travel_data").glob("*.py"),
                    Path(__file__),
                    Path(__file__).parent / "run.py",
                    Path(__file__).parent / "extract_geometry.py",
                ]
            )
        },
        "boundaries": (discovery / "boundaries.zip").relative_to(workspace).as_posix(),
        "discovery": discovery.relative_to(workspace).as_posix(),
        "baseline_records": len(inherited),
        "geometry_source": geometry_source.relative_to(workspace).as_posix(),
        "geometry_stratified": stratified_count,
        "geometry_purposive_review": len(geometry) - stratified_count,
        "supabase_writes": 0,
        "gemini_calls": 0,
    }
    save(batch / "manifests/batch.json", manifest)
    outputs = compute(batch, workspace)
    for relative, value in outputs.items():
        save(batch / relative, value)
    save(
        batch / "reports/resources.json",
        {
            "offline_build_seconds": round(time.perf_counter() - started, 3),
            "peak_process_working_set_bytes": peak_working_set(),
            "pbf_extraction_seconds": extraction_metrics["elapsed_seconds"],
            "pbf_extraction_peak_working_set_bytes": extraction_metrics.get(
                "peak_process_working_set_bytes"
            ),
            "network_calls_during_build": 0,
        },
    )
    manifest["outputs"] = {
        p.relative_to(batch).as_posix(): {"sha256": file_hash(p), "bytes": p.stat().st_size}
        for p in sorted(batch.rglob("*.json"))
        if p.name != "batch.json"
    }
    save(batch / "manifests/batch.json", manifest)
    print(json.dumps(outputs["reports/quality-summary.json"], ensure_ascii=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "replay"])
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--discovery", default="data01b01-discovery")
    parser.add_argument("--reviews", type=Path)
    parser.add_argument("--geometry-source", default="data01b01-extraction-replay")
    args = parser.parse_args()
    workspace = external_workspace(args.workspace)
    if not args.batch.replace("-", "").isalnum():
        raise ValueError("Simple batch ID required")
    batch = workspace / args.batch
    discovery = (workspace / args.discovery).resolve()
    if not discovery.is_relative_to(workspace):
        raise ValueError("Discovery inputs must remain in external workspace")
    if args.action == "build":
        if args.reviews is None:
            parser.error("Explicit reviewed evidence file required")
        geometry_source = (workspace / args.geometry_source).resolve()
        if not geometry_source.is_relative_to(workspace):
            raise ValueError("Geometry inputs must remain in external workspace")
        build(workspace, batch, discovery, args.reviews, geometry_source)
    else:
        manifest = json.loads((batch / "manifests/batch.json").read_text(encoding="utf-8"))
        for relative, expected in manifest["outputs"].items():
            path = (batch / relative).resolve()
            if not path.is_relative_to(batch) or file_hash(path) != expected["sha256"]:
                raise ValueError("Output tampering detected")
        for relative, value in compute(batch, workspace).items():
            if value != json.loads((batch / relative).read_text(encoding="utf-8")):
                raise ValueError("Deterministic replay differs")
        print(json.dumps({"status": "replay_identical", "batch": batch.name}))


if __name__ == "__main__":
    main()
