"""ADORA V2.1-02C Media Engineering Closure Tests (100% Offline: Local Storage + Fault Injection).

Covers:
- M-02: R2 campaign ledger accounting separation (reserved vs confirmed vs failed_before_send vs
  ambiguous vs verified_absent), fault-injection tests (ConnectionClosedError, ReadTimeoutError,
  EndpointConnectionError, ClientError 403/500), legacy v1 reconciliation safety, prevention of
  misleading all_cleaned_verified_absent=True, single-authorization duplicate-campaign rejection,
  and boto3 single-attempt retry verification (retries.max_attempts == 1).
- M-03: Full 6-entity association matrix (destination [national discovery + pilot cluster],
  activity, transport_flight, transport_coach, transport_local, accommodation_area) with distinct
  synthetic images, all 10 lifecycle/isolation/variant/replacement/withdrawal/rejection checks,
  concurrent replacement conflict (409), stale revision rejection (409), cross-worker overlay
  watermark consistency, partial multi-upload batch failure, storage failure orphan cleanup, and
  DB rollback orphan cleanup.
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from botocore.exceptions import (
    ClientError,
    ConnectionClosedError,
    EndpointConnectionError,
    ReadTimeoutError,
)
from httpx import AsyncClient
from PIL import Image
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domain.models.admin_ops import CmsMediaAsset, CmsMediaVariant
from app.modules.admin import runtime_catalog
from app.modules.media.campaign_ledger import (
    R2CampaignLimitError,
    R2LiveCampaignLedger,
    compute_cleanup_summary,
)
from app.modules.media.storage import (
    CloudflareR2MediaStorage,
    LocalFilesystemMediaStorage,
    MediaStorageNetworkError,
    MediaStorageNotFoundError,
    MediaStoragePermissionError,
)


def _make_distinct_jpeg(
    width: int,
    height: int,
    color: tuple[int, int, int],
    accent: tuple[int, int, int],
) -> bytes:
    """Create a deterministic, visually distinct synthetic JPEG with unique SHA-256."""
    img = Image.new("RGB", (width, height), color)
    for x in range(width // 4, (3 * width) // 4, 8):
        for y in range(height // 4, (3 * height) // 4, 8):
            img.putpixel((x, y), accent)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


class _FaultInjectingS3Client:
    """Offline botocore-compatible S3 stub for M-02 fault-injection tests."""

    def __init__(self) -> None:
        self.objects: dict[str, dict[str, Any]] = {}
        self.put_outcomes: list[Exception | str] = []
        self.head_outcomes: dict[str, Exception | bool] = {}

    def put_object(
        self,
        *,
        Bucket: str,
        Key: str,
        Body: bytes,
        ContentType: str,
        Metadata: dict[str, str],
    ) -> dict[str, Any]:
        if self.put_outcomes:
            action = self.put_outcomes.pop(0)
            if isinstance(action, Exception):
                raise action
        etag = hashlib.md5(Body).hexdigest()
        self.objects[f"{Bucket}/{Key}"] = {
            "Body": Body,
            "ContentType": ContentType,
            "Metadata": dict(Metadata),
            "ETag": f'"{etag}"',
            "ContentLength": len(Body),
        }
        return {"ETag": f'"{etag}"', "ResponseMetadata": {"HTTPStatusCode": 200}}

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        if Key in self.head_outcomes:
            outcome = self.head_outcomes[Key]
            if isinstance(outcome, Exception):
                raise outcome
        item = self.objects.get(f"{Bucket}/{Key}")
        if item is None:
            raise ClientError(
                {"Error": {"Code": "404"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
                "HeadObject",
            )
        return {
            "ContentLength": item["ContentLength"],
            "ContentType": item["ContentType"],
            "ETag": item["ETag"],
            "Metadata": item["Metadata"],
            "ResponseMetadata": {"HTTPStatusCode": 200},
        }

    def delete_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        self.objects.pop(f"{Bucket}/{Key}", None)
        return {"ResponseMetadata": {"HTTPStatusCode": 204}}


# ─────────────────────────────────────────────────────────────────────────────
# M-02: Offline Fault Injection, Reconciliation Truthfulness & Single Auth
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_m02_fault_injection_separates_ambiguous_vs_failed_before_send_and_honest_verdict(
    tmp_path: Path,
) -> None:
    ledger_path = tmp_path / "m02-fault-ledger.json"
    campaign_id = "m02-offline-fault-01"
    cfg = Settings(
        _env_file=None,
        media_storage_provider="r2",
        r2_enabled=True,
        r2_account_id="0" * 32,
        r2_access_key_id=SecretStr("offline-test-key"),
        r2_secret_access_key=SecretStr("offline-test-secret"),
        r2_bucket_name="adora-system",
        r2_endpoint_url="https://00000000000000000000000000000000.r2.cloudflarestorage.com",
        r2_live_test_enabled=True,
        r2_live_campaign_id=campaign_id,
        r2_live_campaign_ledger_file=ledger_path,
    )
    ledger = R2LiveCampaignLedger(
        ledger_file=ledger_path,
        campaign_id=campaign_id,
        bucket="adora-system",
    )

    # Zero-writes ledger must NEVER report all_cleaned_verified_absent=True (fixes all([])==True)
    empty_summary = ledger.cleanup_summary()
    assert empty_summary["cleanup_verdict"] == "NO_WRITES_ATTEMPTED"
    assert empty_summary["all_cleaned_verified_absent"] is False
    assert empty_summary["unresolved_count"] == 0

    fake = _FaultInjectingS3Client()
    fake.put_outcomes = [
        ConnectionClosedError(endpoint_url="https://fake.r2.cloudflarestorage.com"),
        ReadTimeoutError(endpoint_url="https://fake.r2.cloudflarestorage.com"),
        EndpointConnectionError(endpoint_url="https://fake.r2.cloudflarestorage.com"),
        ClientError(
            {"Error": {"Code": "AccessDenied"}, "ResponseMetadata": {"HTTPStatusCode": 403}},
            "PutObject",
        ),
        "ok",
    ]
    r2 = CloudflareR2MediaStorage(settings=cfg, client=fake, campaign_ledger=ledger)
    payload = _make_distinct_jpeg(400, 300, (12, 60, 48), (220, 180, 90))
    sha = hashlib.sha256(payload).hexdigest()

    key_closed = f"verification/{campaign_id}/private/destination/ha-noi/obj1/v1/original.jpg"
    key_timeout = f"verification/{campaign_id}/private/destination/ha-noi/obj2/v1/original.jpg"
    key_endpoint = f"verification/{campaign_id}/private/destination/ha-noi/obj3/v1/original.jpg"
    key_denied = f"verification/{campaign_id}/private/destination/ha-noi/obj4/v1/original.jpg"
    key_ok = f"verification/{campaign_id}/private/destination/ha-noi/obj5/v1/original.jpg"

    for k in (key_closed, key_timeout, key_endpoint):
        with pytest.raises(MediaStorageNetworkError):
            await r2.put_object(key=k, data=payload, content_type="image/jpeg", sha256=sha)

    with pytest.raises(MediaStoragePermissionError):
        await r2.put_object(key=key_denied, data=payload, content_type="image/jpeg", sha256=sha)

    meta = await r2.put_object(
        key=key_ok,
        data=payload,
        content_type="image/jpeg",
        sha256=sha,
        metadata={"operation-id": "op-ok"},
    )
    assert meta.key == key_ok

    snap = ledger.snapshot()
    # Strict separation: 5 reserved, ONLY 1 confirmed, 3 ambiguous, 1 failed_before_transmission
    assert snap["objects_reserved_count"] == 5
    assert snap["objects_confirmed_created_count"] == 1
    assert snap["objects_created_count"] == 1
    assert snap["objects_ambiguous_count"] == 3
    assert snap["objects_failed_before_send_count"] == 1
    assert snap["bytes_reserved"] == 5 * len(payload)
    assert snap["bytes_confirmed_uploaded"] == len(payload)
    assert snap["bytes_uploaded"] == len(payload)

    summary = ledger.cleanup_summary()
    assert summary["cleanup_verdict"] == "RECONCILIATION_REQUIRED"
    assert summary["all_cleaned_verified_absent"] is False
    assert summary["unresolved_count"] == 4  # 1 confirmed + 3 ambiguous (403 rejected is excluded)
    assert set(summary["unresolved_keys"]) == {key_closed, key_timeout, key_endpoint, key_ok}
    assert key_denied not in summary["unresolved_keys"]

    # Reconciling ambiguous keys via HeadObject(404) + deleting confirmed key transitions to CLEAN
    for k in (key_closed, key_timeout, key_endpoint):
        with pytest.raises(MediaStorageNotFoundError):
            await r2.head_object(key=k)

    # Still unresolved until confirmed key_ok is deleted and verified absent
    mid_summary = ledger.cleanup_summary()
    assert mid_summary["cleanup_verdict"] == "RECONCILIATION_REQUIRED"
    assert mid_summary["unresolved_keys"] == [key_ok]

    await r2.delete_object(key=key_ok)
    with pytest.raises(MediaStorageNotFoundError):
        await r2.head_object(key=key_ok)
    ledger.record_deleted_object(key=key_ok, verified_absent=True)

    final_summary = ledger.cleanup_summary()
    assert final_summary["cleanup_verdict"] == "VERIFIED_CLEAN"
    assert final_summary["all_cleaned_verified_absent"] is True
    assert final_summary["unresolved_count"] == 0

    # Legacy v1 Campaign 1 shape: 2 put_object attempts in operations, empty created_objects
    legacy_v1_like = {
        "schema_version": "adora-r2-live-campaign-ledger-v1",
        "campaign_id": "legacy-camp-1",
        "objects_created_count": 2,
        "created_objects": {},
        "operations": [
            {"seq": 1, "action": "list_objects_v2_preflight", "key": None},
            {
                "seq": 2,
                "action": "put_object",
                "key": "verification/legacy-camp-1/private/destination/ha-noi/a/v1/original.jpg",
            },
            {
                "seq": 3,
                "action": "put_object",
                "key": "verification/legacy-camp-1/private/destination/ha-noi/b/v1/original.jpg",
            },
        ],
    }
    legacy_summary = compute_cleanup_summary(legacy_v1_like)
    assert legacy_summary["cleanup_verdict"] == "RECONCILIATION_REQUIRED"
    assert legacy_summary["all_cleaned_verified_absent"] is False
    assert legacy_summary["unresolved_count"] == 2
    assert len(legacy_summary["unresolved_ambiguous_keys"]) == 2


def test_m02_single_authorization_blocks_duplicate_campaign_and_verifies_single_attempt_config(
    tmp_path: Path,
) -> None:
    registry_path = tmp_path / "r2-campaign-registry.json"
    ledger_a = R2LiveCampaignLedger(
        ledger_file=tmp_path / "camp-a-ledger.json",
        campaign_id="camp-a",
        bucket="adora-system",
        authorization_id="auth-single-campaign-20261206",
        registry_file=registry_path,
    )
    ledger_a.reserve_source_image(operation_id="op1", asset_id="a1", source_sha256="sha-img-1")

    # Resuming the same campaign under the same authorization is allowed
    resumed_a = R2LiveCampaignLedger(
        ledger_file=tmp_path / "camp-a-ledger.json",
        campaign_id="camp-a",
        bucket="adora-system",
        authorization_id="auth-single-campaign-20261206",
        registry_file=registry_path,
    )
    assert resumed_a.snapshot()["distinct_source_sha256s"] == ["sha-img-1"]

    # Opening a SECOND campaign under the SAME authorization is strictly blocked
    with pytest.raises(R2CampaignLimitError, match="already bound to campaign 'camp-a'"):
        R2LiveCampaignLedger(
            ledger_file=tmp_path / "camp-b-ledger.json",
            campaign_id="camp-b",
            bucket="adora-system",
            authorization_id="auth-single-campaign-20261206",
            registry_file=registry_path,
        )

    # Verify boto3 client enforces single-attempt retry config (zero silent SDK retries)
    cfg = Settings(
        _env_file=None,
        media_storage_provider="r2",
        r2_enabled=True,
        r2_account_id="0" * 32,
        r2_access_key_id=SecretStr("offline-test-key"),
        r2_secret_access_key=SecretStr("offline-test-secret"),
        r2_bucket_name="adora-system",
        r2_endpoint_url="https://00000000000000000000000000000000.r2.cloudflarestorage.com",
    )
    real_cfg_storage = CloudflareR2MediaStorage(settings=cfg)
    client_cfg = real_cfg_storage._client._client_config
    assert client_cfg.retries == {"total_max_attempts": 1, "mode": "standard"}


# ─────────────────────────────────────────────────────────────────────────────
# M-03: Full 6-Entity Association Matrix + Edge/Concurrency/Orphan Verification
# ─────────────────────────────────────────────────────────────────────────────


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
                display_name=f"M03 Staff {role_code}",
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
                reason="V2.1-02C M-03 local verification",
            )
        )
    return uid, email


async def _login_admin(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/admin/auth/login",
        json={"email": email, "password": password, "client_type": "api"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _upload_and_publish(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    filename: str,
    image_bytes: bytes,
    target_slug: str,
    entity_type: str,
    entity_id: str,
    category: str,
    alt_text: str,
) -> dict[str, Any]:
    up = await client.post(
        "/api/v1/admin/media/upload",
        headers=headers,
        files={"file": (filename, image_bytes, "image/jpeg")},
        data={
            "target_slug": target_slug,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "category": category,
            "alt_text": alt_text,
            "caption": f"Caption for {alt_text}",
            "source_creator": "ADORA Synthetic M03 Suite",
            "license_code": "CC-BY-4.0",
            "attribution_text": f"ADORA M03 · {entity_type} · CC-BY-4.0",
            "allowed_scope": "customer_presentation",
            "is_representative": "true",
        },
    )
    assert up.status_code == 201, f"upload failed for {entity_type}/{entity_id}: {up.text}"
    asset = up.json()

    # Check 2 & 3: Draft admin preview returns 200 WebP; unauthenticated customer gets 404
    prev = await client.get(
        f"/api/v1/admin/media/{asset['id']}/preview?variant=card", headers=headers
    )
    assert prev.status_code == 200
    assert prev.headers["content-type"] == "image/webp"
    assert (
        await client.get(f"/api/v1/concierge/media/{asset['id']}?variant=card")
    ).status_code == 404

    # Check 4: Submit -> Approve -> Publish
    rev = asset["revision_no"]
    for action in ("submit", "approve", "publish"):
        tr = await client.post(
            f"/api/v1/admin/media/{asset['id']}/transition",
            headers=headers,
            json={"action": action, "expected_revision_no": rev},
        )
        assert tr.status_code == 200, f"transition {action} failed: {tr.text}"
        asset = tr.json()
        rev = asset["revision_no"]
    assert asset["status"] == "published"
    return asset


@pytest.mark.asyncio
async def test_m03_full_six_entity_association_matrix_lifecycle_and_isolation(
    api_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    media_root = tmp_path / "m03-local-media"
    media_root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("ADORA_ADMIN_MEDIA_DIR", str(media_root))
    monkeypatch.setenv("MEDIA_STORAGE_PROVIDER", "local")
    monkeypatch.setenv("R2_ENABLED", "false")
    monkeypatch.setenv("R2_LIVE_TEST_ENABLED", "false")
    get_settings.cache_clear()
    runtime_catalog.invalidate_runtime_overlay_cache()

    marker = uuid4().hex[:8]
    pw = "AdoraM03Closure!2026"
    _, mgr_email = await _bootstrap_staff(
        db_session, f"m03-mgr-{marker}@adora-media.dev", pw, "operations_manager"
    )
    mgr_h = await _login_admin(api_client, mgr_email, pw)

    # Discover a real Ha Noi representative activity and a real national discovery-only entry
    hanoi_before = (await api_client.get("/api/v1/concierge/destinations/ha-noi")).json()
    first_activity_id = hanoi_before["representative_activities"][0]["id"]
    catalog_resp = (await api_client.get("/api/v1/concierge/destinations")).json()
    discovery_only = next(
        e for e in catalog_resp["entries"] if not e["planning_eligible"]
    )
    discovery_slug = discovery_only["slug"]

    # 7 distinct synthetic images covering all 6 entity types (destination: national + cluster)
    entity_specs = [
        (
            "destination_cluster",
            "destination",
            "ha-noi",
            "ha-noi",
            "hero",
            _make_distinct_jpeg(1600, 1000, (24, 72, 60), (210, 175, 100)),
            _make_distinct_jpeg(1600, 1000, (36, 94, 78), (240, 210, 120)),
        ),
        (
            "destination_national",
            "destination",
            discovery_slug,
            discovery_slug,
            "hero",
            _make_distinct_jpeg(1600, 1000, (44, 62, 92), (180, 200, 240)),
            _make_distinct_jpeg(1600, 1000, (54, 78, 118), (200, 225, 250)),
        ),
        (
            "activity",
            "activity",
            first_activity_id,
            "ha-noi",
            "activity",
            _make_distinct_jpeg(1400, 900, (92, 54, 38), (235, 195, 130)),
            _make_distinct_jpeg(1400, 900, (118, 70, 48), (250, 220, 160)),
        ),
        (
            "transport_flight",
            "transport_flight",
            "mode:flight",
            "transport-flight",
            "transport",
            _make_distinct_jpeg(1400, 900, (28, 52, 98), (225, 235, 250)),
            _make_distinct_jpeg(1400, 900, (38, 70, 128), (240, 245, 255)),
        ),
        (
            "transport_coach",
            "transport_coach",
            "mode:coach",
            "transport-coach",
            "transport",
            _make_distinct_jpeg(1400, 900, (74, 88, 36), (220, 232, 165)),
            _make_distinct_jpeg(1400, 900, (92, 110, 46), (240, 245, 190)),
        ),
        (
            "transport_local",
            "transport_local",
            "mode:local",
            "transport-local",
            "transport",
            _make_distinct_jpeg(1400, 900, (86, 44, 78), (235, 190, 225)),
            _make_distinct_jpeg(1400, 900, (110, 58, 98), (250, 215, 242)),
        ),
        (
            "accommodation_area",
            "accommodation_area",
            "cluster:hanoi",
            "ha-noi",
            "accommodation",
            _make_distinct_jpeg(1400, 900, (96, 78, 52), (245, 232, 200)),
            _make_distinct_jpeg(1400, 900, (120, 98, 66), (255, 245, 220)),
        ),
    ]

    # Verify all v1 images have distinct SHA-256 hashes
    v1_hashes = {hashlib.sha256(spec[5]).hexdigest() for spec in entity_specs}
    assert len(v1_hashes) == len(entity_specs)

    published: dict[str, dict[str, Any]] = {}
    for label, etype, eid, tslug, cat, v1_bytes, _ in entity_specs:
        asset = await _upload_and_publish(
            api_client,
            mgr_h,
            filename=f"{label}-v1.jpg",
            image_bytes=v1_bytes,
            target_slug=tslug,
            entity_type=etype,
            entity_id=eid,
            category=cat,
            alt_text=f"Ảnh M03 {label}",
        )
        assert asset["storage_provider"] == "local"
        async with db_session.begin():
            db_asset = await db_session.get(CmsMediaAsset, UUID(asset["id"]))
        assert db_asset is not None and db_asset.storage_key is not None
        assert (media_root / db_asset.storage_key).is_file()
        published[label] = asset

    # Check 5 & 6: Customer resolution + variant selection (thumbnail/card/hero) for EVERY entity
    hanoi_detail = (await api_client.get("/api/v1/concierge/destinations/ha-noi")).json()
    nat_detail = (
        await api_client.get(f"/api/v1/concierge/destinations/{discovery_slug}")
    ).json()

    # 1. destination (pilot cluster)
    assert hanoi_detail["governed_media"][0]["id"] == published["destination_cluster"]["id"]
    assert "variant=hero&v=1" in hanoi_detail["hero_image"]
    # 2. destination (national discovery)
    assert nat_detail["governed_media"][0]["id"] == published["destination_national"]["id"]
    assert "variant=hero&v=1" in nat_detail["hero_image"]
    # 3. activity
    act_item = next(
        a for a in hanoi_detail["representative_activities"] if a["id"] == first_activity_id
    )
    assert act_item["media"]["id"] == published["activity"]["id"]
    # 4 & 5. transport_flight (SGN->ha-noi) & transport_coach (SGN->da-lat has both flight+coach)
    sgn_hanoi_opts = next(
        g["options"] for g in hanoi_detail["transport_previews"] if g["origin"] == "SGN"
    )
    flight_opt = next(o for o in sgn_hanoi_opts if o["mode"] == "flight")
    dalat_for_coach = (await api_client.get("/api/v1/concierge/destinations/da-lat")).json()
    sgn_dalat_opts = next(
        g["options"] for g in dalat_for_coach["transport_previews"] if g["origin"] == "SGN"
    )
    coach_opt = next(o for o in sgn_dalat_opts if o["mode"] == "coach")
    assert flight_opt["illustrative_media"]["id"] == published["transport_flight"]["id"]
    assert coach_opt["illustrative_media"]["id"] == published["transport_coach"]["id"]
    # 6. transport_local (M-03 contract closure!)
    assert hanoi_detail["local_transfer_media"] is not None
    assert hanoi_detail["local_transfer_media"]["id"] == published["transport_local"]["id"]
    # 7. accommodation_area
    assert hanoi_detail["accommodation_media"][0]["id"] == published["accommodation_area"]["id"]

    # Check 6: All 3 variants (thumbnail <= 480, card <= 960, hero <= 1920) return 200 image/webp
    max_widths = {"thumbnail": 480, "card": 960, "hero": 1920}
    for label, asset in published.items():
        for vkind, max_w in max_widths.items():
            resp = await api_client.get(
                f"/api/v1/concierge/media/{asset['id']}?variant={vkind}&v=1"
            )
            assert resp.status_code == 200, f"{label}/{vkind} failed"
            assert resp.headers["content-type"] == "image/webp"
            with Image.open(io.BytesIO(resp.content)) as im:
                assert im.format == "WEBP"
                assert im.width <= max_w

    # Check 9: Zero cross-entity leakage!
    dalat_detail = (await api_client.get("/api/v1/concierge/destinations/da-lat")).json()
    danang_detail = (await api_client.get("/api/v1/concierge/destinations/da-nang-hoi-an")).json()
    hanoi_ids = {
        published["destination_cluster"]["id"],
        published["destination_national"]["id"],
        published["activity"]["id"],
        published["accommodation_area"]["id"],
    }
    for other_detail in (dalat_detail, danang_detail):
        other_dest_ids = {m["id"] for m in other_detail.get("governed_media") or []}
        other_act_ids = {
            a["media"]["id"]
            for a in other_detail.get("representative_activities") or []
            if a.get("media")
        }
        other_acc_ids = {m["id"] for m in other_detail.get("accommodation_media") or []}
        assert not (other_dest_ids & hanoi_ids)
        assert not (other_act_ids & hanoi_ids)
        assert not (other_acc_ids & hanoi_ids)
    assert flight_opt["illustrative_media"]["id"] != coach_opt["illustrative_media"]["id"]
    assert flight_opt["illustrative_media"]["id"] != hanoi_detail["local_transfer_media"]["id"]
    assert coach_opt["illustrative_media"]["id"] != hanoi_detail["local_transfer_media"]["id"]

    # Check 7: Representative replacement across all 7 entities (v1 -> v2) updates customer URLs
    for label, _, _, _, _, _, v2_bytes in entity_specs:
        asset = published[label]
        v1_card = (
            await api_client.get(f"/api/v1/concierge/media/{asset['id']}?variant=card&v=1")
        ).content
        rep = await api_client.post(
            f"/api/v1/admin/media/{asset['id']}/replace",
            headers=mgr_h,
            files={"file": (f"{label}-v2.jpg", v2_bytes, "image/jpeg")},
            data={
                "expected_revision_no": str(asset["revision_no"]),
                "notes": f"M03 v2 replacement for {label}",
            },
        )
        assert rep.status_code == 200, f"replace failed for {label}: {rep.text}"
        updated = rep.json()
        assert updated["version_no"] == 2
        assert updated["sha256"] != asset["sha256"]
        published[label] = updated
        v2_card = (
            await api_client.get(f"/api/v1/concierge/media/{asset['id']}?variant=card&v=2")
        ).content
        assert v2_card != v1_card

    hanoi_after_replace = (await api_client.get("/api/v1/concierge/destinations/ha-noi")).json()
    assert "v=2" in hanoi_after_replace["hero_image"]
    assert "v=2" in hanoi_after_replace["local_transfer_media"]["thumbnail_url"]

    # Check 8: Withdrawal removes asset from customer delivery & returns 404 immediately
    for label, asset in published.items():
        wd = await api_client.post(
            f"/api/v1/admin/media/{asset['id']}/transition",
            headers=mgr_h,
            json={
                "action": "withdraw",
                "expected_revision_no": asset["revision_no"],
            },
        )
        assert wd.status_code == 200, f"withdraw failed for {label}: {wd.text}"
        assert (
            await api_client.get(f"/api/v1/concierge/media/{asset['id']}?variant=card&v=2")
        ).status_code == 404

    hanoi_after_withdraw = (await api_client.get("/api/v1/concierge/destinations/ha-noi")).json()
    assert hanoi_after_withdraw["governed_media"] == []
    assert hanoi_after_withdraw["hero_image"] is None
    assert hanoi_after_withdraw["local_transfer_media"] is None
    assert hanoi_after_withdraw["accommodation_media"] == []

    # Check 10: Invalid / mismatched entity associations rejected with 422
    sample_img = _make_distinct_jpeg(400, 300, (10, 20, 30), (200, 210, 220))
    invalid_cases = [
        ("activity", "nonexistent-poi-xyz-999", "ha-noi", "activity"),
        ("transport_flight", "mode:coach", "transport-flight", "transport"),
        ("transport_coach", "unknown-coach-template", "transport-coach", "transport"),
        ("transport_local", "mode:flight", "transport-local", "transport"),
        ("accommodation_area", "cluster:nonexistent", "ha-noi", "accommodation"),
        ("destination", "ha-noi", "../traversal", "hero"),
    ]
    for etype, eid, tslug, cat in invalid_cases:
        bad = await api_client.post(
            "/api/v1/admin/media/upload",
            headers=mgr_h,
            files={"file": ("bad-assoc.jpg", sample_img, "image/jpeg")},
            data={
                "target_slug": tslug,
                "entity_type": etype,
                "entity_id": eid,
                "category": cat,
                "alt_text": "Invalid association test",
                "caption": "Should fail 422",
                "source_creator": "ADORA Test",
                "license_code": "CC-BY-4.0",
                "attribution_text": "ADORA Test",
            },
        )
        assert bad.status_code == 422, (
            f"Expected 422 for {etype}/{eid}/{tslug}, got {bad.status_code}"
        )


@pytest.mark.asyncio
async def test_m03_concurrency_stale_revision_cross_worker_and_orphan_consistency(
    api_client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    media_root = tmp_path / "m03-consistency-media"
    media_root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("ADORA_ADMIN_MEDIA_DIR", str(media_root))
    monkeypatch.setenv("MEDIA_STORAGE_PROVIDER", "local")
    monkeypatch.setenv("R2_ENABLED", "false")
    monkeypatch.setenv("R2_LIVE_TEST_ENABLED", "false")
    get_settings.cache_clear()
    runtime_catalog.invalidate_runtime_overlay_cache()

    marker = uuid4().hex[:8]
    pw = "AdoraM03Edge!2026"
    _, mgr_email = await _bootstrap_staff(
        db_session, f"m03-edge-{marker}@adora-media.dev", pw, "operations_manager"
    )
    mgr_h = await _login_admin(api_client, mgr_email, pw)

    img_v1 = _make_distinct_jpeg(900, 600, (18, 42, 68), (220, 190, 110))
    img_v2a = _make_distinct_jpeg(900, 600, (68, 18, 42), (240, 210, 150))
    img_v2b = _make_distinct_jpeg(900, 600, (42, 68, 18), (210, 240, 150))

    asset = await _upload_and_publish(
        api_client,
        mgr_h,
        filename="edge-v1.jpg",
        image_bytes=img_v1,
        target_slug="ha-noi",
        entity_type="destination",
        entity_id="ha-noi",
        category="hero",
        alt_text="Edge case Hanoi hero",
    )
    asset_id = asset["id"]
    rev = asset["revision_no"]

    # 1. Stale revision rejection (409) on metadata update
    stale_patch = await api_client.patch(
        f"/api/v1/admin/media/{asset_id}",
        headers=mgr_h,
        json={"expected_revision_no": rev - 1, "alt_text": "Stale edit should fail"},
    )
    assert stale_patch.status_code == 409

    # 2. Competing replacement conflict: two callers start from same revision `rev`.
    #    Caller A commits first (200, version 2, rev+1); Caller B submits stale `rev` (409)
    #    and compensating orphan cleanup removes Caller B's pre-uploaded files from disk.
    r_a = await api_client.post(
        f"/api/v1/admin/media/{asset_id}/replace",
        headers=mgr_h,
        files={"file": ("v2a.jpg", img_v2a, "image/jpeg")},
        data={"expected_revision_no": str(rev), "notes": "Competing caller A"},
    )
    assert r_a.status_code == 200, r_a.text
    winner = r_a.json()
    assert winner["version_no"] == 2
    assert winner["revision_no"] == rev + 1
    files_after_winner = {p for p in media_root.rglob("*") if p.is_file()}

    r_b = await api_client.post(
        f"/api/v1/admin/media/{asset_id}/replace",
        headers=mgr_h,
        files={"file": ("v2b.jpg", img_v2b, "image/jpeg")},
        data={"expected_revision_no": str(rev), "notes": "Competing caller B (stale rev)"},
    )
    assert r_b.status_code == 409, f"Expected 409 on competing replacement, got {r_b.status_code}"
    files_after_loser = {p for p in media_root.rglob("*") if p.is_file()}
    assert files_after_loser == files_after_winner, (
        f"Losing replacement left orphan files: {files_after_loser - files_after_winner}"
    )

    # Verify DB + disk consistency: exactly 3 active variants matching winning version_no=2
    async with db_session.begin():
        active_variants = (
            await db_session.scalars(
                select(CmsMediaVariant).where(
                    CmsMediaVariant.asset_id == UUID(asset_id),
                    CmsMediaVariant.is_active.is_(True),
                )
            )
        ).all()
    assert len(active_variants) == 3
    assert all(v.version_no == 2 for v in active_variants)
    assert all((media_root / v.storage_key).is_file() for v in active_variants)

    # 3. Cross-worker consistency: load overlay (Worker A cache), withdraw in DB, verify Worker A
    #    detects the PostgreSQL watermark change WITHOUT calling invalidate_runtime_overlay_cache()
    ov_before = await runtime_catalog.load_published_runtime_overlay(db_session)
    assert any(m["id"] == asset_id for m in ov_before.media_by_slug.get("ha-noi", []))
    cached_snapshot_before = runtime_catalog._CACHED_OVERLAY

    wd = await api_client.post(
        f"/api/v1/admin/media/{asset_id}/transition",
        headers=mgr_h,
        json={"action": "withdraw", "expected_revision_no": winner["revision_no"]},
    )
    assert wd.status_code == 200
    # Re-inject Worker A's stale in-process cache to prove DB watermark catches cross-worker updates
    runtime_catalog._CACHED_OVERLAY = cached_snapshot_before
    ov_after = await runtime_catalog.load_published_runtime_overlay(db_session)
    assert not any(m["id"] == asset_id for m in ov_after.media_by_slug.get("ha-noi", []))

    # 4. Storage mid-upload failure & orphan cleanup: fail on 3rd put_object (card variant)
    files_before = {p for p in media_root.rglob("*") if p.is_file()}
    orig_put = LocalFilesystemMediaStorage.put_object
    call_counter = {"n": 0}

    async def _flaky_put(self: LocalFilesystemMediaStorage, **kwargs: Any) -> Any:
        call_counter["n"] += 1
        if call_counter["n"] == 3:
            raise MediaStorageNetworkError("Simulated disk/storage write failure on 3rd object")
        return await orig_put(self, **kwargs)

    monkeypatch.setattr(LocalFilesystemMediaStorage, "put_object", _flaky_put)
    fail_up = await api_client.post(
        "/api/v1/admin/media/upload",
        headers=mgr_h,
        files={"file": ("orphan-test.jpg", img_v1, "image/jpeg")},
        data={
            "target_slug": "ha-noi",
            "entity_type": "destination",
            "entity_id": "ha-noi",
            "category": "hero",
            "alt_text": "Orphan cleanup verification",
            "caption": "Must roll back cleanly",
            "source_creator": "ADORA Test",
            "license_code": "CC-BY-4.0",
            "attribution_text": "ADORA Test",
        },
    )
    assert fail_up.status_code == 503
    files_after = {p for p in media_root.rglob("*") if p.is_file()}
    assert files_after == files_before, f"Orphan files left on disk: {files_after - files_before}"

    # Verify zero DB rows were committed for the failed upload
    async with db_session.begin():
        orphan_rows = (
            await db_session.scalars(
                select(CmsMediaAsset).where(
                    CmsMediaAsset.alt_text == "Orphan cleanup verification"
                )
            )
        ).all()
    assert orphan_rows == []
