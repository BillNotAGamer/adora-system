"""Typed storage backend abstraction supporting local filesystem and Cloudflare R2 (S3 API).

Design invariants:
- Synchronous boto3 and disk I/O run inside asyncio.to_thread so FastAPI's event loop never blocks.
- Strict object-key validation rejects path traversal, arbitrary prefixes, and control characters.
- Never silently fall back from Cloudflare R2 to local storage after an R2 failure.
- Never log secrets, signed URLs, or unrelated bucket object inventories.
- In live verification mode, all R2 writes/reads/deletes are gated by R2LiveCampaignLedger.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    NoCredentialsError,
    ReadTimeoutError,
)

from app.core.config import REPOSITORY_ROOT, Settings, get_settings
from app.modules.media.campaign_ledger import (
    AttemptOutcome,
    R2CampaignLimitError,
    R2LiveCampaignLedger,
)

StorageProviderName = Literal["local", "r2"]

_SAFE_KEY_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._/-]{2,300}$")


class MediaStorageError(RuntimeError):
    """Base error for media storage operations."""

    def __init__(self, message: str, *, code: str = "storage_error") -> None:
        super().__init__(message)
        self.code = code


class MediaStorageConfigError(MediaStorageError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="configuration_error")


class MediaStorageAuthError(MediaStorageError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="authentication_error")


class MediaStoragePermissionError(MediaStorageError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="permission_error")


class MediaStorageNotFoundError(MediaStorageError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="not_found")


class MediaStorageNetworkError(MediaStorageError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="network_error")


class MediaStorageIntegrityError(MediaStorageError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="integrity_mismatch")


@dataclass(frozen=True)
class StoredObjectMeta:
    provider: StorageProviderName
    bucket: str | None
    key: str
    byte_size: int
    content_type: str | None
    sha256: str | None
    etag: str | None = None
    metadata: dict[str, str] | None = None


@dataclass(frozen=True)
class ConnectivityCheckResult:
    ok: bool
    provider: StorageProviderName
    bucket: str | None
    region: str | None
    status_code: str
    http_status: int | None
    detail: str


def validate_storage_key(
    key: str,
    *,
    allowed_prefixes: tuple[str, ...] | None = None,
    allow_legacy_flat: bool = False,
) -> str:
    """Enforce strict collision-safe object keys; block traversal, backslashes, and wild paths."""
    cleaned = key.strip()
    if (
        not cleaned
        or cleaned.startswith("/")
        or cleaned.endswith("/")
        or "\\" in cleaned
        or ".." in cleaned
        or "//" in cleaned
        or not _SAFE_KEY_RE.fullmatch(cleaned)
    ):
        raise MediaStorageConfigError("Unsafe or malformed storage object key rejected")
    if allow_legacy_flat and "/" not in cleaned:
        return cleaned
    if allowed_prefixes is not None and not any(cleaned.startswith(p) for p in allowed_prefixes):
        raise MediaStorageConfigError("Storage object key is outside authorized logical prefixes")
    return cleaned


class MediaStorageBackend(Protocol):
    provider_name: StorageProviderName
    bucket_name: str | None

    async def put_object(
        self,
        *,
        key: str,
        data: bytes,
        content_type: str,
        sha256: str,
        metadata: dict[str, str] | None = None,
    ) -> StoredObjectMeta: ...

    async def get_object(
        self,
        *,
        key: str,
        expected_sha256: str | None = None,
        allow_legacy_flat: bool = False,
    ) -> tuple[bytes, StoredObjectMeta]: ...

    async def head_object(
        self,
        *,
        key: str,
        allow_legacy_flat: bool = False,
    ) -> StoredObjectMeta: ...

    async def delete_object(
        self,
        *,
        key: str,
        authorized_operation_id: str | None = None,
    ) -> bool: ...

    async def generate_presigned_get_url(
        self,
        *,
        key: str,
        expires_in_seconds: int | None = None,
    ) -> str: ...

    async def check_connectivity(self) -> ConnectivityCheckResult: ...


class LocalFilesystemMediaStorage:
    """External local filesystem media backend preserving full offline development compatibility."""

    provider_name: StorageProviderName = "local"
    bucket_name: str | None = None

    def __init__(self, root_dir: Path, *, allowed_prefixes: tuple[str, ...]) -> None:
        resolved = root_dir.resolve()
        repo = REPOSITORY_ROOT.resolve()
        if resolved == repo or repo in resolved.parents:
            raise MediaStorageConfigError("Local media storage root must be outside Git")
        self._root = resolved
        self._allowed_prefixes = allowed_prefixes

    def _safe_path(self, key: str, *, allow_legacy_flat: bool = False) -> Path:
        validated = validate_storage_key(
            key,
            allowed_prefixes=self._allowed_prefixes,
            allow_legacy_flat=allow_legacy_flat,
        )
        candidate = (self._root / validated).resolve()
        if candidate == self._root or self._root not in candidate.parents:
            raise MediaStorageConfigError("Resolved local media path escaped storage root")
        return candidate

    async def put_object(
        self,
        *,
        key: str,
        data: bytes,
        content_type: str,
        sha256: str,
        metadata: dict[str, str] | None = None,
    ) -> StoredObjectMeta:
        actual_sha = hashlib.sha256(data).hexdigest()
        if actual_sha != sha256:
            raise MediaStorageIntegrityError("Payload SHA-256 mismatch before local write")

        def _write() -> StoredObjectMeta:
            target = self._safe_path(key)
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(f".{target.name}.tmp")
            tmp.write_bytes(data)
            os.replace(tmp, target)
            return StoredObjectMeta(
                provider="local",
                bucket=None,
                key=key,
                byte_size=len(data),
                content_type=content_type,
                sha256=actual_sha,
                etag=actual_sha[:32],
                metadata=dict(metadata or {}),
            )

        return await asyncio.to_thread(_write)

    async def get_object(
        self,
        *,
        key: str,
        expected_sha256: str | None = None,
        allow_legacy_flat: bool = False,
    ) -> tuple[bytes, StoredObjectMeta]:
        def _read() -> tuple[bytes, StoredObjectMeta]:
            target = self._safe_path(key, allow_legacy_flat=allow_legacy_flat)
            if not target.is_file():
                raise MediaStorageNotFoundError("Requested local media object does not exist")
            raw = target.read_bytes()
            actual_sha = hashlib.sha256(raw).hexdigest()
            if expected_sha256 and actual_sha != expected_sha256:
                raise MediaStorageIntegrityError("Local media object integrity check failed")
            return raw, StoredObjectMeta(
                provider="local",
                bucket=None,
                key=key,
                byte_size=len(raw),
                content_type=None,
                sha256=actual_sha,
                etag=actual_sha[:32],
            )

        return await asyncio.to_thread(_read)

    async def head_object(
        self,
        *,
        key: str,
        allow_legacy_flat: bool = False,
    ) -> StoredObjectMeta:
        def _head() -> StoredObjectMeta:
            target = self._safe_path(key, allow_legacy_flat=allow_legacy_flat)
            if not target.is_file():
                raise MediaStorageNotFoundError("Requested local media object does not exist")
            st = target.stat()
            return StoredObjectMeta(
                provider="local",
                bucket=None,
                key=key,
                byte_size=int(st.st_size),
                content_type=None,
                sha256=None,
            )

        return await asyncio.to_thread(_head)

    async def delete_object(
        self,
        *,
        key: str,
        authorized_operation_id: str | None = None,
    ) -> bool:
        del authorized_operation_id

        def _delete() -> bool:
            target = self._safe_path(key, allow_legacy_flat=True)
            if not target.is_file():
                return False
            target.unlink()
            return True

        return await asyncio.to_thread(_delete)

    async def generate_presigned_get_url(
        self,
        *,
        key: str,
        expires_in_seconds: int | None = None,
    ) -> str:
        del key, expires_in_seconds
        raise MediaStorageConfigError("Presigned URLs are not used for local filesystem storage")

    async def check_connectivity(self) -> ConnectivityCheckResult:
        def _check() -> ConnectivityCheckResult:
            self._root.mkdir(parents=True, exist_ok=True)
            writable = os.access(self._root, os.W_OK)
            return ConnectivityCheckResult(
                ok=writable,
                provider="local",
                bucket=None,
                region="local",
                status_code="connected" if writable else "permission_error",
                http_status=200 if writable else None,
                detail=(
                    "Local external media directory is writable"
                    if writable
                    else "Local external media directory is not writable"
                ),
            )

        return await asyncio.to_thread(_check)


class CloudflareR2MediaStorage:
    """Cloudflare R2 S3-compatible private bucket storage adapter built on boto3."""

    provider_name: StorageProviderName = "r2"

    def __init__(
        self,
        *,
        settings: Settings,
        client: Any | None = None,
        campaign_ledger: R2LiveCampaignLedger | None = None,
    ) -> None:
        self._settings = settings
        self.bucket_name: str | None = settings.r2_bucket_name
        self._region = settings.r2_region or "auto"
        self._allowed_prefixes = (
            settings.r2_private_prefix,
            settings.r2_published_prefix,
            settings.r2_test_prefix,
        )
        self._campaign_ledger = campaign_ledger

        if client is not None:
            self._client = client
            return

        endpoint = settings.normalized_r2_endpoint_url()
        access_key = (
            settings.r2_access_key_id.get_secret_value().strip()
            if settings.r2_access_key_id is not None
            else ""
        )
        secret_key = (
            settings.r2_secret_access_key.get_secret_value().strip()
            if settings.r2_secret_access_key is not None
            else ""
        )
        if not access_key or not secret_key:
            raise MediaStorageConfigError(
                "R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY are required for Cloudflare R2"
            )

        # Single-attempt explicit retry control so every S3 API call is bounded and accounted for.
        # Disable boto3 1.36+ streaming CRC32 trailer checksums not supported by Cloudflare R2.
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=self._region,
            config=Config(
                signature_version="s3v4",
                # total_max_attempts=1 enforces 1 initial attempt + 0 automatic SDK retries
                # (note: botocore's legacy max_attempts=1 translates to total_max_attempts=2!).
                retries={"total_max_attempts": 1, "mode": "standard"},
                connect_timeout=settings.r2_timeout_seconds,
                read_timeout=settings.r2_timeout_seconds,
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                s3={"addressing_style": "path"},
            ),
        )
        # Strip Expect: 100-continue so PutObject does not stall/close behind HTTPS proxies.
        self._client.meta.events.register("before-send.s3.*", self._strip_expect_header)

    @staticmethod
    def _strip_expect_header(request: Any, **kwargs: Any) -> None:
        del kwargs
        headers = getattr(request, "headers", None)
        if headers is not None and "Expect" in headers:
            del headers["Expect"]

    def _map_client_error(self, exc: Exception) -> MediaStorageError:
        if isinstance(exc, R2CampaignLimitError):
            return MediaStoragePermissionError(str(exc))
        if isinstance(exc, NoCredentialsError):
            return MediaStorageAuthError("Cloudflare R2 credentials are missing")
        if isinstance(exc, (EndpointConnectionError, ConnectTimeoutError, ReadTimeoutError)):
            return MediaStorageNetworkError(
                f"Cloudflare R2 network/timeout failure ({type(exc).__name__})"
            )
        if isinstance(exc, ClientError):
            err = exc.response.get("Error") or {}
            meta = exc.response.get("ResponseMetadata") or {}
            code = str(err.get("Code") or "")
            http_status = int(meta.get("HTTPStatusCode") or 0)
            if code in {"InvalidAccessKeyId", "SignatureDoesNotMatch", "InvalidToken"} or (
                http_status == 401
            ):
                return MediaStorageAuthError(
                    f"Cloudflare R2 authentication failed ({code or http_status})"
                )
            if code in {"AccessDenied", "Unauthorized"} or http_status == 403:
                return MediaStoragePermissionError(
                    f"Cloudflare R2 permission denied ({code or http_status})"
                )
            if code in {"NoSuchBucket", "NoSuchKey", "404", "NotFound"} or http_status == 404:
                return MediaStorageNotFoundError(
                    f"Cloudflare R2 resource not found ({code or http_status})"
                )
            return MediaStorageError(
                f"Cloudflare R2 S3 error ({code or http_status})",
                code=f"s3_{code.lower()}" if code else "s3_error",
            )
        if isinstance(exc, BotoCoreError):
            return MediaStorageNetworkError(f"Cloudflare R2 client error ({type(exc).__name__})")
        return MediaStorageError(f"Unexpected Cloudflare R2 error ({type(exc).__name__})")

    @staticmethod
    def _classify_write_failure(exc: Exception) -> tuple[AttemptOutcome, int | None]:
        """Distinguish pre-transmission / 4xx rejections from network/timeout/5xx ambiguity."""
        if isinstance(exc, NoCredentialsError):
            return "failed_before_transmission", None
        if isinstance(exc, ClientError):
            meta = exc.response.get("ResponseMetadata") or {}
            raw_status = meta.get("HTTPStatusCode")
            http_status = int(raw_status) if raw_status else None
            if http_status is not None and 400 <= http_status < 500:
                return "failed_before_transmission", http_status
            return "ambiguous", http_status
        # Network timeouts, dropped connections (e.g. ConnectionClosedError), DNS/endpoint stalls,
        # or unknown BotoCore errors leave remote object existence uncertain until reconciled.
        return "ambiguous", None

    @staticmethod
    def _extract_http_status(exc: Exception) -> int | None:
        if isinstance(exc, ClientError):
            raw = (exc.response.get("ResponseMetadata") or {}).get("HTTPStatusCode")
            return int(raw) if raw else None
        return None

    def _validate_key(self, key: str) -> str:
        validated = validate_storage_key(key, allowed_prefixes=self._allowed_prefixes)
        if self._campaign_ledger is not None:
            self._campaign_ledger.ensure_key_in_namespace(validated)
        return validated

    async def put_object(
        self,
        *,
        key: str,
        data: bytes,
        content_type: str,
        sha256: str,
        metadata: dict[str, str] | None = None,
    ) -> StoredObjectMeta:
        validated_key = self._validate_key(key)
        actual_sha = hashlib.sha256(data).hexdigest()
        if actual_sha != sha256:
            raise MediaStorageIntegrityError("Payload SHA-256 mismatch before R2 upload")

        safe_meta = {
            "sha256": actual_sha,
            **{
                re.sub(r"[^a-z0-9_-]", "", k.lower())[:32]: str(v)[:160]
                for k, v in (metadata or {}).items()
                if k and v is not None
            },
        }
        operation_id = safe_meta.get("operation-id", "unknown")

        attempt_seq: int | None = None
        if self._campaign_ledger is not None:
            attempt_seq = self._campaign_ledger.reserve_api_attempt(
                action="put_object",
                key=validated_key,
                upload_bytes=len(data),
                creates_object=True,
            )

        def _put() -> StoredObjectMeta:
            try:
                resp = self._client.put_object(
                    Bucket=self.bucket_name,
                    Key=validated_key,
                    Body=data,
                    ContentType=content_type,
                    Metadata=safe_meta,
                )
            except Exception as exc:  # noqa: BLE001
                if self._campaign_ledger is not None and attempt_seq is not None:
                    outcome, http_status = self._classify_write_failure(exc)
                    self._campaign_ledger.record_attempt_outcome(
                        seq=attempt_seq,
                        outcome=outcome,
                        key=validated_key,
                        http_status=http_status,
                        error_type=type(exc).__name__,
                        detail=str(self._map_client_error(exc)),
                    )
                raise self._map_client_error(exc) from exc
            etag = str(resp.get("ETag") or "").strip('"') or None
            http_status_ok = int(
                (resp.get("ResponseMetadata") or {}).get("HTTPStatusCode") or 200
            )
            if self._campaign_ledger is not None:
                self._campaign_ledger.record_created_object(
                    key=validated_key,
                    sha256=actual_sha,
                    byte_size=len(data),
                    content_type=content_type,
                    operation_id=operation_id,
                    attempt_seq=attempt_seq,
                    http_status=http_status_ok,
                )
            return StoredObjectMeta(
                provider="r2",
                bucket=self.bucket_name,
                key=validated_key,
                byte_size=len(data),
                content_type=content_type,
                sha256=actual_sha,
                etag=etag,
                metadata=safe_meta,
            )

        return await asyncio.to_thread(_put)

    async def get_object(
        self,
        *,
        key: str,
        expected_sha256: str | None = None,
        allow_legacy_flat: bool = False,
    ) -> tuple[bytes, StoredObjectMeta]:
        del allow_legacy_flat
        validated_key = self._validate_key(key)
        attempt_seq: int | None = None
        if self._campaign_ledger is not None:
            attempt_seq = self._campaign_ledger.reserve_api_attempt(
                action="get_object", key=validated_key
            )

        def _get() -> tuple[bytes, StoredObjectMeta]:
            try:
                resp = self._client.get_object(Bucket=self.bucket_name, Key=validated_key)
                body = resp["Body"].read()
            except Exception as exc:  # noqa: BLE001
                mapped = self._map_client_error(exc)
                if self._campaign_ledger is not None and attempt_seq is not None:
                    outcome: AttemptOutcome = (
                        "not_found"
                        if isinstance(mapped, MediaStorageNotFoundError)
                        else "ambiguous"
                    )
                    self._campaign_ledger.record_attempt_outcome(
                        seq=attempt_seq,
                        outcome=outcome,
                        key=validated_key,
                        http_status=self._extract_http_status(exc),
                        error_type=type(exc).__name__,
                        detail=str(mapped),
                    )
                raise mapped from exc
            if self._campaign_ledger is not None and attempt_seq is not None:
                self._campaign_ledger.record_attempt_outcome(
                    seq=attempt_seq,
                    outcome="confirmed_successful",
                    key=validated_key,
                    http_status=int(
                        (resp.get("ResponseMetadata") or {}).get("HTTPStatusCode") or 200
                    ),
                )
            actual_sha = hashlib.sha256(body).hexdigest()
            if expected_sha256 and actual_sha != expected_sha256:
                raise MediaStorageIntegrityError("Cloudflare R2 object SHA-256 verification failed")
            etag = str(resp.get("ETag") or "").strip('"') or None
            content_type = resp.get("ContentType")
            meta = resp.get("Metadata")
            return body, StoredObjectMeta(
                provider="r2",
                bucket=self.bucket_name,
                key=validated_key,
                byte_size=len(body),
                content_type=str(content_type) if content_type else None,
                sha256=actual_sha,
                etag=etag,
                metadata=dict(meta) if isinstance(meta, dict) else None,
            )

        return await asyncio.to_thread(_get)

    async def head_object(
        self,
        *,
        key: str,
        allow_legacy_flat: bool = False,
    ) -> StoredObjectMeta:
        del allow_legacy_flat
        validated_key = self._validate_key(key)
        attempt_seq: int | None = None
        if self._campaign_ledger is not None:
            attempt_seq = self._campaign_ledger.reserve_api_attempt(
                action="head_object", key=validated_key
            )

        def _head() -> StoredObjectMeta:
            try:
                resp = self._client.head_object(Bucket=self.bucket_name, Key=validated_key)
            except Exception as exc:  # noqa: BLE001
                mapped = self._map_client_error(exc)
                http_status = self._extract_http_status(exc)
                if self._campaign_ledger is not None and attempt_seq is not None:
                    if isinstance(mapped, MediaStorageNotFoundError):
                        self._campaign_ledger.record_attempt_outcome(
                            seq=attempt_seq,
                            outcome="not_found",
                            key=validated_key,
                            http_status=http_status or 404,
                            error_type=type(exc).__name__,
                        )
                        self._campaign_ledger.record_head_verification(
                            key=validated_key,
                            exists=False,
                            http_status=http_status or 404,
                        )
                    else:
                        self._campaign_ledger.record_attempt_outcome(
                            seq=attempt_seq,
                            outcome="ambiguous",
                            key=validated_key,
                            http_status=http_status,
                            error_type=type(exc).__name__,
                            detail=str(mapped),
                        )
                raise mapped from exc
            http_status_ok = int(
                (resp.get("ResponseMetadata") or {}).get("HTTPStatusCode") or 200
            )
            if self._campaign_ledger is not None and attempt_seq is not None:
                self._campaign_ledger.record_attempt_outcome(
                    seq=attempt_seq,
                    outcome="confirmed_successful",
                    key=validated_key,
                    http_status=http_status_ok,
                )
                self._campaign_ledger.record_head_verification(
                    key=validated_key,
                    exists=True,
                    http_status=http_status_ok,
                )
            meta = resp.get("Metadata") if isinstance(resp.get("Metadata"), dict) else {}
            return StoredObjectMeta(
                provider="r2",
                bucket=self.bucket_name,
                key=validated_key,
                byte_size=int(resp.get("ContentLength") or 0),
                content_type=str(resp.get("ContentType")) if resp.get("ContentType") else None,
                sha256=str(meta.get("sha256")) if meta.get("sha256") else None,
                etag=str(resp.get("ETag") or "").strip('"') or None,
                metadata=dict(meta),
            )

        return await asyncio.to_thread(_head)

    async def delete_object(
        self,
        *,
        key: str,
        authorized_operation_id: str | None = None,
    ) -> bool:
        validated_key = self._validate_key(key)
        if authorized_operation_id is not None:
            # Verify ownership metadata before compensating orphan deletion
            head = await self.head_object(key=validated_key)
            owner_op = (head.metadata or {}).get("operation-id")
            if owner_op != authorized_operation_id:
                raise MediaStoragePermissionError(
                    "Refusing to delete R2 object whose operation-id ownership cannot be proven"
                )
        attempt_seq: int | None = None
        if self._campaign_ledger is not None:
            attempt_seq = self._campaign_ledger.reserve_api_attempt(
                action="delete_object", key=validated_key
            )

        def _delete() -> bool:
            try:
                resp = self._client.delete_object(Bucket=self.bucket_name, Key=validated_key)
                if self._campaign_ledger is not None and attempt_seq is not None:
                    self._campaign_ledger.record_attempt_outcome(
                        seq=attempt_seq,
                        outcome="confirmed_successful",
                        key=validated_key,
                        http_status=int(
                            (resp.get("ResponseMetadata") or {}).get("HTTPStatusCode") or 204
                        ),
                    )
                return True
            except Exception as exc:  # noqa: BLE001
                mapped = self._map_client_error(exc)
                if self._campaign_ledger is not None and attempt_seq is not None:
                    self._campaign_ledger.record_attempt_outcome(
                        seq=attempt_seq,
                        outcome="ambiguous",
                        key=validated_key,
                        http_status=self._extract_http_status(exc),
                        error_type=type(exc).__name__,
                        detail=str(mapped),
                    )
                raise mapped from exc

        return await asyncio.to_thread(_delete)

    async def generate_presigned_get_url(
        self,
        *,
        key: str,
        expires_in_seconds: int | None = None,
    ) -> str:
        validated_key = self._validate_key(key)
        max_ttl = min(int(self._settings.r2_presigned_url_expiry_seconds), 900)
        ttl = max(30, min(int(expires_in_seconds or max_ttl), max_ttl))

        def _sign() -> str:
            try:
                return str(
                    self._client.generate_presigned_url(
                        ClientMethod="get_object",
                        Params={"Bucket": self.bucket_name, "Key": validated_key},
                        ExpiresIn=ttl,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                raise self._map_client_error(exc) from exc

        return await asyncio.to_thread(_sign)

    async def check_connectivity(self) -> ConnectivityCheckResult:
        """Minimal read-only bucket-scoped ListObjectsV2(MaxKeys=1) check; never logs keys."""
        attempt_seq: int | None = None
        if self._campaign_ledger is not None:
            attempt_seq = self._campaign_ledger.reserve_api_attempt(
                action="list_objects_v2_preflight"
            )

        def _check() -> ConnectivityCheckResult:
            try:
                resp = self._client.list_objects_v2(Bucket=self.bucket_name, MaxKeys=1)
                meta = resp.get("ResponseMetadata") or {}
                http_status_ok = int(meta.get("HTTPStatusCode") or 200)
                if self._campaign_ledger is not None and attempt_seq is not None:
                    self._campaign_ledger.record_attempt_outcome(
                        seq=attempt_seq,
                        outcome="confirmed_successful",
                        http_status=http_status_ok,
                    )
                return ConnectivityCheckResult(
                    ok=True,
                    provider="r2",
                    bucket=self.bucket_name,
                    region=self._region,
                    status_code="connected",
                    http_status=http_status_ok,
                    detail=(
                        "Cloudflare R2 private bucket connectivity verified "
                        "(read-only MaxKeys=1)"
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                mapped = self._map_client_error(exc)
                http_status = self._extract_http_status(exc)
                if self._campaign_ledger is not None and attempt_seq is not None:
                    outcome: AttemptOutcome = (
                        "failed_before_transmission"
                        if (
                            isinstance(exc, NoCredentialsError)
                            or (http_status is not None and 400 <= http_status < 500)
                        )
                        else "ambiguous"
                    )
                    self._campaign_ledger.record_attempt_outcome(
                        seq=attempt_seq,
                        outcome=outcome,
                        http_status=http_status,
                        error_type=type(exc).__name__,
                        detail=str(mapped),
                    )
                return ConnectivityCheckResult(
                    ok=False,
                    provider="r2",
                    bucket=self.bucket_name,
                    region=self._region,
                    status_code=mapped.code,
                    http_status=http_status,
                    detail=str(mapped),
                )

        return await asyncio.to_thread(_check)


def build_campaign_ledger(settings: Settings | None = None) -> R2LiveCampaignLedger | None:
    cfg = settings or get_settings()
    if (
        cfg.r2_live_test_enabled
        and cfg.r2_live_campaign_id
        and cfg.r2_live_campaign_ledger_file is not None
    ):
        return R2LiveCampaignLedger(
            ledger_file=cfg.r2_live_campaign_ledger_file,
            campaign_id=cfg.r2_live_campaign_id,
            bucket=cfg.r2_bucket_name,
            test_prefix=cfg.r2_test_prefix,
            authorization_id=cfg.r2_live_authorization_id,
        )
    return None


def get_storage_backend(
    provider: StorageProviderName | None = None,
    *,
    settings: Settings | None = None,
) -> MediaStorageBackend:
    """Resolve the active or requested storage backend without silent R2-to-local fallback."""
    cfg = settings or get_settings()
    chosen = provider or cfg.media_storage_provider
    allowed_prefixes = (
        cfg.r2_private_prefix,
        cfg.r2_published_prefix,
        cfg.r2_test_prefix,
    )
    if chosen == "r2":
        if not cfg.r2_enabled:
            raise MediaStorageConfigError("Cloudflare R2 storage is disabled (R2_ENABLED=false)")
        return CloudflareR2MediaStorage(
            settings=cfg,
            campaign_ledger=build_campaign_ledger(cfg),
        )
    if cfg.admin_media_dir is None:
        raise MediaStorageConfigError(
            "ADORA_ADMIN_MEDIA_DIR is not configured for local media storage"
        )
    return LocalFilesystemMediaStorage(cfg.admin_media_dir, allowed_prefixes=allowed_prefixes)
