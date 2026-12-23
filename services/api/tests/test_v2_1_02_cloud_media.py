"""ADORA V2.1-02 comprehensive offline tests covering mandatory checks A through N."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError, ReadTimeoutError
from httpx import AsyncClient
from PIL import Image
from pydantic import SecretStr, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domain.models.admin_ops import CmsMediaAsset, CmsMediaRevision, CmsMediaVariant
from app.modules.admin.runtime_catalog import (
    invalidate_runtime_overlay_cache,
    load_published_runtime_overlay,
)
from app.modules.media.campaign_ledger import R2CampaignLimitError, R2LiveCampaignLedger
from app.modules.media.image_pipeline import (
    MediaValidationError,
    process_uploaded_image,
)
from app.modules.media.storage import (
    CloudflareR2MediaStorage,
    LocalFilesystemMediaStorage,
    MediaStorageAuthError,
    MediaStorageConfigError,
    MediaStorageNetworkError,
    MediaStoragePermissionError,
    validate_storage_key,
)


def _make_jpeg(
    width: int = 1600,
    height: int = 1000,
    *,
    color: tuple[int, int, int] = (36, 98, 74),
    exif_orientation: int | None = None,
    with_gps: bool = False,
) -> bytes:
    img = Image.new("RGB", (width, height), color)
    exif = img.getexif()
    if exif_orientation is not None:
        exif[274] = exif_orientation  # Orientation tag
    if with_gps:
        exif[34853] = {1: "N", 2: (11.0, 56.0, 0.0)}  # GPSInfo IFD
    buf = io.BytesIO()
    if exif_orientation is not None or with_gps:
        img.save(buf, format="JPEG", quality=92, exif=exif.tobytes())
    else:
        img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_rgba_png(width: int = 600, height: int = 400) -> bytes:
    img = Image.new("RGBA", (width, height), (28, 72, 58, 180))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class _FakeBody:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data


class _FakeS3Client:
    """In-memory S3 client stub exercising CloudflareR2MediaStorage without network calls."""

    def __init__(self) -> None:
        self.objects: dict[str, dict[str, Any]] = {}
        self.fail_put_on_call: int | None = None
        self.fail_with_error: Exception | None = None
        self.put_calls = 0

    def put_object(
        self,
        *,
        Bucket: str,
        Key: str,
        Body: bytes,
        ContentType: str,
        Metadata: dict[str, str],
    ) -> dict[str, Any]:
        self.put_calls += 1
        if self.fail_with_error is not None:
            raise self.fail_with_error
        if self.fail_put_on_call is not None and self.put_calls == self.fail_put_on_call:
            raise ReadTimeoutError(endpoint_url="https://fake.r2.cloudflarestorage.com")
        etag = hashlib.md5(Body).hexdigest()
        self.objects[f"{Bucket}/{Key}"] = {
            "Body": Body,
            "ContentType": ContentType,
            "Metadata": dict(Metadata),
            "ETag": f'"{etag}"',
            "ContentLength": len(Body),
        }
        return {"ETag": f'"{etag}"'}

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        if self.fail_with_error is not None:
            raise self.fail_with_error
        item = self.objects.get(f"{Bucket}/{Key}")
        if item is None:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
                "GetObject",
            )
        return {
            "Body": _FakeBody(item["Body"]),
            "ContentType": item["ContentType"],
            "Metadata": item["Metadata"],
            "ETag": item["ETag"],
        }

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        item = self.objects.get(f"{Bucket}/{Key}")
        if item is None:
            raise ClientError(
                {"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
                "HeadObject",
            )
        return {
            "ContentLength": item["ContentLength"],
            "ContentType": item["ContentType"],
            "Metadata": item["Metadata"],
            "ETag": item["ETag"],
        }

    def delete_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        self.objects.pop(f"{Bucket}/{Key}", None)
        return {"ResponseMetadata": {"HTTPStatusCode": 204}}

    def list_objects_v2(self, *, Bucket: str, MaxKeys: int = 1) -> dict[str, Any]:
        if self.fail_with_error is not None:
            raise self.fail_with_error
        return {
            "Name": Bucket,
            "MaxKeys": MaxKeys,
            "KeyCount": min(MaxKeys, len(self.objects)),
            "ResponseMetadata": {"HTTPStatusCode": 200},
        }

    def generate_presigned_url(
        self,
        *,
        ClientMethod: str,
        Params: dict[str, Any],
        ExpiresIn: int,
    ) -> str:
        return (
            f"https://fake.r2.cloudflarestorage.com/{Params['Bucket']}/{Params['Key']}"
            f"?X-Amz-Expires={ExpiresIn}&method={ClientMethod}"
        )


def _r2_settings(tmp_path: Path, **overrides: Any) -> Settings:
    acct = "a" * 32
    base: dict[str, Any] = {
        "_env_file": None,
        "media_storage_provider": "r2",
        "r2_enabled": True,
        "r2_account_id": acct,
        "r2_access_key_id": SecretStr("k" * 32),
        "r2_secret_access_key": SecretStr("s" * 64),
        "r2_bucket_name": "adora-system",
        "r2_endpoint_url": f"https://{acct}.r2.cloudflarestorage.com/adora-system",
        "r2_region": "auto",
        "r2_public_access": False,
        "admin_media_dir": tmp_path / "media-local",
    }
    base.update(overrides)
    return Settings(**base)


# ─── A & B: Storage adapter contract, R2 config & auth safety ───


@pytest.mark.asyncio
async def test_a_b_storage_adapter_contract_and_r2_config_safety(tmp_path: Path) -> None:
    cfg = _r2_settings(tmp_path)
    # Bucket-suffixed dashboard endpoint normalizes cleanly to account S3 endpoint
    assert cfg.normalized_r2_endpoint_url() == f"https://{'a' * 32}.r2.cloudflarestorage.com"

    # Reject public access, non-HTTPS, mismatched host, and enabling r2 without R2_ENABLED=true
    with pytest.raises(ValidationError, match="R2_PUBLIC_ACCESS"):
        _r2_settings(tmp_path, r2_public_access=True)
    with pytest.raises(ValidationError, match="HTTPS"):
        _r2_settings(tmp_path, r2_endpoint_url=f"http://{'a' * 32}.r2.cloudflarestorage.com")
    with pytest.raises(ValidationError, match="Cloudflare R2 account endpoint"):
        _r2_settings(tmp_path, r2_endpoint_url="https://evil.example.com/adora-system")
    with pytest.raises(ValidationError, match="R2_ENABLED=true"):
        _r2_settings(tmp_path, r2_enabled=False, media_storage_provider="r2")

    # Key traversal & arbitrary prefix blocked
    for bad in ("../secret.txt", "/private/a.webp", "private\\a.webp", "other/a.webp"):
        with pytest.raises(MediaStorageConfigError):
            validate_storage_key(bad, allowed_prefixes=("private/", "published/", "verification/"))

    # Local storage round-trip + integrity verification
    local = LocalFilesystemMediaStorage(
        tmp_path / "local-store",
        allowed_prefixes=("private/", "published/", "verification/"),
    )
    payload = b"hello-adora-media-bytes"
    sha = hashlib.sha256(payload).hexdigest()
    meta = await local.put_object(
        key="private/destination/da-lat/test/v1/original.jpg",
        data=payload,
        content_type="image/jpeg",
        sha256=sha,
    )
    assert meta.provider == "local" and meta.byte_size == len(payload)
    got, got_meta = await local.get_object(
        key="private/destination/da-lat/test/v1/original.jpg",
        expected_sha256=sha,
    )
    assert got == payload and got_meta.sha256 == sha
    assert (await local.check_connectivity()).ok is True

    # R2 storage adapter contract + error classification (auth, permission, missing bucket, network)
    fake = _FakeS3Client()
    r2 = CloudflareR2MediaStorage(settings=cfg, client=fake)
    assert (await r2.check_connectivity()).ok is True
    r2_meta = await r2.put_object(
        key="private/destination/da-lat/obj1/v1/original.jpg",
        data=payload,
        content_type="image/jpeg",
        sha256=sha,
        metadata={"operation-id": "op-123"},
    )
    assert r2_meta.provider == "r2" and r2_meta.bucket == "adora-system"
    head = await r2.head_object(key="private/destination/da-lat/obj1/v1/original.jpg")
    assert head.byte_size == len(payload)
    # Short-lived presigned URL bounded <= 900s
    signed = await r2.generate_presigned_get_url(
        key="private/destination/da-lat/obj1/v1/original.jpg", expires_in_seconds=99999
    )
    assert "X-Amz-Expires=300" in signed
    # Orphan delete refuses wrong operation-id
    with pytest.raises(MediaStoragePermissionError):
        await r2.delete_object(
            key="private/destination/da-lat/obj1/v1/original.jpg",
            authorized_operation_id="wrong-op",
        )
    assert await r2.delete_object(
        key="private/destination/da-lat/obj1/v1/original.jpg",
        authorized_operation_id="op-123",
    )

    # Error mapping distinction
    fake.fail_with_error = ClientError(
        {"Error": {"Code": "InvalidAccessKeyId"}, "ResponseMetadata": {"HTTPStatusCode": 401}},
        "ListObjectsV2",
    )
    assert (await r2.check_connectivity()).status_code == "authentication_error"
    with pytest.raises(MediaStorageAuthError):
        await r2.get_object(key="private/destination/da-lat/obj1/v1/original.jpg")

    fake.fail_with_error = ClientError(
        {"Error": {"Code": "AccessDenied"}, "ResponseMetadata": {"HTTPStatusCode": 403}},
        "ListObjectsV2",
    )
    assert (await r2.check_connectivity()).status_code == "permission_error"

    fake.fail_with_error = ClientError(
        {"Error": {"Code": "NoSuchBucket"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
        "ListObjectsV2",
    )
    assert (await r2.check_connectivity()).status_code == "not_found"

    fake.fail_with_error = EndpointConnectionError(
        endpoint_url="https://aaaa.r2.cloudflarestorage.com"
    )
    assert (await r2.check_connectivity()).status_code == "network_error"
    with pytest.raises(MediaStorageNetworkError):
        await r2.get_object(key="private/destination/da-lat/obj1/v1/original.jpg")


# ─── C, D, E: Image security, pixel limits, EXIF transpose & stripping, WebP optimization ───


@pytest.mark.asyncio
async def test_c_d_e_image_pipeline_security_exif_strip_and_variants(tmp_path: Path) -> None:
    cfg = Settings(_env_file=None, media_max_upload_mb=1, media_max_image_pixels=2_000_000)

    # C: Reject SVG, HTML, GIF, corrupt PNG
    for bad in (
        b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
        b"<!DOCTYPE html><html><body>x</body></html>",
        b"GIF89a\x01\x00\x01\x00\x00\x00\x00;",
        b"\x89PNG\r\n\x1a\n" + b"corrupt-truncated-bytes",
    ):
        with pytest.raises(MediaValidationError) as exc_info:
            await process_uploaded_image(bad, settings=cfg)
        assert exc_info.value.status_code == 422

    # D: Oversized file (> 1 MB) rejected with 413
    oversized = b"\xff\xd8\xff" + (b"\x00" * (1024 * 1024 + 100))
    with pytest.raises(MediaValidationError) as size_exc:
        await process_uploaded_image(oversized, settings=cfg)
    assert size_exc.value.status_code == 413

    # D: Pixel limit exceeded (2000 x 1500 = 3,000,000 > 2,000,000)
    big_px = _make_jpeg(2000, 1500)
    with pytest.raises(MediaValidationError) as px_exc:
        await process_uploaded_image(big_px, settings=cfg)
    assert px_exc.value.status_code == 422

    # E: EXIF Orientation=6 (rotates 1200x800 -> 800x1200) + GPS stripped + WebP variants
    oriented_gps_jpg = _make_jpeg(1200, 800, exif_orientation=6, with_gps=True)
    bundle = await process_uploaded_image(oriented_gps_jpg, settings=cfg)
    assert bundle.exif_orientation_applied is True
    assert bundle.original_width == 800
    assert bundle.original_height == 1200
    by_kind = {v.variant_kind: v for v in bundle.variants}
    assert set(by_kind) == {"thumbnail", "card", "hero"}
    assert by_kind["thumbnail"].width == 480
    assert by_kind["card"].width == 800  # Not upscaled to 960!
    assert by_kind["hero"].width == 800  # Not upscaled to 1920!
    for v in bundle.variants:
        assert v.mime_type == "image/webp"
        with Image.open(io.BytesIO(v.data)) as out_img:
            assert out_img.format == "WEBP"
            assert len(out_img.getexif()) == 0
            assert "exif" not in out_img.info

    # E: Transparency preserved on RGBA PNG
    rgba_png = _make_rgba_png(600, 400)
    alpha_bundle = await process_uploaded_image(rgba_png, settings=cfg)
    assert alpha_bundle.had_alpha is True
    with Image.open(io.BytesIO(alpha_bundle.variants[0].data)) as out_rgba:
        assert "A" in out_rgba.mode


# ─── Campaign ledger persistence & hard ceilings across restarts ───


def test_r2_live_campaign_ledger_enforces_ceilings_across_restarts(tmp_path: Path) -> None:
    ledger_path = tmp_path / "r2-campaign-ledger.json"
    ledger = R2LiveCampaignLedger(
        ledger_file=ledger_path,
        campaign_id="camp-test-01",
        bucket="adora-system",
    )
    # Scope boundary enforcement
    with pytest.raises(R2CampaignLimitError):
        ledger.ensure_key_in_namespace("published/destination/da-lat/x.webp")

    # 3 source image cap persisted across fresh instance (restart)
    ledger.reserve_source_image(operation_id="op1", asset_id="a1")
    ledger.reserve_source_image(operation_id="op2", asset_id="a2")
    restarted = R2LiveCampaignLedger(
        ledger_file=ledger_path,
        campaign_id="camp-test-01",
        bucket="adora-system",
    )
    restarted.reserve_source_image(operation_id="op3", asset_id="a3")
    with pytest.raises(R2CampaignLimitError, match="source-image ceiling"):
        restarted.reserve_source_image(operation_id="op4", asset_id="a4")

    # Closed campaign rejects new attempts
    restarted.close(reason="completed")
    with pytest.raises(R2CampaignLimitError, match="already closed"):
        restarted.reserve_api_attempt(
            action="put_object",
            key="verification/camp-test-01/private/a.webp",
            upload_bytes=100,
            creates_object=True,
        )


# ─── F through N: Full FastAPI + PostgreSQL integration tests ───


async def _bootstrap_staff(
    db_session: AsyncSession, email: str, password: str, role_code: str
) -> tuple[UUID, str]:
    from app.domain.models.admin_ops import StaffRoleAssignment
    from app.domain.models.identity import User, UserRole
    from app.modules.identity.security import hash_password

    uid = uuid4()
    async with db_session.begin():
        db_session.add(
            User(
                id=uid,
                email=email,
                password_hash=hash_password(password),
                display_name=f"Staff {role_code}",
                status="active",
                email_verified_at=None,
            )
        )
        await db_session.flush()
        db_session.add(UserRole(user_id=uid, role="admin"))
        db_session.add(
            StaffRoleAssignment(
                user_id=uid,
                role_code=role_code,
                reason="V2.1-02 media test fixture",
            )
        )
    return uid, email


async def _login_admin(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/admin/auth/login",
        json={"email": email, "password": password, "client_type": "api"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_f_to_n_end_to_end_media_lifecycle_rbac_concurrency_and_legacy(
    api_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    media_root = tmp_path / "ext-media"
    media_root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("ADORA_ADMIN_MEDIA_DIR", str(media_root))
    monkeypatch.setenv("MEDIA_STORAGE_PROVIDER", "local")
    monkeypatch.setenv("R2_ENABLED", "false")
    get_settings.cache_clear()

    marker = uuid4().hex[:8]
    pw = "AdoraMediaTest!2026"
    _, mgr_email = await _bootstrap_staff(
        db_session, f"mgr-{marker}@adora-media.dev", pw, "operations_manager"
    )
    _, ed_email = await _bootstrap_staff(
        db_session, f"ed-{marker}@adora-media.dev", pw, "content_editor"
    )
    _, sup_email = await _bootstrap_staff(
        db_session, f"sup-{marker}@adora-media.dev", pw, "customer_support"
    )

    client = api_client
    if True:
        mgr_h = await _login_admin(client, mgr_email, pw)
        ed_h = await _login_admin(client, ed_email, pw)
        sup_h = await _login_admin(client, sup_email, pw)

        # N: Customer Support denied media endpoints (403)
        assert (await client.get("/api/v1/admin/media", headers=sup_h)).status_code == 403

        # N: Storage status never leaks secrets
        st_resp = await client.get("/api/v1/admin/media/status", headers=mgr_h)
        assert st_resp.status_code == 200
        st_text = st_resp.text
        assert "r2_access_key_id" not in st_text and "r2_secret_access_key" not in st_text
        assert st_resp.json()["active_provider"] == "local"

        # F: Multi-upload batch with partial failure (2 valid + 1 invalid SVG)
        img1 = _make_jpeg(1400, 900, color=(20, 80, 60))
        img2 = _make_rgba_png(800, 600)
        batch_resp = await client.post(
            "/api/v1/admin/media/upload-batch",
            headers=ed_h,
            files=[
                ("files", ("pine-1.jpg", img1, "image/jpeg")),
                ("files", ("bad.svg", b"<svg></svg>", "image/svg+xml")),
                ("files", ("lake-2.png", img2, "image/png")),
            ],
            data={
                "target_slug": "ha-noi",
                "entity_type": "destination",
                "entity_id": "ha-noi",
                "category": "hero",
                "alt_text": "Không gian di sản Hà Nội",
                "caption": "Ảnh biên tập Hà Nội",
                "source_creator": "ADORA Studio",
                "license_code": "CC-BY-4.0",
                "attribution_text": "Ảnh tư liệu ADORA · CC-BY-4.0",
                "allowed_scope": "customer_presentation",
                "first_is_representative": "true",
            },
        )
        assert batch_resp.status_code == 201, batch_resp.text
        batch = batch_resp.json()
        assert batch["uploaded_count"] == 2
        assert batch["failed_count"] == 1
        assert batch["partial_failure"] is True
        asset = batch["uploaded"][0]
        asset_id = asset["id"]
        assert asset["status"] == "draft"
        assert asset["storage_provider"] == "local"
        assert set(asset["variants"].keys()) == {"thumbnail", "card", "hero"}

        # I: Draft asset is private to customer (404), accessible to admin preview (200)
        assert (
            await client.get(f"/api/v1/concierge/media/{asset_id}?variant=card")
        ).status_code == 404
        prev = await client.get(
            f"/api/v1/admin/media/{asset_id}/preview?variant=card", headers=ed_h
        )
        assert prev.status_code == 200
        assert prev.headers["content-type"] == "image/webp"

        # N: Content Editor can submit draft, CANNOT approve/publish (403)
        sub = await client.post(
            f"/api/v1/admin/media/{asset_id}/transition",
            headers=ed_h,
            json={"action": "submit", "expected_revision_no": asset["revision_no"]},
        )
        assert sub.status_code == 200 and sub.json()["status"] == "in_review"
        rev_after_sub = sub.json()["revision_no"]

        forbid_pub = await client.post(
            f"/api/v1/admin/media/{asset_id}/transition",
            headers=ed_h,
            json={"action": "publish", "expected_revision_no": rev_after_sub},
        )
        assert forbid_pub.status_code == 403

        # K: Stale revision rejected with 409 Conflict
        stale_patch = await client.patch(
            f"/api/v1/admin/media/{asset_id}",
            headers=mgr_h,
            json={"expected_revision_no": 1, "caption": "Stale overwrite attempt"},
        )
        assert stale_patch.status_code == 409

        # N: Unlicensed asset cannot be published (422)
        unlic = await client.post(
            "/api/v1/admin/media/upload",
            headers=mgr_h,
            files={"file": ("unlic.jpg", img1, "image/jpeg")},
            data={
                "target_slug": "ha-noi",
                "entity_type": "destination",
                "entity_id": "ha-noi",
                "alt_text": "Ảnh chưa rõ bản quyền",
                "caption": "Chưa xác minh bản quyền",
                "source_creator": "Unknown",
                "license_code": "unknown",
                "attribution_text": "Chưa rõ",
                "allowed_scope": "customer_presentation",
            },
        )
        assert unlic.status_code == 201
        unlic_id = unlic.json()["id"]
        await client.post(
            f"/api/v1/admin/media/{unlic_id}/transition",
            headers=mgr_h,
            json={"action": "submit"},
        )
        block_unlic = await client.post(
            f"/api/v1/admin/media/{unlic_id}/transition",
            headers=mgr_h,
            json={"action": "publish"},
        )
        assert block_unlic.status_code == 422

        # Approve & Publish asset #1
        app_resp = await client.post(
            f"/api/v1/admin/media/{asset_id}/transition",
            headers=mgr_h,
            json={"action": "approve", "expected_revision_no": rev_after_sub},
        )
        assert app_resp.status_code == 200
        pub_resp = await client.post(
            f"/api/v1/admin/media/{asset_id}/transition",
            headers=mgr_h,
            json={"action": "publish", "expected_revision_no": app_resp.json()["revision_no"]},
        )
        assert pub_resp.status_code == 200
        pub_rev = pub_resp.json()["revision_no"]

        # I & J: Customer retrieves optimized WebP variants + cross-worker watermark sync
        for vk in ("thumbnail", "card", "hero"):
            c_media = await client.get(f"/api/v1/concierge/media/{asset_id}?variant={vk}&v=1")
            assert c_media.status_code == 200
            assert c_media.headers["content-type"] == "image/webp"
            assert "no-store" in c_media.headers["cache-control"]
            assert c_media.headers["x-adora-media-variant"] == vk

        # Cross-worker consistency: simulate second worker reading DB watermark independently
        invalidate_runtime_overlay_cache()
        worker2_overlay = await load_published_runtime_overlay(db_session)
        assert any(m["id"] == asset_id for m in worker2_overlay.media_by_slug.get("ha-noi", []))

        # K: Replace image -> v2 immutable keys, stale revision rejected (409), history preserved
        img_v2 = _make_jpeg(1600, 1000, color=(150, 90, 40))
        stale_rep = await client.post(
            f"/api/v1/admin/media/{asset_id}/replace",
            headers=mgr_h,
            files={"file": ("hanoi-v2.jpg", img_v2, "image/jpeg")},
            data={"expected_revision_no": "1"},
        )
        assert stale_rep.status_code == 409

        rep_resp = await client.post(
            f"/api/v1/admin/media/{asset_id}/replace",
            headers=mgr_h,
            files={"file": ("hanoi-v2.jpg", img_v2, "image/jpeg")},
            data={"expected_revision_no": str(pub_rev), "notes": "Cập nhật ánh sáng buổi chiều"},
        )
        assert rep_resp.status_code == 200, rep_resp.text
        rep_data = rep_resp.json()
        assert rep_data["version_no"] == 2
        assert rep_data["revision_no"] == pub_rev + 1
        assert rep_data["sha256"] != asset["sha256"]

        # Verify v2 variant bytes differ from v1 and revision history recorded
        v2_fetch = await client.get(f"/api/v1/concierge/media/{asset_id}?variant=hero&v=2")
        assert v2_fetch.status_code == 200
        assert v2_fetch.headers["x-adora-media-version"] == "2"

        revs = await client.get(f"/api/v1/admin/media/{asset_id}/revisions", headers=mgr_h)
        assert revs.status_code == 200
        event_types = [r["event_type"] for r in revs.json()["items"]]
        assert {"uploaded", "submitted", "approved", "published", "replaced"}.issubset(
            set(event_types)
        )

        # I & J: Withdraw denies customer retrieval immediately across workers
        wd_resp = await client.post(
            f"/api/v1/admin/media/{asset_id}/transition",
            headers=mgr_h,
            json={
                "action": "withdraw",
                "review_notes": "Thu hồi kiểm thử vòng đời",
                "expected_revision_no": rep_data["revision_no"],
            },
        )
        assert wd_resp.status_code == 200 and wd_resp.json()["status"] == "withdrawn"
        assert (
            await client.get(f"/api/v1/concierge/media/{asset_id}?variant=hero&v=2")
        ).status_code == 404
        worker2_after = await load_published_runtime_overlay(db_session)
        assert all(m["id"] != asset_id for m in worker2_after.media_by_slug.get("ha-noi", []))

        # M: Legacy pre-V2.1-02 local flat asset (zero variant rows) remains compatible
        legacy_bytes = _make_jpeg(640, 480, color=(50, 70, 90))
        legacy_id = uuid4()
        legacy_name = f"{legacy_id.hex}.jpg"
        (media_root / legacy_name).write_bytes(legacy_bytes)
        async with db_session.begin():
            uploader = await db_session.scalar(
                select(CmsMediaAsset.uploaded_by).where(CmsMediaAsset.id == UUID(asset_id))
            )
            assert uploader is not None
            db_session.add(
                CmsMediaAsset(
                    id=legacy_id,
                    target_slug="da-lat",
                    storage_rel_path=legacy_name,
                    storage_provider="local",
                    storage_key=legacy_name,
                    entity_type="destination",
                    entity_id="da-lat",
                    mime_type="image/jpeg",
                    byte_size=len(legacy_bytes),
                    sha256=hashlib.sha256(legacy_bytes).hexdigest(),
                    alt_text="Legacy Da Lat photo",
                    caption="Legacy local photo",
                    source_creator="ADORA Legacy",
                    license_code="CC-BY-4.0",
                    attribution_text="ADORA Legacy",
                    allowed_scope="customer_presentation",
                    status="published",
                    uploaded_by=uploader,
                )
            )
        legacy_resp = await client.get(f"/api/v1/concierge/media/{legacy_id}?variant=card")
        assert legacy_resp.status_code == 200
        assert legacy_resp.content == legacy_bytes
        assert legacy_resp.headers["x-adora-media-variant"] == "legacy"

    # G & L: Mid-upload storage timeout triggers compensating orphan cleanup & leaves zero DB rows
    fake_fail = _FakeS3Client()
    fake_fail.fail_put_on_call = 3  # Fails on 2nd variant after original + 1st variant uploaded
    r2_cfg = _r2_settings(tmp_path)
    failing_r2 = CloudflareR2MediaStorage(settings=r2_cfg, client=fake_fail)

    from app.domain.models.identity import User
    from app.modules.admin.dependencies import AdminPrincipal
    from app.modules.concierge.editorial_catalog import get_cached_knowledge
    from app.modules.identity.security import decode_access_token
    from app.modules.media.service import UploadInput, upload_media_asset

    async with db_session.begin():
        mgr_user = await db_session.scalar(select(User).where(User.email == mgr_email))
        assert mgr_user is not None
        principal = AdminPrincipal(
            user=mgr_user,
            admin_roles=("operations_manager",),
            permissions=frozenset({"media.manage", "knowledge.publish"}),
            claims=decode_access_token(mgr_h["Authorization"].split(" ", 1)[1], get_settings()),
        )

    with pytest.raises(Exception) as err_box:
        await upload_media_asset(
            db_session,
            get_cached_knowledge(),
            principal,
            UploadInput(
                raw_bytes=_make_jpeg(900, 600),
                filename="timeout-test.jpg",
                target_slug="da-lat",
                entity_type="destination",
                entity_id="da-lat",
                category="gallery",
                alt_text="Timeout cleanup test",
                caption="Timeout cleanup test caption",
                source_creator="ADORA",
                license_code="CC-BY-4.0",
                attribution_text="ADORA",
            ),
            backend=failing_r2,
            settings=r2_cfg,
        )
    assert getattr(err_box.value, "status_code", None) == 503
    # Every newly uploaded object from the failed operation was cleaned up!
    assert fake_fail.objects == {}
    async with db_session.begin():
        orphan_rows = (
            await db_session.scalars(
                select(CmsMediaAsset).where(CmsMediaAsset.caption == "Timeout cleanup test caption")
            )
        ).all()
        assert orphan_rows == []
        # Verify revisions & variants tables stay consistent
        rev_count = len((await db_session.scalars(select(CmsMediaRevision))).all())
        var_count = len((await db_session.scalars(select(CmsMediaVariant))).all())
        assert rev_count >= 5 and var_count >= 6


@pytest.mark.asyncio
async def test_every_published_photo_reaches_customers_past_the_old_row_limit(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    """The nationwide catalogue has over 500 photos; a fixed cut-off hid whole regions."""
    marker = uuid4().hex[:8]
    password = "AdoraMediaTest!2026"
    uid, email = await _bootstrap_staff(
        db_session, f"many-{marker}@adora-media.dev", password, "operations_manager"
    )
    count = 620
    async with db_session.begin():
        db_session.add_all(
            CmsMediaAsset(
                target_slug=f"many-{marker}-{n}",
                entity_type="activity",
                entity_id=f"many-{marker}-{n}",
                storage_rel_path=f"many/{marker}/{n}.jpg",
                mime_type="image/jpeg",
                byte_size=1000,
                sha256=hashlib.sha256(f"{marker}{n}".encode()).hexdigest(),
                alt_text="Ảnh kiểm thử",
                caption="Ảnh kiểm thử",
                source_creator="Kiểm thử",
                license_code="CC0",
                attribution_text="Kiểm thử",
                allowed_scope="customer_presentation",
                status="published",
                uploaded_by=uid,
            )
            for n in range(count)
        )
    try:
        overlay = await load_published_runtime_overlay(db_session, force_refresh=True)
        shown = [key for key in overlay.media_by_activity if key.startswith(f"many-{marker}-")]
        assert len(shown) == count

        headers = await _login_admin(api_client, email, password)
        listed = await api_client.get(
            "/api/v1/admin/media", headers=headers, params={"q": f"many-{marker}"}
        )
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] == count
        assert len(listed.json()["items"]) == 200
    finally:
        async with db_session.begin():
            await db_session.execute(
                delete(CmsMediaAsset).where(CmsMediaAsset.target_slug.like(f"many-{marker}-%"))
            )
        invalidate_runtime_overlay_cache()
