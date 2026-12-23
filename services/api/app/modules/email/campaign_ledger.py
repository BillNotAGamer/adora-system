"""Authoritative cross-runtime external campaign ledger for controlled Brevo live testing.

Prevents any second local runtime or database from independently obtaining another
eight-request live sending allowance. Uses OS-level advisory/mandatory file locking
and stores ONLY sanitized metadata (SHA-256 recipient hash, never raw emails/keys/OTPs).
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import REPOSITORY_ROOT

HARD_CAMPAIGN_MAX_REQUESTS = 8


def validate_external_ledger_path(path: Path) -> Path:
    resolved = path.resolve()
    repo_root = REPOSITORY_ROOT.resolve()
    if resolved == repo_root or repo_root in resolved.parents:
        raise ValueError("Live campaign ledger file must reside outside the Git repository")
    return resolved


@contextlib.contextmanager
def _locked_ledger_file(path: Path) -> Iterator[Path]:
    resolved = validate_external_ledger_path(path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    lock_path = resolved.with_suffix(resolved.suffix + ".lock")
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR)
    locked = False
    try:
        deadline = time.monotonic() + 10.0
        while True:
            try:
                if sys.platform == "win32":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Timed out acquiring live campaign ledger lock") from None
                time.sleep(0.02)
        yield resolved
    finally:
        if locked:
            with contextlib.suppress(OSError):
                if sys.platform == "win32":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_UN)
        with contextlib.suppress(OSError):
            os.close(fd)


def _read_ledger_unlocked(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return None
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Corrupt external live campaign ledger")
    return data


def _write_ledger_unlocked(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def initialize_external_campaign_ledger(
    path: Path,
    *,
    campaign_id: str,
    authorized_recipient_hash: str,
    max_requests: int,
    authorized_at: datetime,
    expires_at: datetime,
) -> dict[str, Any]:
    """Create or verify an external campaign ledger without ever resetting existing usage."""
    if not 1 <= max_requests <= HARD_CAMPAIGN_MAX_REQUESTS:
        raise ValueError(f"max_requests must be between 1 and {HARD_CAMPAIGN_MAX_REQUESTS}")
    if expires_at <= authorized_at:
        raise ValueError("expires_at must be strictly after authorized_at")

    with _locked_ledger_file(path) as resolved:
        existing = _read_ledger_unlocked(resolved)
        if existing is not None:
            if existing.get("closed_at"):
                raise ValueError(
                    f"Campaign ledger '{existing.get('campaign_id')}' is permanently closed "
                    "and cannot be reset or reopened"
                )
            if existing.get("campaign_id") != campaign_id:
                raise ValueError(
                    f"Campaign ledger already bound to '{existing.get('campaign_id')}'; "
                    "cannot silently overwrite with a different campaign"
                )
            if existing.get("authorized_recipient_hash") != authorized_recipient_hash:
                raise ValueError("Campaign ledger recipient hash mismatch")
            return existing

        record: dict[str, Any] = {
            "schema_version": "adora-brevo-live-campaign-ledger-v1",
            "campaign_id": campaign_id,
            "authorized_recipient_hash": authorized_recipient_hash,
            "max_requests": int(max_requests),
            "requests_used": 0,
            "authorized_at": authorized_at.astimezone(UTC).isoformat(),
            "expires_at": expires_at.astimezone(UTC).isoformat(),
            "closed_at": None,
            "attempts": [],
            "updated_at": datetime.now(UTC).isoformat(),
        }
        _write_ledger_unlocked(resolved, record)
        return record


def reserve_external_campaign_slot(
    path: Path,
    *,
    campaign_id: str,
    recipient_hash: str,
    message_id: str,
    logical_key: str,
    category: str,
    effective_max: int,
    now: datetime,
) -> tuple[bool, str | None, str | None]:
    """Atomically reserve one live send slot in the cross-runtime campaign ledger."""
    bounded_max = min(HARD_CAMPAIGN_MAX_REQUESTS, max(0, int(effective_max)))
    with _locked_ledger_file(path) as resolved:
        data = _read_ledger_unlocked(resolved)
        if data is None:
            return (
                False,
                "campaign_ledger_uninitialized",
                "External live campaign ledger is missing; live send blocked fail-closed",
            )
        if data.get("closed_at"):
            return (
                False,
                "campaign_closed",
                "Controlled live campaign is closed; further Brevo sends are blocked",
            )
        if data.get("campaign_id") != campaign_id:
            return (
                False,
                "campaign_id_mismatch",
                "Configured campaign_id does not match authoritative external campaign ledger",
            )
        if data.get("authorized_recipient_hash") != recipient_hash:
            return (
                False,
                "live_recipient_not_authorized",
                "Recipient does not match authorized campaign recipient hash",
            )
        raw_exp = data.get("expires_at")
        if not raw_exp:
            return (
                False,
                "campaign_expiry_missing",
                "Campaign expiration timestamp is missing; live send blocked fail-closed",
            )
        exp_dt = datetime.fromisoformat(str(raw_exp))
        if exp_dt <= now:
            return (
                False,
                "campaign_expired",
                "Controlled live verification campaign has expired",
            )
        ledger_max = min(HARD_CAMPAIGN_MAX_REQUESTS, int(data.get("max_requests") or 0))
        cap = min(ledger_max, bounded_max)
        used = int(data.get("requests_used") or 0)
        if used >= cap:
            return (
                False,
                "brevo_live_quota_exhausted",
                f"Authoritative campaign allowance exhausted ({used}/{cap})",
            )

        data["requests_used"] = used + 1
        attempts = list(data.get("attempts") or [])
        attempts.append(
            {
                "sequence_no": used + 1,
                "message_id": message_id,
                "logical_key": logical_key,
                "category": category,
                "reserved_at_utc": now.astimezone(UTC).isoformat(),
                "outcome": "reserved",
                "http_status": None,
                "provider_message_id": None,
                "error_code": None,
            }
        )
        data["attempts"] = attempts
        data["updated_at"] = now.astimezone(UTC).isoformat()
        _write_ledger_unlocked(resolved, data)
        return True, None, None


def record_external_campaign_outcome(
    path: Path,
    *,
    message_id: str,
    outcome: str,
    http_status: int | None,
    provider_message_id: str | None,
    error_code: str | None,
    now: datetime,
) -> None:
    """Update the most recent reserved attempt record with sanitized provider outcome."""
    with _locked_ledger_file(path) as resolved:
        data = _read_ledger_unlocked(resolved)
        if data is None:
            return
        attempts = list(data.get("attempts") or [])
        for entry in reversed(attempts):
            if entry.get("message_id") == message_id and entry.get("outcome") == "reserved":
                entry["outcome"] = outcome
                entry["http_status"] = http_status
                entry["provider_message_id"] = provider_message_id
                entry["error_code"] = error_code
                entry["completed_at_utc"] = now.astimezone(UTC).isoformat()
                break
        data["attempts"] = attempts
        data["updated_at"] = now.astimezone(UTC).isoformat()
        _write_ledger_unlocked(resolved, data)


def close_external_campaign_ledger(
    path: Path, *, reason: str, now: datetime | None = None
) -> dict[str, Any]:
    """Permanently close the external campaign ledger without resetting usage history."""
    ts = (now or datetime.now(UTC)).astimezone(UTC)
    with _locked_ledger_file(path) as resolved:
        data = _read_ledger_unlocked(resolved)
        if data is None:
            raise FileNotFoundError(f"External campaign ledger not found: {resolved}")
        if not data.get("closed_at"):
            data["closed_at"] = ts.isoformat()
            data["close_reason"] = reason[:200]
            data["updated_at"] = ts.isoformat()
            _write_ledger_unlocked(resolved, data)
        return data
