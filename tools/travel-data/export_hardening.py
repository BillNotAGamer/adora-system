"""Export compact reviewed aggregates only; never export full POI or geometry libraries."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from harden import compute
from run import file_hash, save
from travel_data.core import REPO, external_workspace


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--batch", required=True)
    args = parser.parse_args()
    workspace = external_workspace(args.workspace)
    batch = (workspace / args.batch).resolve()
    if not batch.is_relative_to(workspace):
        raise ValueError("External batch required")
    manifest = read(batch / "manifests/batch.json")
    for relative, expected in manifest["outputs"].items():
        if file_hash(batch / relative) != expected["sha256"]:
            raise ValueError("Output checksum mismatch")
    for relative, value in compute(batch, workspace).items():
        if value != read(batch / relative):
            raise ValueError("Batch replay differs")
    discovery = workspace / manifest["discovery"]
    requests = read(discovery / "results.json")
    requests += [read(discovery / "boundary-download.json")]
    requests += read(discovery / "evidence-fetch.json")
    requests += [
        read(discovery / filename)
        for filename in (
            "evidence-contact.json",
            "evidence-sanouva.json",
            "evidence-sanouva-contact.json",
        )
    ]
    bodies = sum(r.get("bytes", 0) for r in requests)
    source_metrics = read(discovery / "geometry-metrics.json")
    extraction_replay = read(workspace / "data01b01-extraction-replay/geometry-metrics.json")
    first = read(discovery / "geometry-envelopes.json")
    again = read(workspace / "data01b01-extraction-replay/geometry-envelopes.json")
    for rows in (first, again):
        for row in rows:
            row.pop("retrieved_at", None)
    if first != again:
        raise ValueError("Independent native extraction replay changed source records")
    rows = read(batch / "normalized/records.json")
    parent_rows = read(workspace / manifest["parent"]["id"] / "normalized/records.json")
    geo = read(workspace / "data01b01-geographic-review.json")
    output = REPO / "data/vietnam/data01b01"
    # Directory inventory is an observation at first export, not a dataset transformation.
    # Preserve that labelled observation on rerun as unrelated external evidence accumulates.
    previous_inventory = (
        read(output / "acquisition-summary.json")
        if (output / "acquisition-summary.json").exists()
        else {}
    )

    def inventory_size(key: str, folder: Path) -> int:
        if key in previous_inventory:
            return int(previous_inventory[key])
        return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())

    artifacts = {
        "quality-summary.json": read(batch / "reports/quality-summary.json"),
        "batch-manifest.json": manifest,
        "boundary-audit.json": geo,
        "geometry-extraction.json": {
            "first_extraction": source_metrics,
            "independent_replay": extraction_replay,
            "records_equal_excluding_local_read_timestamp": True,
        },
        "duplicate-review.json": read(batch / "curated/review-queue.json"),
        "acquisition-summary.json": {
            "metered_source_http_body_bytes": bodies,
            "measurement_scope": (
                "HTTP payloads recorded by Python source clients; excludes headers, "
                "research-browser transfers and optional-tool installation"
            ),
            "tool_install_network_bytes": "not metered; not claimed zero",
            "pbf_additional_network_bytes": 0,
            "requests": [{k: v for k, v in r.items() if k != "sample"} for r in requests],
            "resources": read(batch / "reports/resources.json"),
            "external_workspace_bytes": inventory_size("external_workspace_bytes", workspace),
            "new_batch_bytes": inventory_size("new_batch_bytes", batch),
            "new_discovery_bytes": inventory_size("new_discovery_bytes", discovery),
            "before_types": dict(Counter(r["record_type"] for r in parent_rows)),
            "after_types": dict(Counter(r["record_type"] for r in rows)),
            "supabase_writes": 0,
            "gemini_calls": 0,
        },
    }
    artifacts["export-manifest.json"] = {
        "batch": batch.name,
        "batch_manifest_sha256": file_hash(batch / "manifests/batch.json"),
        "geography_review_sha256": file_hash(workspace / "data01b01-geographic-review.json"),
        "extraction_replay_sha256": file_hash(
            workspace / "data01b01-extraction-replay/geometry-metrics.json"
        ),
        "full_records_exported": False,
    }
    output.mkdir(exist_ok=True)
    for name, value in artifacts.items():
        path = output / name
        if path.exists() and read(path) != value:
            raise ValueError("Refusing to overwrite a different retained aggregate")
        if not path.exists():
            save(path, value)
    print(f"Exported {len(artifacts)} replay-verified aggregate files, no full POI dataset")


if __name__ == "__main__":
    main()
