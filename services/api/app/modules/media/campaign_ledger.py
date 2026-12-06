"""File-locked external campaign ledger enforcing bounded live R2 verification limits.

Limits per campaign (never reset across runtime restarts):
- At most 3 source images uploaded
- At most 20 newly created test objects (originals + variants + replacements)
- At most 25 MiB cumulative uploaded bytes
- At most 100 total S3 API attempts (including retries, head/get/list/put/delete)
- All object keys strictly confined to verification/<campaign_id>/
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import REPOSITORY_ROOT

MAX_SOURCE_IMAGES = 3
MAX_NEW_OBJECTS = 20
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MiB
MAX_API_ATTEMPTS = 100


class R2CampaignLimitError(RuntimeError):
    """Raised when a controlled live R2 verification ceiling or scope boundary is exceeded."""


def _ensure_external_path(path: Path) -> Path:
    resolved = path.resolve()
    repo = REPOSITORY_ROOT.resolve()
    if resolved == repo or repo in resolved.parents:
        raise R2CampaignLimitError("R2 campaign ledger file must reside outside the Git repository")
    return resolved


@contextmanager
def _locked_ledger(path: Path) -> Iterator[tuple[Path, dict[str, Any]]]:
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


def _ensure_initialized(
    data: dict[str, Any],
    *,
    campaign_id: str,
    bucket: str,
    test_prefix: str,
    now: datetime,
) -> dict[str, Any]:
    namespace = f"{test_prefix.rstrip('/')}/{campaign_id}/"
    if not data:
        data.update(
            {
                "schema_version": "adora-r2-live-campaign-ledger-v1",
                "campaign_id": campaign_id,
                "bucket": bucket,
                "namespace": namespace,
                "max_source_images": MAX_SOURCE_IMAGES,
                "max_objects": MAX_NEW_OBJECTS,
                "max_upload_bytes": MAX_UPLOAD_BYTES,
                "max_api_attempts": MAX_API_ATTEMPTS,
                "source_images_used": 0,
                "objects_created_count": 0,
                "bytes_uploaded": 0,
                "api_attempts_used": 0,
                "created_objects": {},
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
    if data.get("closed_at"):
        raise R2CampaignLimitError("R2 live verification campaign is already closed")
    return data


class R2LiveCampaignLedger:
    """Persistent, cross-restart guard for bounded live Cloudflare R2 verification."""

    def __init__(
        self,
        *,
        ledger_file: Path,
        campaign_id: str,
        bucket: str,
        test_prefix: str = "verification/",
    ) -> None:
        self.ledger_file = _ensure_external_path(ledger_file)
        self.campaign_id = campaign_id
        self.bucket = bucket
        self.test_prefix = test_prefix.rstrip("/") + "/"
        self.namespace = f"{self.test_prefix}{self.campaign_id}/"

    def ensure_key_in_namespace(self, key: str) -> None:
        if not key.startswith(self.namespace):
            raise R2CampaignLimitError(
                f"Live R2 test key must stay strictly under '{self.namespace}'"
            )

    def reserve_source_image(self, *, operation_id: str, asset_id: str) -> dict[str, Any]:
        now = datetime.now(UTC)
        with _locked_ledger(self.ledger_file) as (resolved, data):
            state = _ensure_initialized(
                data,
                campaign_id=self.campaign_id,
                bucket=self.bucket,
                test_prefix=self.test_prefix,
                now=now,
            )
            used = int(state.get("source_images_used", 0))
            limit = int(state.get("max_source_images", MAX_SOURCE_IMAGES))
            if used + 1 > limit:
                raise R2CampaignLimitError(f"Live R2 source-image ceiling reached ({used}/{limit})")
            state["source_images_used"] = used + 1
            state["updated_at"] = now.isoformat()
            state.setdefault("operations", []).append(
                {
                    "type": "source_image_reserved",
                    "operation_id": operation_id,
                    "asset_id": asset_id,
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
        with _locked_ledger(self.ledger_file) as (resolved, data):
            state = _ensure_initialized(
                data,
                campaign_id=self.campaign_id,
                bucket=self.bucket,
                test_prefix=self.test_prefix,
                now=now,
            )
            attempts = int(state.get("api_attempts_used", 0))
            max_attempts = int(state.get("max_api_attempts", MAX_API_ATTEMPTS))
            if attempts + 1 > max_attempts:
                raise R2CampaignLimitError(
                    f"Live R2 API attempt ceiling reached ({attempts}/{max_attempts})"
                )
            if creates_object:
                obj_count = int(state.get("objects_created_count", 0))
                max_objs = int(state.get("max_objects", MAX_NEW_OBJECTS))
                if obj_count + 1 > max_objs:
                    raise R2CampaignLimitError(
                        f"Live R2 object creation ceiling reached ({obj_count}/{max_objs})"
                    )
                used_bytes = int(state.get("bytes_uploaded", 0))
                max_bytes = int(state.get("max_upload_bytes", MAX_UPLOAD_BYTES))
                if used_bytes + upload_bytes > max_bytes:
                    raise R2CampaignLimitError(
                        "Live R2 upload byte ceiling exceeded "
                        f"({used_bytes + upload_bytes}/{max_bytes})"
                    )
                state["objects_created_count"] = obj_count + 1
                state["bytes_uploaded"] = used_bytes + upload_bytes

            state["api_attempts_used"] = attempts + 1
            state["updated_at"] = now.isoformat()
            state.setdefault("operations", []).append(
                {
                    "seq": attempts + 1,
                    "action": action,
                    "key": key,
                    "upload_bytes": upload_bytes if creates_object else 0,
                    "timestamp_utc": now.isoformat(),
                }
            )
            _write_atomic(resolved, state)
            return attempts + 1

    def record_created_object(
        self,
        *,
        key: str,
        sha256: str,
        byte_size: int,
        content_type: str,
        operation_id: str,
    ) -> None:
        self.ensure_key_in_namespace(key)
        now = datetime.now(UTC)
        with _locked_ledger(self.ledger_file) as (resolved, data):
            state = _ensure_initialized(
                data,
                campaign_id=self.campaign_id,
                bucket=self.bucket,
                test_prefix=self.test_prefix,
                now=now,
            )
            created = state.setdefault("created_objects", {})
            created[key] = {
                "key": key,
                "sha256": sha256,
                "byte_size": byte_size,
                "content_type": content_type,
                "operation_id": operation_id,
                "created_at": now.isoformat(),
                "deleted_at": None,
            }
            state["updated_at"] = now.isoformat()
            _write_atomic(resolved, state)

    def record_deleted_object(self, *, key: str, verified_absent: bool) -> None:
        self.ensure_key_in_namespace(key)
        now = datetime.now(UTC)
        with _locked_ledger(self.ledger_file) as (resolved, data):
            if not data:
                return
            created = data.get("created_objects")
            if isinstance(created, dict) and key in created:
                created[key]["deleted_at"] = now.isoformat()
                created[key]["verified_absent"] = verified_absent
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

    def snapshot(self) -> dict[str, Any]:
        if not self.ledger_file.is_file():
            return {
                "campaign_id": self.campaign_id,
                "bucket": self.bucket,
                "namespace": self.namespace,
                "max_source_images": MAX_SOURCE_IMAGES,
                "max_objects": MAX_NEW_OBJECTS,
                "max_upload_bytes": MAX_UPLOAD_BYTES,
                "max_api_attempts": MAX_API_ATTEMPTS,
                "source_images_used": 0,
                "objects_created_count": 0,
                "bytes_uploaded": 0,
                "api_attempts_used": 0,
                "closed_at": None,
            }
        loaded = json.loads(self.ledger_file.read_text(encoding="utf-8"))
        return dict(loaded) if isinstance(loaded, dict) else {}

    def close(self, *, reason: str) -> dict[str, Any]:
        now = datetime.now(UTC)
        with _locked_ledger(self.ledger_file) as (resolved, data):
            if not data:
                data = _ensure_initialized(
                    data,
                    campaign_id=self.campaign_id,
                    bucket=self.bucket,
                    test_prefix=self.test_prefix,
                    now=now,
                )
            if not data.get("closed_at"):
                data["closed_at"] = now.isoformat()
                data["closed_reason"] = reason
            data["updated_at"] = now.isoformat()
            _write_atomic(resolved, data)
            return dict(data)
