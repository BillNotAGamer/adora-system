"""DATA-01A acquisition and deterministic offline replay; never imports application code."""

import argparse
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from travel_data.acquire import Fetcher, osm, overture, wikidata
from travel_data.core import (
    AREAS,
    external_workspace,
    fingerprint,
    normalize,
    quality_summary,
    resolve,
)
from travel_data.geofabrik import geofabrik


def save(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def assess(batch: Path, write_outputs: bool = True) -> dict[str, Any]:
    envelopes = json.loads((batch / "staging/envelopes.json").read_text(encoding="utf-8"))
    normalized = [normalize(row) for row in envelopes]
    entities, review, duplicates = resolve(normalized)
    summary = quality_summary(normalized, entities, review, duplicates)
    summary["normalized_sha256"] = fingerprint(normalized)
    summary["curated_sha256"] = fingerprint(entities)
    if write_outputs:
        save(batch / "normalized/records.json", normalized)
        save(batch / "curated/entities.json", entities)
        save(batch / "curated/review-queue.json", review)
        save(batch / "reports/quality-summary.json", summary)
    return summary


def file_hash(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def verify_inputs(batch: Path, manifest: dict[str, Any], seen: set[Path] | None = None) -> None:
    seen = set() if seen is None else seen
    if batch.resolve() in seen:
        raise ValueError("Cyclic retained batch lineage")
    seen.add(batch.resolve())
    for relative, expected in manifest["outputs"].items():
        path = (batch / relative).resolve()
        if not path.is_relative_to(batch.resolve()) or file_hash(path) != expected["sha256"]:
            raise ValueError("Retained input/output checksum mismatch")
    for source in manifest["sources"].values():
        if source.get("reused_from"):
            continue
        for event in source.get("requests", []):
            if event.get("status") == 206 and event.get("range") and event.get("sha256"):
                key = hashlib.sha256((event["url"] + event["range"]).encode()).hexdigest()
                if file_hash(batch / "cache" / (key + ".range")) != event["sha256"]:
                    raise ValueError("Parquet byte-range evidence checksum mismatch")
    if parent_ref := manifest.get("parent_batch"):
        parent = (batch.parent / parent_ref["id"]).resolve()
        if parent.parent != batch.parent.resolve():
            raise ValueError("Invalid retained parent path")
        path = parent / "manifests/batch.json"
        if file_hash(path) != parent_ref["manifest_sha256"]:
            raise ValueError("Parent batch manifest checksum mismatch")
        verify_inputs(parent, json.loads(path.read_text(encoding="utf-8")), seen)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["acquire", "replay"])
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--batch", default="pilot-20261126")
    parser.add_argument(
        "--sources",
        nargs="*",
        choices=["overture", "geofabrik"],
        default=[],
    )
    parser.add_argument(
        "--reuse-batch", help="Reuse checksummed envelopes without new network calls"
    )
    args = parser.parse_args()
    if args.action == "acquire" and not args.sources and not args.reuse_batch:
        parser.error(
            "Select explicit enabled sources or a retained batch; no implicit HTTP requests"
        )
    root = external_workspace(args.workspace)
    if not args.batch.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Simple unique batch ID required")
    batch = root / args.batch
    if args.action == "replay":
        retained = json.loads((batch / "manifests/batch.json").read_text(encoding="utf-8"))
        verify_inputs(batch, retained)
        expected = json.loads((batch / "reports/quality-summary.json").read_text(encoding="utf-8"))
        actual = assess(batch, write_outputs=False)
        if actual != expected:
            raise ValueError("Deterministic replay differs from retained evidence")
        print(
            json.dumps(
                {
                    "status": "replay_identical",
                    "curated_sha256": actual["curated_sha256"],
                }
            )
        )
        return
    batch.mkdir(parents=True, exist_ok=False)
    for name in (
        "raw",
        "staging",
        "normalized",
        "curated",
        "manifests",
        "reports",
        "cache",
    ):
        (batch / name).mkdir()
    started = time.perf_counter()
    manifest: dict[str, Any] = {
        "schema": "adora-data01a-v1",
        "created_at": datetime.now(UTC).isoformat(),
        "areas": AREAS,
        "normalizer_sha256": file_hash(Path(__file__).parent / "travel_data/core.py"),
        "sources": {},
        "supabase_writes": 0,
        "gemini_calls": 0,
        "pre_transfer_plan": {
            "overture_payload_cap": 96 * 1024 * 1024,
            "osm_payload_cap": 8 * 1024 * 1024,
            "wikidata_payload_cap": 16 * 1024 * 1024,
            "geofabrik_pbf_download": "geofabrik" in args.sources,
            "geofabrik_payload_cap": 350_000_000 if "geofabrik" in args.sources else 0,
            "max_overture_records_per_area": 120,
            "max_osm_records_per_area": 180,
            "wikidata_max_entities": 24,
        },
    }
    save(batch / "manifests/batch.json", manifest)
    envelopes: list[dict[str, Any]] = []
    osm_rows: list[dict[str, Any]] = []
    if args.reuse_batch:
        if not args.reuse_batch.replace("-", "").replace("_", "").isalnum():
            raise ValueError("Simple parent batch ID required")
        parent = root / args.reuse_batch
        prior = json.loads((parent / "manifests/batch.json").read_text(encoding="utf-8"))
        verify_inputs(parent, prior)
        envelopes = json.loads((parent / "staging/envelopes.json").read_text(encoding="utf-8"))
        osm_rows = [row for row in envelopes if row["source"] == "osm"]
        manifest["parent_batch"] = {
            "id": args.reuse_batch,
            "manifest_sha256": file_hash(parent / "manifests/batch.json"),
        }
        for key, value in prior["sources"].items():
            manifest["sources"][key] = {
                **value,
                "reused_from": args.reuse_batch,
                "original_bytes_acquired": value.get("original_bytes_acquired", 0)
                + value["bytes_acquired"],
                "bytes_acquired": 0,
            }
    for source, budget in (
        ("overture", 96 * 1024 * 1024),
        ("osm", 8 * 1024 * 1024),
        ("wikidata", 16 * 1024 * 1024),
        ("geofabrik", 350_001_024),
    ):
        if source not in args.sources:
            continue
        fetcher = Fetcher(batch, budget)
        beginning = time.perf_counter()
        try:
            if source == "wikidata":
                rows, meta = wikidata(fetcher, AREAS, osm_rows)
            elif source == "geofabrik":
                rows, meta = geofabrik(fetcher, AREAS)
            else:
                rows, meta = (overture if source == "overture" else osm)(fetcher, AREAS)
            envelopes += rows
            if source == "osm":
                osm_rows = rows
            manifest["sources"][source] = {
                "status": "success" if rows else "empty",
                "records": len(rows),
                **meta,
            }
        except Exception as error:
            manifest["sources"][source] = {
                "status": "failed",
                "error_class": type(error).__name__,
                "records": 0,
            }
            print(
                json.dumps(
                    {
                        "source": source,
                        "status": "failed",
                        "error_class": type(error).__name__,
                        "detail": str(error)[:1200],
                    }
                ),
                flush=True,
            )
        finally:
            fetcher.client.close()
            manifest["sources"][source].update(
                bytes_acquired=fetcher.bytes,
                elapsed_seconds=round(time.perf_counter() - beginning, 3),
                requests=fetcher.events,
            )
            save(batch / "manifests/batch.json", manifest)
            save(batch / "staging/envelopes.json", envelopes)
            print(
                json.dumps(
                    {
                        "source": source,
                        "status": manifest["sources"][source]["status"],
                        "records": manifest["sources"][source]["records"],
                        "bytes": fetcher.bytes,
                    }
                ),
                flush=True,
            )
    save(batch / "staging/envelopes.json", envelopes)
    summary = assess(batch)
    manifest["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    manifest["actual_bytes_acquired"] = sum(
        s["bytes_acquired"] for s in manifest["sources"].values()
    )
    manifest["source_lineage_payload_bytes"] = sum(
        s["bytes_acquired"] + s.get("original_bytes_acquired", 0)
        for s in manifest["sources"].values()
    )
    manifest["outputs"] = {
        str(p.relative_to(batch)): {
            "bytes": p.stat().st_size,
            "sha256": file_hash(p),
        }
        for folder in ("raw", "staging", "normalized", "curated", "reports")
        for p in sorted((batch / folder).glob("*"))
        if p.is_file()
    }
    save(batch / "manifests/batch.json", manifest)
    print(json.dumps({"batch": str(batch), "quality": summary}, ensure_ascii=False))


if __name__ == "__main__":
    main()
