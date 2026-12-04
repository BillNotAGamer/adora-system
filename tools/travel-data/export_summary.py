"""Export only verified aggregate DATA-01A evidence; never individual POIs/raw data."""

import argparse
import importlib.metadata
import json
from pathlib import Path
from typing import Any

from run import assess, file_hash, verify_inputs
from travel_data.core import REPO, external_workspace


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True, type=Path)
    parser.add_argument("--diagnostic-batch", type=Path)
    args = parser.parse_args()
    batch = external_workspace(args.batch)
    manifest = json.loads((batch / "manifests/batch.json").read_text(encoding="utf-8"))
    verify_inputs(batch, manifest)
    expected = json.loads((batch / "reports/quality-summary.json").read_text(encoding="utf-8"))
    if assess(batch, write_outputs=False) != expected:
        raise ValueError("Aggregate replay mismatch; export rejected")
    if manifest["normalizer_sha256"] != file_hash(Path(__file__).parent / "travel_data/core.py"):
        raise ValueError("Normalizer differs from the assessed batch")
    compact: dict[str, Any] = {
        "schema": manifest["schema"],
        "batch": batch.name,
        "external_workspace": str(batch.parent),
        "batch_manifest_sha256": file_hash(batch / "manifests/batch.json"),
        "normalizer_sha256": manifest["normalizer_sha256"],
        "areas": manifest["areas"],
        "created_at": manifest["created_at"],
        "replay_verified": True,
        "sources": {
            key: {k: v for k, v in value.items() if k != "requests"}
            for key, value in manifest["sources"].items()
        },
        "source_lineage_payload_bytes": manifest["source_lineage_payload_bytes"],
        "this_offline_checkpoint_new_network_bytes": manifest["actual_bytes_acquired"],
        "assessment_elapsed_seconds": manifest["elapsed_seconds"],
        "tool_versions": {
            name: importlib.metadata.version(name) for name in ("duckdb", "osmium", "httpx")
        },
        "supabase_writes": 0,
        "gemini_calls": 0,
        "data_publication_authorized": False,
        "production_import_supported": False,
    }
    if args.diagnostic_batch:
        diagnostic = external_workspace(args.diagnostic_batch)
        history = json.loads((diagnostic / "manifests/batch.json").read_text(encoding="utf-8"))
        compact["excluded_diagnostic_attempt"] = {
            "batch": diagnostic.name,
            "manifest_sha256": file_hash(diagnostic / "manifests/batch.json"),
            "elapsed_seconds": history["elapsed_seconds"],
            "sources": {
                name: {
                    "status": value["status"],
                    "bytes_acquired": value["bytes_acquired"],
                    "http_statuses": [event.get("status") for event in value["requests"]],
                }
                for name, value in history["sources"].items()
            },
            "partial_osm_raw_elements": sum(
                len(value["elements"])
                for path in (diagnostic / "raw").glob("*.json")
                for value in [json.loads(path.read_text(encoding="utf-8"))]
                if "elements" in value
            ),
        }
    directory = REPO / "data/vietnam"
    directory.mkdir(parents=True, exist_ok=True)
    for name, value in (("quality-summary.json", expected), ("batch-manifest.json", compact)):
        content = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        path = directory / name
        if path.exists() and path.read_text(encoding="utf-8") != content:
            raise ValueError("Existing aggregate differs; preserve it for review")
        if not path.exists():
            path.write_text(content, encoding="utf-8")
    print(
        json.dumps({"status": "verified_aggregate_export", "records": expected["raw_candidates"]})
    )


if __name__ == "__main__":
    main()
