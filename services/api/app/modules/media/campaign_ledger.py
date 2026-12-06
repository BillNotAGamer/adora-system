"""File-locked external campaign ledger enforcing bounded live R2 verification limits.

Limits per campaign (never reset across runtime restarts):
- At most 3 source images uploaded
- At most 20 newly created test objects (originals + variants + replacements)
- At most 25 MiB cumulative uploaded bytes
- At most 100 total S3 API attempts (including retries, head/get/list/put/delete)
- All object keys strictly confined to verification/<campaign_id>/
- Single campaign per written authorization_id via file-locked external registry
- Explicit separation of reserved, confirmed_successful, failed_before_transmission,
  ambiguous, and verified_absent object/attempt states.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from app.core.config import REPOSITORY_ROOT

MAX_SOURCE_IMAGES = 3
MAX_NEW_OBJECTS = 20
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MiB
MAX_API_ATTEMPTS = 100

AttemptOutcome = Literal[
    "reserved",
    "confirmed_successful",
    "failed_before_transmission",
    "ambiguous",
    "not_found",
]

CleanupVerdict = Literal[
    "VERIFIED_CLEAN",
    "RECONCILIATION_REQUIRED",
    "NO_WRITES_ATTEMPTED",
]


class R2CampaignLimitError(RuntimeError):
    """Raised when a controlled live R2 verification ceiling or scope boundary is exceeded."""


def _ensure_external_path(path: Path) -> Path:
    resolved = path.resolve()
    repo = REPOSITORY_ROOT.resolve()
    if resolved == repo or repo in resolved.parents:
        raise R2CampaignLimitError("R2 campaign ledger file must reside outside the Git repository")
    return resolved


@contextmanager
def _locked_json_file(path: Path) -> Iterator[tuple[Path, dict[str, Any]]]:
    resolved = _ensure_external_path(path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    lock_path = resolved.with_suffix(resolved.suffix + ".lock")
    with open(lock_path, "a+b") as lock_fp:
        if sys.platform == "win32":
            import msvcrt

            lock_fp.seek(0)
            msvcrt.locking(lock_fp.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_fp.fileno(), fcntl.LOCK_EX)
        try:
            data: dict[str, Any] = {}
            if resolved.is_file():
                raw = resolved.read_text(encoding="utf-8").strip()
                if raw:
                    loaded = json.loads(raw)
                    if isinstance(loaded, dict):
                        data = loaded
            yield resolved, data
        finally:
            if sys.platform == "win32":
                import msvcrt

                lock_fp.seek(0)
                msvcrt.locking(lock_fp.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock_fp.fileno(), fcntl.LOCK_UN)


def _write_atomic(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _bind_authorization(
    *,
    registry_file: Path,
    authorization_id: str,
    campaign_id: str,
    ledger_file: Path,
    bucket: str,
    now: datetime,
) -> None:
    """Enforce strictly one campaign per written authorization_id across restarts."""
    with _locked_json_file(registry_file) as (resolved, data):
        if not data:
            data.update(
                {
                    "schema_version": "adora-r2-authorization-registry-v1",
                    "authorizations": {},
                    "updated_at": now.isoformat(),
                }
            )
        auths = data.setdefault("authorizations", {})
        existing = auths.get(authorization_id)
        if isinstance(existing, dict):
            bound_campaign = str(existing.get("campaign_id") or "")
            if bound_campaign and bound_campaign != campaign_id:
                raise R2CampaignLimitError(
                    f"Authorization '{authorization_id}' is already bound to campaign "
                    f"'{bound_campaign}'; refusing to open duplicate campaign '{campaign_id}' "
                    "without new explicit authorization"
                )
            return
        auths[authorization_id] = {
            "campaign_id": campaign_id,
            "bucket": bucket,
            "ledger_file": str(ledger_file),
            "bound_at": now.isoformat(),
        }
        data["updated_at"] = now.isoformat()
        _write_atomic(resolved, data)


def _ensure_initialized(
    data: dict[str, Any],
    *,
    campaign_id: str,
    bucket: str,
    test_prefix: str,
    authorization_id: str | None,
    now: datetime,
    allow_closed: bool = False,
) -> dict[str, Any]:
    namespace = f"{test_prefix.rstrip('/')}/{campaign_id}/"
    if not data:
        data.update(
            {
                "schema_version": "adora-r2-live-campaign-ledger-v2",
                "campaign_id": campaign_id,
                "authorization_id": authorization_id,
                "bucket": bucket,
                "namespace": namespace,
                "max_source_images": MAX_SOURCE_IMAGES,
                "max_objects": MAX_NEW_OBJECTS,
                "max_upload_bytes": MAX_UPLOAD_BYTES,
                "max_api_attempts": MAX_API_ATTEMPTS,
                "source_images_used": 0,
                "source_images_reserved": 0,
                "distinct_source_sha256s": [],
                "objects_reserved_count": 0,
                "objects_confirmed_created_count": 0,
                "objects_failed_before_send_count": 0,
                "objects_ambiguous_count": 0,
                "objects_created_count": 0,
                "bytes_reserved": 0,
                "bytes_confirmed_uploaded": 0,
                "bytes_uploaded": 0,
                "api_attempts_used": 0,
                "created_objects": {},
                "ambiguous_objects": {},
                "object_states": {},
                "deleted_objects": [],
                "operations": [],
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
                "closed_at": None,
                "closed_reason": None,
            }
        )
        return data

    if data.get("campaign_id") != campaign_id:
        raise R2CampaignLimitError(
            f"Campaign ledger belongs to '{data.get('campaign_id')}', not '{campaign_id}'"
        )
    if data.get("bucket") != bucket:
        raise R2CampaignLimitError("Campaign ledger bucket mismatch")
    if authorization_id and data.get("authorization_id") and (
        data.get("authorization_id") != authorization_id
    ):
        raise R2CampaignLimitError(
            f"Campaign ledger authorization mismatch ('{data.get('authorization_id')}' != "
            f"'{authorization_id}')"
        )
    if data.get("closed_at") and not allow_closed:
        raise R2CampaignLimitError("R2 live verification campaign is already closed")

    # Backfill v2 tracking containers in memory when mutating a v1 ledger without breaking compat
    data.setdefault("source_images_reserved", int(data.get("source_images_used", 0)))
    data.setdefault("distinct_source_sha256s", [])
    data.setdefault("objects_reserved_count", int(data.get("objects_created_count", 0)))
    created_map = data.setdefault("created_objects", {})
    data.setdefault(
        "objects_confirmed_created_count",
        len(created_map) if isinstance(created_map, dict) else 0,
    )
    data.setdefault("objects_failed_before_send_count", 0)
    data.setdefault("objects_ambiguous_count", 0)
    data.setdefault("bytes_reserved", int(data.get("bytes_uploaded", 0)))
    data.setdefault(
        "bytes_confirmed_uploaded",
        sum(
            int(v.get("byte_size", 0))
            for v in (created_map.values() if isinstance(created_map, dict) else [])
            if isinstance(v, dict)
        ),
    )
    data.setdefault("ambiguous_objects", {})
    data.setdefault("object_states", {})
    return data


def compute_cleanup_summary(data: dict[str, Any]) -> dict[str, Any]:
    """Compute an honest cleanup & reconciliation summary from any v1 or v2 ledger snapshot.

    Never returns ``all_cleaned_verified_absent=True`` when unresolved confirmed or
    ambiguous put_object keys exist or when zero writes were confirmed/attempted.
    """
    raw_created = data.get("created_objects")
    created: dict[str, Any] = raw_created if isinstance(raw_created, dict) else {}
    raw_ambiguous = data.get("ambiguous_objects")
    ambiguous: dict[str, Any] = raw_ambiguous if isinstance(raw_ambiguous, dict) else {}
    raw_object_states = data.get("object_states")
    object_states: dict[str, Any] = (
        raw_object_states if isinstance(raw_object_states, dict) else {}
    )
    raw_operations = data.get("operations")
    operations: list[Any] = raw_operations if isinstance(raw_operations, list) else []

    confirmed_keys: set[str] = set()
    ambiguous_keys: set[str] = set()
    failed_before_send_keys: set[str] = set()
    verified_absent_keys: set[str] = set()

    for key, rec in created.items():
        if not isinstance(rec, dict):
            continue
        k = str(key)
        confirmed_keys.add(k)
        if rec.get("verified_absent") is True:
            verified_absent_keys.add(k)

    for key, rec in ambiguous.items():
        if not isinstance(rec, dict):
            continue
        k = str(key)
        if k not in confirmed_keys:
            ambiguous_keys.add(k)
        if rec.get("verified_absent") is True:
            verified_absent_keys.add(k)

    for key, rec in object_states.items():
        if not isinstance(rec, dict):
            continue
        k = str(key)
        status = str(rec.get("status") or "")
        if status == "confirmed_successful":
            confirmed_keys.add(k)
        elif status in {
            "ambiguous",
            "reserved",
            "confirmed_present_requires_cleanup",
            "delete_unverified",
        }:
            if k not in confirmed_keys:
                ambiguous_keys.add(k)
        elif status == "failed_before_transmission":
            failed_before_send_keys.add(k)
        if rec.get("verified_absent") is True or status == "verified_absent":
            verified_absent_keys.add(k)

    # Legacy v1 safety: any put_object attempt in operations that neither succeeded into
    # created_objects nor was proven failed_before_transmission is conservatively ambiguous.
    for op in operations:
        if not isinstance(op, dict):
            continue
        if op.get("action") != "put_object":
            continue
        op_key = op.get("key")
        if not isinstance(op_key, str) or not op_key:
            continue
        outcome = str(op.get("outcome") or "")
        if outcome == "failed_before_transmission":
            failed_before_send_keys.add(op_key)
        elif op_key not in confirmed_keys and op_key not in failed_before_send_keys:
            ambiguous_keys.add(op_key)

    unresolved_confirmed = sorted(k for k in confirmed_keys if k not in verified_absent_keys)
    unresolved_ambiguous = sorted(k for k in ambiguous_keys if k not in verified_absent_keys)
    unresolved_keys = sorted(set(unresolved_confirmed) | set(unresolved_ambiguous))

    tracked_write_keys = confirmed_keys | ambiguous_keys
    if unresolved_keys:
        verdict: CleanupVerdict = "RECONCILIATION_REQUIRED"
        all_cleaned_verified = False
    elif tracked_write_keys:
        verdict = "VERIFIED_CLEAN"
        all_cleaned_verified = True
    else:
        verdict = "NO_WRITES_ATTEMPTED"
        all_cleaned_verified = False

    return {
        "confirmed_created_count": len(confirmed_keys),
        "ambiguous_count": len(ambiguous_keys),
        "failed_before_transmission_count": len(failed_before_send_keys),
        "verified_absent_count": len(verified_absent_keys & tracked_write_keys),
        "unresolved_confirmed_keys": unresolved_confirmed,
        "unresolved_ambiguous_keys": unresolved_ambiguous,
        "unresolved_keys": unresolved_keys,
        "unresolved_count": len(unresolved_keys),
        "all_cleaned_verified_absent": all_cleaned_verified,
        "cleanup_verdict": verdict,
    }


class R2LiveCampaignLedger:
    """Persistent, cross-restart guard for bounded live Cloudflare R2 verification."""

    def __init__(
        self,
        *,
        ledger_file: Path,
        campaign_id: str,
        bucket: str,
        test_prefix: str = "verification/",
        authorization_id: str | None = None,
        registry_file: Path | None = None,
    ) -> None:
        self.ledger_file = _ensure_external_path(ledger_file)
        self.campaign_id = campaign_id
        self.bucket = bucket
        self.test_prefix = test_prefix.rstrip("/") + "/"
        self.namespace = f"{self.test_prefix}{self.campaign_id}/"
        self.authorization_id = authorization_id.strip() if authorization_id else None
        self.registry_file = (
            _ensure_external_path(registry_file)
            if registry_file is not None
            else self.ledger_file.parent / "r2-campaign-registry.json"
        )
        if self.authorization_id:
            _bind_authorization(
                registry_file=self.registry_file,
                authorization_id=self.authorization_id,
                campaign_id=self.campaign_id,
                ledger_file=self.ledger_file,
                bucket=self.bucket,
                now=datetime.now(UTC),
            )

    def ensure_key_in_namespace(self, key: str) -> None:
        if not key.startswith(self.namespace):
            raise R2CampaignLimitError(
                f"Live R2 test key must stay strictly under '{self.namespace}'"
            )

    def reserve_source_image(
        self,
        *,
        operation_id: str,
        asset_id: str,
        source_sha256: str | None = None,
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        with _locked_json_file(self.ledger_file) as (resolved, data):
            state = _ensure_initialized(
                data,
                campaign_id=self.campaign_id,
                bucket=self.bucket,
                test_prefix=self.test_prefix,
                authorization_id=self.authorization_id,
                now=now,
            )
            used = int(state.get("source_images_reserved", state.get("source_images_used", 0)))
            limit = int(state.get("max_source_images", MAX_SOURCE_IMAGES))
            if used + 1 > limit:
                raise R2CampaignLimitError(f"Live R2 source-image ceiling reached ({used}/{limit})")
            state["source_images_reserved"] = used + 1
            state["source_images_used"] = used + 1
            distinct_hashes = list(state.get("distinct_source_sha256s") or [])
            if source_sha256 and source_sha256 not in distinct_hashes:
                distinct_hashes.append(source_sha256)
            state["distinct_source_sha256s"] = distinct_hashes
            state["updated_at"] = now.isoformat()
            state.setdefault("operations", []).append(
                {
                    "type": "source_image_reserved",
                    "operation_id": operation_id,
                    "asset_id": asset_id,
                    "source_sha256": source_sha256,
                    "timestamp_utc": now.isoformat(),
                }
            )
            _write_atomic(resolved, state)
            return dict(state)

    def reserve_api_attempt(
        self,
        *,
        action: str,
        key: str | None = None,
        upload_bytes: int = 0,
        creates_object: bool = False,
    ) -> int:
        if key is not None:
            self.ensure_key_in_namespace(key)
        now = datetime.now(UTC)
        with _locked_json_file(self.ledger_file) as (resolved, data):
            state = _ensure_initialized(
                data,
                campaign_id=self.campaign_id,
                bucket=self.bucket,
                test_prefix=self.test_prefix,
                authorization_id=self.authorization_id,
                now=now,
            )
            attempts = int(state.get("api_attempts_used", 0))
            max_attempts = int(state.get("max_api_attempts", MAX_API_ATTEMPTS))
            if attempts + 1 > max_attempts:
                raise R2CampaignLimitError(
                    f"Live R2 API attempt ceiling reached ({attempts}/{max_attempts})"
                )
            seq = attempts + 1
            if creates_object:
                obj_reserved = int(
                    state.get("objects_reserved_count", state.get("objects_created_count", 0))
                )
                max_objs = int(state.get("max_objects", MAX_NEW_OBJECTS))
                if obj_reserved + 1 > max_objs:
                    raise R2CampaignLimitError(
                        f"Live R2 object creation ceiling reached ({obj_reserved}/{max_objs})"
                    )
                used_bytes = int(state.get("bytes_reserved", state.get("bytes_uploaded", 0)))
                max_bytes = int(state.get("max_upload_bytes", MAX_UPLOAD_BYTES))
                if used_bytes + upload_bytes > max_bytes:
                    raise R2CampaignLimitError(
                        "Live R2 upload byte ceiling exceeded "
                        f"({used_bytes + upload_bytes}/{max_bytes})"
                    )
                state["objects_reserved_count"] = obj_reserved + 1
                state["bytes_reserved"] = used_bytes + upload_bytes
                if key is not None:
                    obj_states = state.setdefault("object_states", {})
                    obj_states[key] = {
                        "key": key,
                        "status": "reserved",
                        "attempt_seq": seq,
                        "reserved_bytes": upload_bytes,
                        "verified_absent": False,
                        "updated_at": now.isoformat(),
                    }

            state["api_attempts_used"] = seq
            state["updated_at"] = now.isoformat()
            state.setdefault("operations", []).append(
                {
                    "seq": seq,
                    "action": action,
                    "key": key,
                    "creates_object": creates_object,
                    "upload_bytes": upload_bytes if creates_object else 0,
                    "outcome": "reserved",
                    "timestamp_utc": now.isoformat(),
                }
            )
            _write_atomic(resolved, state)
            return seq

    def record_attempt_outcome(
        self,
        *,
        seq: int,
        outcome: AttemptOutcome,
        key: str | None = None,
        http_status: int | None = None,
        error_type: str | None = None,
        detail: str | None = None,
    ) -> None:
        if key is not None:
            self.ensure_key_in_namespace(key)
        now = datetime.now(UTC)
        with _locked_json_file(self.ledger_file) as (resolved, data):
            if not data:
                return
            state = _ensure_initialized(
                data,
                campaign_id=self.campaign_id,
                bucket=self.bucket,
                test_prefix=self.test_prefix,
                authorization_id=self.authorization_id,
                now=now,
                allow_closed=True,
            )
            creates_object = False
            for op in reversed(state.get("operations") or []):
                if isinstance(op, dict) and op.get("seq") == seq:
                    creates_object = bool(
                        op.get("creates_object") or op.get("action") == "put_object"
                    )
                    op["outcome"] = outcome
                    op["completed_at"] = now.isoformat()
                    if http_status is not None:
                        op["http_status"] = http_status
                    if error_type:
                        op["error_type"] = error_type
                    if detail:
                        op["detail"] = detail[:240]
                    break

            if creates_object and key is not None:
                obj_states = state.setdefault("object_states", {})
                prev = obj_states.get(key) if isinstance(obj_states.get(key), dict) else {}
                prev_status = str(prev.get("status") or "")
                if outcome == "failed_before_transmission":
                    if prev_status != "failed_before_transmission":
                        state["objects_failed_before_send_count"] = (
                            int(state.get("objects_failed_before_send_count", 0)) + 1
                        )
                    obj_states[key] = {
                        **prev,
                        "key": key,
                        "status": "failed_before_transmission",
                        "attempt_seq": seq,
                        "http_status": http_status,
                        "error_type": error_type,
                        "verified_absent": False,
                        "updated_at": now.isoformat(),
                    }
                elif outcome == "ambiguous":
                    if prev_status != "ambiguous":
                        state["objects_ambiguous_count"] = (
                            int(state.get("objects_ambiguous_count", 0)) + 1
                        )
                    obj_states[key] = {
                        **prev,
                        "key": key,
                        "status": "ambiguous",
                        "attempt_seq": seq,
                        "http_status": http_status,
                        "error_type": error_type,
                        "detail": detail[:240] if detail else None,
                        "verified_absent": False,
                        "updated_at": now.isoformat(),
                    }
                    amb = state.setdefault("ambiguous_objects", {})
                    amb[key] = {
                        "key": key,
                        "attempt_seq": seq,
                        "error_type": error_type,
                        "http_status": http_status,
                        "detail": detail[:240] if detail else None,
                        "recorded_at": now.isoformat(),
                        "verified_absent": False,
                        "deleted_at": None,
                    }

            state["updated_at"] = now.isoformat()
            _write_atomic(resolved, state)

    def record_created_object(
        self,
        *,
        key: str,
        sha256: str,
        byte_size: int,
        content_type: str,
        operation_id: str,
        attempt_seq: int | None = None,
        http_status: int | None = 200,
    ) -> None:
        self.ensure_key_in_namespace(key)
        now = datetime.now(UTC)
        with _locked_json_file(self.ledger_file) as (resolved, data):
            state = _ensure_initialized(
                data,
                campaign_id=self.campaign_id,
                bucket=self.bucket,
                test_prefix=self.test_prefix,
                authorization_id=self.authorization_id,
                now=now,
            )
            created = state.setdefault("created_objects", {})
            already_confirmed = key in created
            created[key] = {
                "key": key,
                "sha256": sha256,
                "byte_size": byte_size,
                "content_type": content_type,
                "operation_id": operation_id,
                "created_at": now.isoformat(),
                "deleted_at": None,
                "verified_absent": False,
            }
            if not already_confirmed:
                state["objects_confirmed_created_count"] = (
                    int(state.get("objects_confirmed_created_count", 0)) + 1
                )
                state["bytes_confirmed_uploaded"] = (
                    int(state.get("bytes_confirmed_uploaded", 0)) + byte_size
                )
            state["objects_created_count"] = int(state["objects_confirmed_created_count"])
            state["bytes_uploaded"] = int(state["bytes_confirmed_uploaded"])

            obj_states = state.setdefault("object_states", {})
            obj_states[key] = {
                "key": key,
                "status": "confirmed_successful",
                "attempt_seq": attempt_seq,
                "byte_size": byte_size,
                "sha256": sha256,
                "operation_id": operation_id,
                "verified_absent": False,
                "updated_at": now.isoformat(),
            }
            amb = state.get("ambiguous_objects")
            if isinstance(amb, dict) and key in amb:
                del amb[key]

            if attempt_seq is not None:
                for op in reversed(state.get("operations") or []):
                    if isinstance(op, dict) and op.get("seq") == attempt_seq:
                        op["outcome"] = "confirmed_successful"
                        op["http_status"] = http_status
                        op["completed_at"] = now.isoformat()
                        break

            state["updated_at"] = now.isoformat()
            _write_atomic(resolved, state)

    def record_head_verification(
        self,
        *,
        key: str,
        exists: bool,
        http_status: int | None = None,
    ) -> None:
        self.ensure_key_in_namespace(key)
        now = datetime.now(UTC)
        with _locked_json_file(self.ledger_file) as (resolved, data):
            if not data:
                return
            state = _ensure_initialized(
                data,
                campaign_id=self.campaign_id,
                bucket=self.bucket,
                test_prefix=self.test_prefix,
                authorization_id=self.authorization_id,
                now=now,
                allow_closed=True,
            )
            verified_absent = not exists
            created = state.get("created_objects")
            if isinstance(created, dict) and key in created:
                created[key]["verified_absent"] = verified_absent
            amb = state.get("ambiguous_objects")
            if isinstance(amb, dict) and key in amb:
                amb[key]["verified_absent"] = verified_absent
                amb[key]["head_checked_at"] = now.isoformat()
                amb[key]["head_exists"] = exists
            obj_states = state.setdefault("object_states", {})
            prev = obj_states.get(key) if isinstance(obj_states.get(key), dict) else {}
            obj_states[key] = {
                **prev,
                "key": key,
                "status": (
                    "verified_absent" if verified_absent else "confirmed_present_requires_cleanup"
                ),
                "verified_absent": verified_absent,
                "head_http_status": http_status,
                "head_checked_at": now.isoformat(),
                "updated_at": now.isoformat(),
            }
            state["updated_at"] = now.isoformat()
            _write_atomic(resolved, state)

    def record_deleted_object(self, *, key: str, verified_absent: bool) -> None:
        self.ensure_key_in_namespace(key)
        now = datetime.now(UTC)
        with _locked_json_file(self.ledger_file) as (resolved, data):
            if not data:
                return
            created = data.get("created_objects")
            if isinstance(created, dict) and key in created:
                created[key]["deleted_at"] = now.isoformat()
                created[key]["verified_absent"] = verified_absent
            amb = data.get("ambiguous_objects")
            if isinstance(amb, dict) and key in amb:
                amb[key]["deleted_at"] = now.isoformat()
                amb[key]["verified_absent"] = verified_absent
            obj_states = data.setdefault("object_states", {})
            prev = obj_states.get(key) if isinstance(obj_states.get(key), dict) else {}
            obj_states[key] = {
                **prev,
                "key": key,
                "status": "verified_absent" if verified_absent else "delete_unverified",
                "deleted_at": now.isoformat(),
                "verified_absent": verified_absent,
                "updated_at": now.isoformat(),
            }
            deleted = data.setdefault("deleted_objects", [])
            deleted.append(
                {
                    "key": key,
                    "deleted_at": now.isoformat(),
                    "verified_absent": verified_absent,
                }
            )
            data["updated_at"] = now.isoformat()
            _write_atomic(resolved, data)

    def list_manifest_keys(self) -> list[str]:
        if not self.ledger_file.is_file():
            return []
        raw = json.loads(self.ledger_file.read_text(encoding="utf-8"))
        created = raw.get("created_objects") if isinstance(raw, dict) else {}
        if not isinstance(created, dict):
            return []
        return sorted(str(k) for k in created)

    def list_unresolved_keys(self) -> list[str]:
        if not self.ledger_file.is_file():
            return []
        raw = json.loads(self.ledger_file.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return []
        return list(compute_cleanup_summary(raw)["unresolved_keys"])

    def cleanup_summary(self) -> dict[str, Any]:
        return compute_cleanup_summary(self.snapshot())

    def snapshot(self) -> dict[str, Any]:
        if not self.ledger_file.is_file():
            return {
                "schema_version": "adora-r2-live-campaign-ledger-v2",
                "campaign_id": self.campaign_id,
                "authorization_id": self.authorization_id,
                "bucket": self.bucket,
                "namespace": self.namespace,
                "max_source_images": MAX_SOURCE_IMAGES,
                "max_objects": MAX_NEW_OBJECTS,
                "max_upload_bytes": MAX_UPLOAD_BYTES,
                "max_api_attempts": MAX_API_ATTEMPTS,
                "source_images_used": 0,
                "source_images_reserved": 0,
                "distinct_source_sha256s": [],
                "objects_reserved_count": 0,
                "objects_confirmed_created_count": 0,
                "objects_failed_before_send_count": 0,
                "objects_ambiguous_count": 0,
                "objects_created_count": 0,
                "bytes_reserved": 0,
                "bytes_confirmed_uploaded": 0,
                "bytes_uploaded": 0,
                "api_attempts_used": 0,
                "created_objects": {},
                "ambiguous_objects": {},
                "object_states": {},
                "deleted_objects": [],
                "operations": [],
                "closed_at": None,
            }
        loaded = json.loads(self.ledger_file.read_text(encoding="utf-8"))
        return dict(loaded) if isinstance(loaded, dict) else {}

    def close(self, *, reason: str) -> dict[str, Any]:
        now = datetime.now(UTC)
        with _locked_json_file(self.ledger_file) as (resolved, data):
            if not data:
                data = _ensure_initialized(
                    data,
                    campaign_id=self.campaign_id,
                    bucket=self.bucket,
                    test_prefix=self.test_prefix,
                    authorization_id=self.authorization_id,
                    now=now,
                )
            if not data.get("closed_at"):
                data["closed_at"] = now.isoformat()
                data["closed_reason"] = reason
            summary = compute_cleanup_summary(data)
            data["cleanup_summary"] = summary
            data["updated_at"] = now.isoformat()
            _write_atomic(resolved, data)
            return dict(data)
