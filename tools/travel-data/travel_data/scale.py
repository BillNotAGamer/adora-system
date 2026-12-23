"""Isolated v2 disk staging prototype. No acquisition, application DB or quality promotion."""

import hashlib
import json
import math
import os
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from travel_data.core import external_workspace


def encoded(value: Any) -> bytes:
    return (
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )
        + "\n"
    ).encode("utf-8")


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def atomic(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".pending")
    with temporary.open("wb") as stream:
        stream.write(encoded(value))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def tile_id(x: int, y: int) -> str:
    return f"grid1-v1:{x:+04d}:{y:+03d}"


def ownership(geometry: Any) -> tuple[str, list[str]]:
    """Half-open 1-degree owner from point-on-surface; full geometry is never clipped."""
    from shapely.geometry import box

    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("invalid_geometry")
    point = geometry.representative_point()
    if not (-180 <= point.x < 180 and -90 <= point.y < 90):
        raise ValueError("outside_supported_grid")
    xmin, ymin, xmax, ymax = geometry.bounds
    if (math.floor(xmax) - math.floor(xmin) + 1) * (math.floor(ymax) - math.floor(ymin) + 1) > 64:
        raise ValueError("geometry_partition_fanout_cap")
    references = [
        tile_id(x, y)
        for x in range(math.floor(xmin), math.floor(xmax) + 1)
        for y in range(math.floor(ymin), math.floor(ymax) + 1)
        if geometry.intersects(box(x, y, x + 1, y + 1))
    ]
    return tile_id(math.floor(point.x), math.floor(point.y)), sorted(references)


def identity(row: dict[str, Any]) -> str:
    source, kind, identifier = row["source"], row["source_type"], str(row["source_id"])
    if source == "osm" and kind not in ("node", "way", "relation"):
        raise ValueError("invalid_osm_namespace")
    if source not in ("osm", "overture") or not identifier:
        raise ValueError("unsupported_source_identity")
    return f"{source}:{kind}/{identifier}"


def process(
    root: Path,
    inputs: dict[Path, str],
    partitions: list[str],
    rows: Iterable[dict[str, Any]],
    *,
    cap: int = 5000,
    disk_cap: int = 32 * 1024 * 1024,
    fail_at: str = "",
    implementation_hash: str = "",
) -> dict[str, Any]:
    """Resume restarts bounded staging; never appends to or replaces accepted outputs."""
    root = external_workspace(root)
    root.mkdir(parents=True, exist_ok=True)
    lock = root / "execution.lock"
    with lock.open("x") as stream:
        stream.write("Exclusive local run; stale lock requires operator inspection")
    try:
        policy = sha(Path(__file__))
        contract = {
            "adapter_sha256": implementation_hash,
            "schema": "scale-v2",
            "inputs": {str(p.resolve()): h for p, h in inputs.items()},
            "policy_sha256": policy,
            "partitions": sorted(partitions),
            "candidate_cap": cap,
            "disk_cap": disk_cap,
            "sample_only": True,
        }
        for path, expected in inputs.items():
            if sha(path) != expected:
                raise ValueError("input_hash_mismatch")
        checkpoint = root / "checkpoint.json"
        if checkpoint.exists():
            prior = json.loads(checkpoint.read_bytes())
            if prior["contract"] != contract:
                raise ValueError("incompatible_checkpoint_identity")
            if prior["status"] == "COMPLETE":
                if sha(root / "records.jsonl") != prior["output_sha256"]:
                    raise ValueError("output_checksum_mismatch")
                if sha(root / "stage.sqlite") != prior["intermediate_sha256"]:
                    raise ValueError("intermediate_checksum_mismatch")
                return dict(prior)
            if (
                prior["status"] == "CHECKPOINTED"
                and sha(root / "stage.sqlite") != prior["intermediate_sha256"]
            ):
                raise ValueError("intermediate_checksum_mismatch")
        elif any((root / name).exists() for name in ("stage.sqlite", "records.jsonl")):
            raise ValueError("orphan_artifact_requires_review")
        if (root / "records.jsonl").exists():
            raise ValueError("unaccepted_output_requires_review")
        if fail_at == "before_checkpoint":
            raise RuntimeError("injected_before_checkpoint")
        state: dict[str, Any] = {
            "contract": contract,
            "status": "RUNNING",
            "examined": 0,
            "last_successful_checkpoint": None,
            "failure": None,
        }
        atomic(checkpoint, state)
        db = sqlite3.connect(root / "stage.sqlite")
        try:
            db.execute("PRAGMA cache_size=-2048")
            db.execute("PRAGMA temp_store=FILE")
            db.execute("DROP TABLE IF EXISTS observations")
            db.execute(
                "CREATE TABLE observations(id TEXT, digest TEXT, payload BLOB, "
                "PRIMARY KEY(id,digest))"
            )
            for row in rows:
                state["examined"] += 1
                if state["examined"] > cap:
                    raise OverflowError("candidate_cap")
                if row.get("quality_level") in ("R2", "R3"):
                    raise ValueError("quality_promotion_not_authorized")
                payload = encoded(row)
                if len(payload) > 65536:
                    raise OverflowError("record_byte_cap")
                db.execute(
                    "INSERT OR IGNORE INTO observations VALUES(?,?,?)",
                    (identity(row), hashlib.sha256(payload).hexdigest(), payload),
                )
                if fail_at == "staging":
                    raise RuntimeError("injected_staging")
                if state["examined"] % 100 == 0:
                    db.commit()
                    if sum(p.stat().st_size for p in root.iterdir() if p.is_file()) > disk_cap:
                        raise OverflowError("disk_cap")
            db.commit()
            if sum(p.stat().st_size for p in root.iterdir() if p.is_file()) > disk_cap:
                raise OverflowError("disk_cap")
            state["retained"] = db.execute(
                "SELECT count(DISTINCT id) FROM observations"
            ).fetchone()[0]
            state["variants"] = db.execute("SELECT count(*) FROM observations").fetchone()[0]
            state["duplicate_observations"] = state["examined"] - state["variants"]
            state["conflicting_identities"] = db.execute(
                "SELECT count(*) FROM (SELECT id FROM observations GROUP BY id HAVING count(*)>1)"
            ).fetchone()[0]
            state["status"] = "CHECKPOINTED"
            state["last_successful_checkpoint"] = "staging_complete"
            state["intermediate_sha256"] = sha(root / "stage.sqlite")
            atomic(checkpoint, state)
            pending = root / "records.pending"
            with pending.open("wb") as output:
                for (key,) in db.execute("SELECT DISTINCT id FROM observations ORDER BY id"):
                    variants = db.execute(
                        "SELECT payload FROM observations WHERE id=? ORDER BY digest", (key,)
                    ).fetchall()
                    record = {
                        "source_identity": key,
                        "canonical_observation": json.loads(variants[0][0]),
                        "observations": [json.loads(v[0]) for v in variants],
                        "review_required": len(variants) > 1,
                        "publication_approved": False,
                    }
                    output.write(encoded(record))
                output.flush()
                os.fsync(output.fileno())
            if sum(p.stat().st_size for p in root.iterdir() if p.is_file()) > disk_cap:
                raise OverflowError("disk_cap")
            if fail_at == "publication":
                raise RuntimeError("injected_publication")
            os.replace(pending, root / "records.jsonl")
            state.update(
                status="COMPLETE",
                output_sha256=sha(root / "records.jsonl"),
                last_successful_checkpoint="output_finalized",
            )
            atomic(checkpoint, state)
            return state
        except Exception as error:
            state.update(
                status="INCOMPLETE_CAP" if isinstance(error, OverflowError) else "FAILED",
                failure=str(error),
            )
            atomic(checkpoint, state)
            raise
        finally:
            db.close()
    finally:
        lock.unlink()
