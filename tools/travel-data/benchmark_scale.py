"""Explicit three-window local benchmark; no national acquisition or app DB integration."""

import argparse
import ctypes
import json
import os
import shutil
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from harden import peak_working_set
from travel_data.core import external_workspace
from travel_data.coverage import PBF_HASH, poi_category
from travel_data.scale import atomic, ownership, process, sha

WINDOWS = {
    "hanoi-dense": [105.75, 20.95, 105.90, 21.10],
    "kontum-nonpilot": [107.95, 14.25, 108.05, 14.40],
    "hoian-coastal": [108.25, 15.82, 108.40, 15.95],
}


def available_memory() -> int:
    class Memory(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong)
            for n in ("total", "available", "page", "apage", "v", "av", "ex")
        ]

    memory = Memory()
    memory.length = ctypes.sizeof(memory)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
        raise OSError("Memory inspection unavailable")
    return int(memory.available)


def main() -> None:
    import osmium
    from shapely.geometry import Point, box, shape

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    workspace = external_workspace(args.workspace)
    root = (workspace / "data01b02a-national-engineering" / args.run).resolve()
    if not root.is_relative_to(workspace) or root.exists():
        raise ValueError("Fresh external run directory required")
    memory, free = available_memory(), shutil.disk_usage(workspace).free
    if memory < 3 * 1024**3 or free < 1024**3:
        raise RuntimeError("Insufficient available memory/disk for preliminary 2GiB guard")
    root.mkdir(parents=True)
    atomic(
        root / "plan.json",
        {
            "windows": WINDOWS,
            "available_memory": memory,
            "free_disk": free,
            "peak_ceiling": 2 * 1024**3,
            "concurrency": 1,
            "candidate_cap": 5000,
            "disk_cap": 32 * 1024**2,
        },
    )
    pbf = workspace / "pilot-20261126-c/raw/vietnam.osm.pbf"
    pool = workspace / "data01b01-extraction-replay/all-geometry-envelopes.json"
    if sha(pbf) != PBF_HASH:
        raise ValueError("Pinned source mismatch")
    counts: dict[str, int] = dict.fromkeys(WINDOWS, 0)
    examined = 0
    geometries = 0
    started, cpu = time.perf_counter(), time.process_time()

    def rows() -> Iterator[dict[str, Any]]:
        nonlocal examined, geometries
        reader = osmium.FileProcessor(
            pbf, entities=osmium.osm.NODE, thread_pool=osmium.io.ThreadPool(1)
        )
        reader = reader.with_filter(
            osmium.filter.KeyFilter(
                "tourism", "leisure", "historic", "railway", "aeroway", "amenity"
            )
        )
        for node in reader:
            if not isinstance(node, osmium.osm.Node):
                raise TypeError("Node-only reader returned another entity type")
            examined += 1
            if examined % 10000 == 0 and (peak_working_set() or 0) > 2 * 1024**3:
                raise OverflowError("memory_ceiling")
            tags = dict(node.tags)
            if not node.location.valid() or not tags.get("name") or poi_category(tags) == "other":
                continue
            x, y = node.location.lon, node.location.lat
            selected = [
                k for k, (x1, y1, x2, y2) in WINDOWS.items() if x1 <= x < x2 and y1 <= y < y2
            ]
            if not selected:
                continue
            owner, refs = ownership(Point(x, y))
            for key in selected:
                counts[key] += 1
            yield {
                "source": "osm",
                "source_type": "node",
                "source_id": node.id,
                "snapshot": "2026-11-24T21:21:23Z",
                "license": "ODbL-1.0",
                "attribution": "OpenStreetMap contributors; Geofabrik",
                "version": node.version,
                "tags": tags,
                "longitude": x,
                "latitude": y,
                "owner": owner,
                "intersected_tiles": refs,
                "sample_windows": selected,
                "quality_level": "UNASSESSED",
                "price_vnd": None,
            }
        for item in json.loads(pool.read_bytes()):
            geometry = shape(item["geometry"])
            selected = [k for k, bounds in WINDOWS.items() if geometry.intersects(box(*bounds))]
            if not selected:
                continue
            owner, refs = ownership(geometry)
            geometries += 1
            yield {
                "source": "osm",
                "source_type": item["record"]["type"],
                "source_id": item["record"]["id"],
                "owner": owner,
                "intersected_tiles": refs,
                "sample_windows": selected,
                "raw_envelope": item,
                "quality_level": "UNASSESSED",
                "price_vnd": None,
            }
        if (peak_working_set() or 0) > 2 * 1024**3:
            raise OverflowError("memory_ceiling")

    inputs = {pbf: PBF_HASH, pool: sha(pool)}
    adapter = sha(Path(__file__))
    state = process(root / "run", inputs, list(WINDOWS), rows(), implementation_hash=adapter)
    duration, cpu_time = time.perf_counter() - started, time.process_time() - cpu
    peak = peak_working_set()
    if (peak or 0) > 2 * 1024**3:
        raise RuntimeError("Measured peak exceeded budget; reject benchmark result")
    resume_started = time.perf_counter()
    assert process(root / "run", inputs, list(WINDOWS), [], implementation_hash=adapter) == state
    atomic(
        root / "metrics.json",
        {
            "seconds": duration,
            "cpu_seconds": cpu_time,
            "peak_working_set": peak,
            "pbf_decode_passes": 1,
            "source_hash_read_passes_before_resume": 2,
            "examined_filtered_nodes": examined,
            "retained_nodes_by_window": counts,
            "retained_cached_geometries": geometries,
            "output_bytes": (root / "run/records.jsonl").stat().st_size,
            "stage_bytes": (root / "run/stage.sqlite").stat().st_size,
            "resume_seconds": time.perf_counter() - resume_started,
            "checkpoint": state,
            "cache_policy": "OS cache uncontrolled; previously read sources, warm-cache eligible",
            "physical_disk_io": "not measured; file sizes are not physical I/O counters",
            "source_downloads": 0,
            "external_requests": 0,
            "application_database_connections": 0,
            "logical_cpus": os.cpu_count(),
        },
    )
    print(json.dumps(json.loads((root / "metrics.json").read_bytes()), ensure_ascii=True))


if __name__ == "__main__":
    main()
