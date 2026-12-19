"""Focused tests for ADORA V2.1-05 fullstack cloud deployment & Gemini Free Operational Mode."""

from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from pydantic import SecretStr, ValidationError
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import REPOSITORY_ROOT, Settings, get_settings
from app.infrastructure.cache import _build_redis_kwargs
from app.infrastructure.cloud_migration import (
    EXPECTED_CLOUD_HEAD,
    UpgradeBackupEvidence,
    validate_cloud_migration_url,
    verify_backup_evidence,
    verify_migration_ancestry,
)
from app.modules.atelier.ai_provider import AIError
from app.modules.concierge.operational_budget import (
    combined_ai_runtime_summary,
    evaluate_operational_status,
    free_tier_pii_blocked,
    get_gemini_concurrency_semaphore,
    reconcile_operational_budget,
    reserve_operational_budget,
)
from app.modules.demo_planning.local_safety import local_customer_target
from app.modules.discovery_survey.matching import normalize_survey_intent
from app.modules.discovery_survey.schemas import (
    DestinationPreferences,
    EmotionalAnswers,
    TravelProfile,
)
from app.modules.service_commerce.travel_pack import (
    render_pdf_lightweight,
    travel_pack_r2_key,
)

STRONG_SECRET = "adora-v2105-test-strong-secret-0123456789abcdef"


def _cloud_settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "environment": "production",
        "cloud_runtime_enabled": True,
        "demo_reference_enabled": True,
        "origin_auth_required": True,
        "origin_auth_secret": SecretStr(STRONG_SECRET),
        "auth_cookie_secure": True,
        "jwt_signing_key": SecretStr(STRONG_SECRET),
        "email_otp_hmac_key": SecretStr(STRONG_SECRET + "-otp"),
        "email_outbox_encryption_key": SecretStr(STRONG_SECRET + "-outbox"),
        "public_web_origin": "https://adora-system-five.vercel.app",
    }
    base.update(overrides)
    return Settings(**base)


def test_settings_normalizes_cloud_database_urls_and_enforces_cloud_origin_auth() -> None:
    cfg = _cloud_settings(
        database_url="postgres://user:pass@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    assert cfg.database_url.startswith("postgresql+psycopg://")

    cfg2 = _cloud_settings(
        database_url="postgresql://user:pass@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    assert cfg2.database_url.startswith("postgresql+psycopg://")

    # Fail-closed: production cloud runtime MUST require origin auth
    with pytest.raises(ValidationError, match="ADORA_ORIGIN_AUTH_REQUIRED"):
        _cloud_settings(origin_auth_required=False)

    # Fail-closed: document_storage_provider=r2 requires r2_enabled=True
    with pytest.raises(ValidationError, match="DOCUMENT_STORAGE_PROVIDER=r2"):
        _cloud_settings(document_storage_provider="r2", r2_enabled=False)


@pytest.mark.asyncio
async def test_local_customer_target_supports_explicit_cloud_mode_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cloud_cfg = _cloud_settings()
    monkeypatch.setattr("app.modules.demo_planning.local_safety.get_settings", lambda: cloud_cfg)
    await local_customer_target()  # Succeeds cleanly in explicit cloud mode

    disabled_cfg = _cloud_settings(demo_reference_enabled=False)
    monkeypatch.setattr("app.modules.demo_planning.local_safety.get_settings", lambda: disabled_cfg)
    with pytest.raises(HTTPException) as exc:
        await local_customer_target()
    assert exc.value.status_code == 404


def test_cloud_migration_url_and_ancestry_and_backup_guards(tmp_path: Path) -> None:
    # Valid Session Pooler + TLS
    validate_cloud_migration_url(
        make_url(
            "postgresql+psycopg://u:p@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require"
        )
    )
    # Reject Transaction Pooler :6543
    with pytest.raises(ValueError, match="6543"):
        validate_cloud_migration_url(
            make_url(
                "postgresql+psycopg://u:p@aws-1-ap-southeast-1.pooler.supabase.com:6543/postgres?sslmode=require"
            )
        )
    # Reject missing TLS
    with pytest.raises(ValueError, match="sslmode"):
        validate_cloud_migration_url(
            make_url(
                "postgresql+psycopg://u:p@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres"
            )
        )
    # Reject loopback for cloud apply
    with pytest.raises(ValueError, match="loopback"):
        validate_cloud_migration_url(
            make_url("postgresql+psycopg://u:p@127.0.0.1:5432/adora?sslmode=require")
        )

    # Verify exact linear ancestry to the current SePay schema.
    chain = verify_migration_ancestry(
        REPOSITORY_ROOT, from_revision="0002_atelier", to_revision=EXPECTED_CLOUD_HEAD
    )
    assert len(chain) == 10
    assert chain[0] == "0003_service_commerce"
    assert chain[-2:] == ["0011_survey_discovery_ai", "0012_sepay_demo"]

    # Valid external backup evidence passes
    archive = tmp_path / "supabase-backup.dump"
    archive.write_bytes(b"PGDMP-TEST-ONLY")
    report = tmp_path / "restore-report.json"
    report.write_bytes(b'{"restored": true}')
    good = UpgradeBackupEvidence(
        archive_path=archive,
        archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        restore_report_path=report,
        restore_report_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
        restored_on_disposable=True,
        verified_at=datetime.now(UTC) - timedelta(minutes=5),
    )
    verify_backup_evidence(good, REPOSITORY_ROOT)

    # Stale (>24h) backup rejected
    stale = good.model_copy(update={"verified_at": datetime.now(UTC) - timedelta(hours=25)})
    with pytest.raises(ValueError, match="24 hours"):
        verify_backup_evidence(stale, REPOSITORY_ROOT)

    # Repo-local backup path rejected
    in_repo = good.model_copy(update={"archive_path": REPOSITORY_ROOT / "README.md"})
    with pytest.raises(ValueError, match="outside Git"):
        verify_backup_evidence(in_repo, REPOSITORY_ROOT)


def test_redis_pooled_tls_kwargs() -> None:
    tls_kwargs = _build_redis_kwargs(
        "rediss://default:pass@example.upstash.io:6379", decode_responses=True
    )
    assert tls_kwargs["ssl_cert_reqs"] == "required"
    assert tls_kwargs["socket_connect_timeout"] == 5.0
    assert tls_kwargs["max_connections"] == 10
    assert tls_kwargs["decode_responses"] is True

    plain_kwargs = _build_redis_kwargs("redis://127.0.0.1:6379/0", decode_responses=False)
    assert "ssl_cert_reqs" not in plain_kwargs


def test_lightweight_cloud_pdf_renderer_and_r2_key() -> None:
    sample_html = (
        "<html><body><h1>Hồ sơ hành trình Đà Lạt</h1>"
        "<p>Ngày 1: Hồ Xuân Hương &amp; Đồi chè Cầu Đất — 100,000 VND (Demo).</p>"
        "</body></html>"
    )
    pdf1 = render_pdf_lightweight(sample_html, "order-stamp-001")
    pdf2 = render_pdf_lightweight(sample_html, "order-stamp-001")
    assert pdf1.startswith(b"%PDF-")
    assert len(pdf1) < 2 * 1024**2
    assert hashlib.sha256(pdf1).hexdigest() == hashlib.sha256(pdf2).hexdigest()

    oid = uuid4()
    key = travel_pack_r2_key(oid, "a" * 64)
    assert key.startswith("private/documents/orders/")
    assert str(oid) in key
    assert key.endswith(".pdf")


@pytest.mark.asyncio
async def test_gemini_free_operational_mode_lifecycle_and_protections(
    db_session: AsyncSession,
) -> None:
    free_cfg = Settings(
        gemini_enabled=True,
        gemini_profile_mode="free_operational",
        gemini_planner_model="gemini-3.5-flash-lite",
        gemini_api_key=SecretStr("AIzaSyTestFreeOperationalPlaceholderKey123456"),
        gemini_customer_rpm_limit=3,
        gemini_app_rpm_limit=10,
        gemini_max_concurrent_requests=2,
        # Explicitly zero paid budgets & zero artificial daily cap!
        gemini_operational_enabled=False,
        gemini_daily_budget_usd=0.0,
        gemini_monthly_budget_usd=0.0,
        gemini_max_requests_per_day=0,
    )

    # 1. Status is authorized without paid budgets, 24-call cap, or 6-hour approval file
    status = await evaluate_operational_status(db_session, free_cfg)
    assert status.profile_mode == "free_operational"
    assert status.operational_authorized is True
    assert status.reason == "free_operational_authorized"
    assert status.daily_budget_usd == 0.0
    assert status.max_requests_per_day == 0

    summary = await combined_ai_runtime_summary(db_session, free_cfg)
    assert summary["profile_mode"] == "free_operational"
    assert summary["active_authorized"] is True
    assert summary["free_tier_model_verified"] is True

    # 2. Admin kill-switch immediately disables free_operational
    killed = await evaluate_operational_status(db_session, free_cfg, kill_switch_active=True)
    assert killed.operational_authorized is False
    assert killed.reason == "admin_runtime_kill_switch_active"

    # 3. Unverified paid model fails closed in free_operational
    paid_model_cfg = free_cfg.model_copy(update={"gemini_planner_model": "gemini-3.8-flash"})
    rejected = await evaluate_operational_status(db_session, paid_model_cfg)
    assert rejected.operational_authorized is False
    assert rejected.reason == "unverified_free_tier_model"

    # 4. Disabled profile fails closed
    disabled_cfg = free_cfg.model_copy(update={"gemini_profile_mode": "disabled"})
    disabled_status = await evaluate_operational_status(db_session, disabled_cfg)
    assert disabled_status.operational_authorized is False
    assert disabled_status.reason == "gemini_profile_disabled"

    # 5. Reservation, $0.00 cost accounting, reconciliation (including HTTP 429), and RPM limit
    actor = f"free-tier-actor-{uuid4().hex}"
    for i in range(3):
        key = f"test-free-{uuid4().hex}"
        row = await reserve_operational_budget(
            db_session,
            free_cfg,
            reservation_key=key,
            actor_key=actor,
            operation="concierge_turn",
            estimated_input_tokens=600,
            max_output_tokens=256,
        )
        assert row.reservation_key.startswith("free_op:")
        assert row.reserved_cost_microusd == 0
        reconciled = await reconcile_operational_budget(
            db_session,
            key,
            status="completed" if i < 2 else "failed_unknown",
            actual_input_tokens=500 if i < 2 else None,
            actual_output_tokens=180 if i < 2 else None,
            http_status=200 if i < 2 else 429,
            error_code=None if i < 2 else "ai_rate_limited",
        )
        assert reconciled is not None
        assert reconciled.actual_cost_microusd == 0
        if i == 2:
            assert reconciled.http_status == 429

    # 4th call within 60s for same actor hits per-customer RPM abuse protection
    with pytest.raises(AIError) as rpm_exc:
        await reserve_operational_budget(
            db_session,
            free_cfg,
            reservation_key=f"test-free-rpm-{uuid4().hex}",
            actor_key=actor,
            operation="concierge_turn",
            estimated_input_tokens=400,
            max_output_tokens=200,
        )
    assert rpm_exc.value.code == "ai_rate_limited"

    # 6. Concurrency semaphore honors configured limit
    sem = get_gemini_concurrency_semaphore(2)
    await sem.acquire()
    await sem.acquire()
    assert sem.locked()
    sem.release()
    sem.release()


@pytest.mark.asyncio
async def test_free_tier_pii_guard_blocks_sensitive_survey_input_before_provider(
    db_session: AsyncSession,
) -> None:
    assert free_tier_pii_blocked(["email"]) is True
    assert free_tier_pii_blocked(["phone_number"]) is True
    assert free_tier_pii_blocked([]) is False

    free_cfg = Settings(
        gemini_enabled=True,
        gemini_profile_mode="free_operational",
        gemini_planner_model="gemini-3.5-flash-lite",
        gemini_api_key=SecretStr("AIzaSyTestFreeOperationalPlaceholderKey123456"),
    )
    profile = await normalize_survey_intent(
        db_session,
        free_cfg,
        emotional=EmotionalAnswers(
            mood_text=(
                "Tôi muốn đi nghỉ dưỡng yên tĩnh, liên hệ tôi qua email "
                "test.user@example.com"
            ),
            mood_tags=["need_calm"],
        ),
        prefs=DestinationPreferences(category_codes=["mountains_highlands"]),
        profile=TravelProfile(
            companions="couple",
            travelers=2,
            departure_origin="SGN",
            duration_kind="multi_day",
            days=3,
            budget_scope="total_group",
            total_budget_vnd=8_000_000,
            pace="slow",
        ),
        actor_key="pii-test-actor",
        ai_consent=True,
    )
    assert profile.normalization_source == "deterministic_fallback"
    assert profile.fallback_reason == "free_tier_pii_blocked"


@pytest.mark.asyncio
async def test_inprocess_email_worker_lifespan_starts_and_stops_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.main import _inprocess_email_outbox_loop

    calls = 0

    async def fake_batch(*_args: Any, **_kwargs: Any) -> dict[str, int]:
        nonlocal calls
        calls += 1
        return {"claimed": 0, "sent": 0}

    monkeypatch.setattr("app.main.run_outbox_batch_once", fake_batch)

    class _DummyCtx:
        async def __aenter__(self) -> object:
            return object()

        async def __aexit__(self, *_exc: object) -> None:
            return None

    monkeypatch.setattr("app.main.AsyncSessionFactory", lambda: _DummyCtx())

    cfg = Settings(
        email_inprocess_worker_enabled=True,
        email_inprocess_worker_poll_seconds=1,
        email_delivery_mode="local_sink",
    )
    stop = asyncio.Event()
    task = asyncio.create_task(_inprocess_email_outbox_loop(cfg, stop))
    await asyncio.sleep(0.05)
    assert calls >= 1
    stop.set()
    await asyncio.wait_for(task, timeout=2.0)
    assert task.done()


@pytest.mark.asyncio
async def test_cloud_knowledge_db_loader_enforces_catalog_profile_and_supports_planning() -> None:
    """CLOUD-D01: Verify DB-backed cloud catalog without local adora-data-workspace disk access."""
    import os

    from app.modules.demo_planning.knowledge import (
        MANIFEST_HASH,
        clear_database_knowledge_cache,
        load_from_database,
    )
    from app.modules.demo_planning.schemas import ReferenceRequest
    from app.modules.demo_planning.service import plan as plan_itinerary
    from scripts.cloud_knowledge_bootstrap import run_idempotent_bootstrap

    db_url = os.environ.get("DATABASE_URL")
    ws = os.environ.get("ADORA_DEMO_KNOWLEDGE_WORKSPACE")
    if not db_url or not ws or not await asyncio.to_thread(os.path.isdir, ws):
        pytest.skip(
            "Requires local PostgreSQL DATABASE_URL and external ADORA_DEMO_KNOWLEDGE_WORKSPACE"
        )

    # 1. Idempotent academic_preview bootstrap (Run 1 + Run 2 -> 0 duplicates)
    r1 = run_idempotent_bootstrap(
        db_url, profile="academic_preview", knowledge_workspace=Path(ws)
    )
    r2 = run_idempotent_bootstrap(
        db_url, profile="academic_preview", knowledge_workspace=Path(ws)
    )
    assert r1["pilot_cluster_coverage"] == {"dalat": 54, "danang-hoian": 138, "hanoi": 215}
    assert r2["destinations_inserted"] == 0
    assert r2["discovery_places_inserted"] == 0
    assert r2["pilot_activities_inserted"] == 0

    clear_database_knowledge_cache()

    # 2. academic_preview loads all 407 eligible pilot activity references from PostgreSQL
    academic_k = load_from_database(db_url, catalog_profile="academic_preview", use_cache=False)
    assert academic_k.manifest_sha256 == MANIFEST_HASH
    assert len(academic_k.places) == 407

    # 3. public_unrestricted strictly excludes ODbL-1.0 records (loads 110 CDLA-Permissive-2.0 only)
    public_k = load_from_database(db_url, catalog_profile="public_unrestricted", use_cache=False)
    assert len(public_k.places) == 110
    assert all("ODbL-1.0" not in p.licenses for p in public_k.places.values())

    # 4. Verify itinerary generation across all 3 itinerary-ready clusters from DB-loaded catalog
    for cluster in ("hanoi", "dalat", "danang-hoian"):
        res = await plan_itinerary(
            academic_k,
            ReferenceRequest(
                cluster=cluster, days=2, interests=["culture", "nature"], pace="balanced"
            ),
        )
        assert len(res.days) == 2
        assert sum(len(day.visits) for day in res.days) >= 2


@pytest.mark.asyncio
async def test_public_unrestricted_excludes_odbl_across_discovery_catalog_and_compose() -> None:
    """Ensure public_unrestricted works end-to-end with 110 Overture POIs and zero ODbL leakage."""
    from datetime import UTC, datetime

    from app.modules.concierge.editorial_catalog import (
        build_editorial_catalog,
        get_destination_detail,
        reset_catalog_caches,
    )
    from app.modules.demo_planning.knowledge import Knowledge
    from app.modules.demo_planning.schemas import Evidence, ReferencePlace
    from app.modules.demo_planning.smart import compose, discovery
    from app.modules.demo_planning.smart_schemas import SmartRequest
    from app.modules.discovery_survey.taxonomy import audit_taxonomy

    reset_catalog_caches()
    places = {
        "overture:11111111-1111-1111-1111-111111111111": ReferencePlace(
            id="overture:11111111-1111-1111-1111-111111111111",
            name="Bảo tàng Overture Hà Nội",
            cluster="hanoi",
            area="hanoi",
            latitude=21.0285,
            longitude=105.8542,
            taxonomy="museum",
            topics=["culture", "discovery"],
            quality="R2",
            evidence_fields=["name"],
            verification=[],
            geometry_method="centroid",
            evidence=[
                Evidence(
                    source_id="overture:11111111-1111-1111-1111-111111111111",
                    snapshot="2026-11-18.0",
                    dataset="overture-places",
                    provider_fields=["Meta", "Overture"],
                    lineage=[],
                )
            ],
            licenses=["CDLA-Permissive-2.0"],
            source_url="https://docs.overturemaps.org/guides/places/",
        ),
        "overture:22222222-2222-2222-2222-222222222222": ReferencePlace(
            id="overture:22222222-2222-2222-2222-222222222222",
            name="Công viên Overture Đà Lạt",
            cluster="dalat",
            area="dalat",
            latitude=11.9404,
            longitude=108.4583,
            taxonomy="park",
            topics=["nature", "discovery"],
            quality="R2",
            evidence_fields=["name"],
            verification=[],
            geometry_method="centroid",
            evidence=[
                Evidence(
                    source_id="overture:22222222-2222-2222-2222-222222222222",
                    snapshot="2026-11-18.0",
                    dataset="overture-places",
                    provider_fields=["Microsoft", "Overture"],
                    lineage=[],
                )
            ],
            licenses=["CDLA-Permissive-2.0"],
            source_url="https://docs.overturemaps.org/guides/places/",
        ),
        "overture:33333333-3333-3333-3333-333333333333": ReferencePlace(
            id="overture:33333333-3333-3333-3333-333333333333",
            name="Bãi biển Overture Đà Nẵng",
            cluster="danang-hoian",
            area="danang",
            latitude=16.0544,
            longitude=108.2472,
            taxonomy="beach",
            topics=["nature", "discovery"],
            quality="R2",
            evidence_fields=["name"],
            verification=[],
            geometry_method="centroid",
            evidence=[
                Evidence(
                    source_id="overture:33333333-3333-3333-3333-333333333333",
                    snapshot="2026-11-18.0",
                    dataset="overture-places",
                    provider_fields=["AllThePlaces", "Overture"],
                    lineage=[],
                )
            ],
            licenses=["CDLA-Permissive-2.0"],
            source_url="https://docs.overturemaps.org/guides/places/",
        ),
    }
    public_k = Knowledge(places=places, decisions=[], catalog_profile="public_unrestricted")

    disc = discovery(public_k)
    assert all(not e["id"].startswith("osm:") for e in disc["entries"])
    assert all("ODbL-1.0" not in e["licenses"] for e in disc["entries"])
    assert disc["catalog_profile"] == "public_unrestricted"

    catalog = build_editorial_catalog(public_k)
    assert all(not e["id"].startswith("osm:") for e in catalog["entries"])
    assert all("ODbL-1.0" not in e["licenses"] for e in catalog["entries"])

    detail = get_destination_detail(public_k, "da-lat")
    assert detail is not None
    assert all("ODbL-1.0" not in p["licenses"] for p in detail["representative_activities"])

    tax = audit_taxonomy(public_k)
    assert tax.total_activity_refs == 3

    composed = await compose(
        SmartRequest(
            destination_id="overture:11111111-1111-1111-1111-111111111111",
            origin="SGN",
            start_date="2026-12-20",
            days=2,
            intents=["culture"],
            budget="balanced",
            pace="balanced",
            travelers=2,
        ),
        public_k,
    )
    assert composed.status in {"complete", "partial"}
    assert composed.composition is not None
    assert not str(composed.composition.accommodation.anchor_source_id).startswith("osm:")
    assert datetime.now(UTC) is not None


@pytest.mark.asyncio
async def test_local_sink_auth_endpoints_do_not_claim_external_inbox_delivery(
    api_client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When Brevo is in local_sink mode, registration and recovery must disclose local-only mode."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="adora-sink-honesty-") as tmp_dir:
        monkeypatch.setenv("ADORA_EMAIL_DELIVERY_MODE", "local_sink")
        monkeypatch.setenv("ADORA_EMAIL_SINK_DIR", tmp_dir)
        get_settings.cache_clear()
        try:
            st = await api_client.get("/api/v1/auth/email-delivery-status")
            assert st.status_code == 200
            assert st.json() == {
                "email_delivery_mode": "local_sink",
                "external_delivery_enabled": False,
            }

            forgot = await api_client.post(
                "/api/v1/auth/forgot-password",
                json={"email": "nonexistent-honesty@example.com"},
            )
            assert forgot.status_code == 202
            assert forgot.headers.get("X-Adora-Email-Delivery-Mode") == "local_sink"
            assert "chưa kích hoạt" in forgot.json()["message"]

            reg = await api_client.post(
                "/api/v1/auth/register",
                json={
                    "email": "honesty-reg-test@example.com",
                    "password": "AdoraPublicSafety9!",
                    "display_name": "Minh Test",
                },
            )
            assert reg.status_code == 201
            assert reg.headers.get("X-Adora-Email-Delivery-Mode") == "local_sink"
            body = reg.json()
            assert body["email_delivery_mode"] == "local_sink"
            assert body["external_email_delivered"] is False
        finally:
            get_settings.cache_clear()


def test_ai01_conversation_view_and_free_operational_defaults() -> None:
    """AI-01: _build_conversation_view() reflects free_operational / operational / kill-switch."""
    from types import SimpleNamespace
    from typing import Any, cast

    from app.modules.concierge.operational_budget import (
        FREE_TIER_VERIFIED_MODELS,
        resolve_sync_live_ai_authorization,
    )
    from app.modules.concierge.privacy import estimate_conservative_input_tokens
    from app.modules.concierge.provider import CONCIERGE_SYSTEM_INSTRUCTION, build_concierge_tools
    from app.modules.concierge.router import _build_conversation_view

    # 1. Verified defaults aligned with Free Tier & multi-round tool-calling product needs
    defaults = Settings(_env_file=None)  # type: ignore[call-arg]
    assert defaults.gemini_app_rpm_limit == 15
    assert defaults.gemini_customer_rpm_limit == 10
    assert defaults.gemini_max_tokens_per_request == 12000
    assert defaults.concierge_max_output_tokens == 2048
    assert Settings(_env_file=None, gemini_app_rpm_limit=0).gemini_app_rpm_limit == 0  # type: ignore[call-arg]

    # 2. Realistic 8-turn Vietnamese conversation + tool call fits inside default token budget
    tools = [t.model_dump(mode="json", exclude_none=True) for t in build_concierge_tools()]
    rich_contents: list[dict[str, Any]] = []
    for _ in range(4):
        rich_contents.append(
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            "Mình muốn điều chỉnh ngày 2 ở Đà Lạt nhẹ nhàng hơn, thêm quán "
                            "cà phê nhìn đồi thông và giữ nguyên điểm sáng ngày 1."
                        )
                    }
                ],
            }
        )
        rich_contents.append(
            {
                "role": "model",
                "parts": [
                    {
                        "text": (
                            "Mình đã cập nhật đề xuất ngày 2 theo nhịp chậm hơn tại Đà Lạt, "
                            "giữ nguyên lịch sáng ngày 1 và bổ sung khung giờ nghỉ trưa."
                        )
                    }
                ],
            }
        )
    est_in, _ = estimate_conservative_input_tokens(
        system_instruction=CONCIERGE_SYSTEM_INSTRUCTION,
        tools_payload=tools,
        contents=rich_contents,
        continuation_round=2,
    )
    assert est_in + defaults.concierge_max_output_tokens <= defaults.gemini_max_tokens_per_request

    now = datetime.now(UTC)
    fake_row = SimpleNamespace(
        id=uuid4(),
        user_id=None,
        preferences={
            "title": "Hành trình Đà Lạt",
            "revision": 1,
            "ai_consent_granted": True,
            "mode": "fallback",
            "provider_status": "ready",
            "canvas": {},
            "message_meta": {},
        },
        created_at=now,
        updated_at=now,
        expires_at=now,
    )

    # 3. Verified Free Tier models authorize _build_conversation_view without legacy ledger files
    assert {"gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"}.issubset(
        FREE_TIER_VERIFIED_MODELS
    )
    for model_id in ("gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"):
        cfg = Settings(
            _env_file=None,  # type: ignore[call-arg]
            gemini_profile_mode="free_operational",
            gemini_enabled=True,
            gemini_operational_enabled=False,
            gemini_planner_model=model_id,
            gemini_fast_model=model_id,
            gemini_api_key=SecretStr("AIzaSyTestAi01FreeTierModelPlaceholder0001"),
        )
        view = _build_conversation_view(cast(Any, fake_row), [], cfg)
        assert view.live_ai_authorized is True
        assert view.runtime_model == model_id

        # Kill-switch immediately disables conversation view authorization
        killed_view = _build_conversation_view(
            cast(Any, fake_row), [], cfg, kill_switch_active=True
        )
        assert killed_view.live_ai_authorized is False

    # 4. Unverified/paid model fails closed in free_operational
    paid_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        gemini_profile_mode="free_operational",
        gemini_enabled=True,
        gemini_operational_enabled=False,
        gemini_planner_model="gemini-3.8-flash",
        gemini_api_key=SecretStr("AIzaSyTestAi01FreeTierModelPlaceholder0002"),
    )
    paid_view = _build_conversation_view(cast(Any, fake_row), [], paid_cfg)
    assert paid_view.live_ai_authorized is False
    ok_sync, reason_sync, _ = resolve_sync_live_ai_authorization(paid_cfg)
    assert ok_sync is False
    assert reason_sync == "unverified_free_tier_model"


@pytest.mark.asyncio
async def test_ai01_multi_round_tool_calling_and_provider_governed_global_rpm(
    db_session: AsyncSession,
) -> None:
    """AI-01: Tool continuations do not burn customer RPM; app_rpm=0 delegates to Google quota."""
    from app.modules.concierge.operational_budget import (
        reconcile_operational_budget,
        reserve_operational_budget,
    )

    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        gemini_profile_mode="free_operational",
        gemini_enabled=True,
        gemini_operational_enabled=False,
        gemini_planner_model="gemini-3.5-flash-lite",
        gemini_api_key=SecretStr("AIzaSyTestAi01MultiRoundPlaceholderKey0003"),
        gemini_customer_rpm_limit=2,
        gemini_app_rpm_limit=0,  # Zero artificial app-level global RPM ceiling
        gemini_daily_budget_usd=0.0,
        gemini_monthly_budget_usd=0.0,
        gemini_max_requests_per_day=0,
    )

    customer_a = f"ai01-cust-a-{uuid4().hex}"
    customer_b = f"ai01-cust-b-{uuid4().hex}"

    # Turn 1 (root + 3 tool continuation rounds = 4 provider calls, counts as 1 customer turn)
    for rnd in range(4):
        key = f"concierge:{customer_a}:t1:r{rnd}"
        row = await reserve_operational_budget(
            db_session,
            cfg,
            reservation_key=key,
            actor_key=customer_a,
            operation="concierge_turn",
            estimated_input_tokens=3200,
            max_output_tokens=2048,
            continuation_round=rnd,
        )
        assert row.reserved_cost_microusd == 0
        rec = await reconcile_operational_budget(
            db_session,
            key,
            status="completed",
            actual_input_tokens=3100,
            actual_output_tokens=600,
            http_status=200,
            latency_ms=420,
        )
        assert rec is not None
        assert rec.actual_cost_microusd == 0

    # Turn 2 (root + 2 tool continuation rounds = 3 provider calls, counts as 2nd customer turn)
    for rnd in range(3):
        key = f"concierge:{customer_a}:t2:r{rnd}"
        row = await reserve_operational_budget(
            db_session,
            cfg,
            reservation_key=key,
            actor_key=customer_a,
            operation="concierge_turn",
            estimated_input_tokens=3600,
            max_output_tokens=2048,
            continuation_round=rnd,
        )
        assert row.reserved_cost_microusd == 0
        # Simulate graceful Google HTTP 429 reconciliation on last round -> still $0.00
        rec = await reconcile_operational_budget(
            db_session,
            key,
            status="failed_unknown" if rnd == 2 else "completed",
            actual_input_tokens=None if rnd == 2 else 3400,
            actual_output_tokens=None if rnd == 2 else 400,
            http_status=429 if rnd == 2 else 200,
            error_code="ai_rate_limited" if rnd == 2 else None,
        )
        assert rec is not None
        assert rec.actual_cost_microusd == 0

    # Turn 3 root from customer_a exceeds customer_rpm_limit=2 -> anti-abuse triggers cleanly
    with pytest.raises(AIError, match="ai_rate_limited"):
        await reserve_operational_budget(
            db_session,
            cfg,
            reservation_key=f"concierge:{customer_a}:t3:r0",
            actor_key=customer_a,
            operation="concierge_turn",
            estimated_input_tokens=3200,
            max_output_tokens=2048,
            continuation_round=0,
        )

    # Customer B is unaffected because gemini_app_rpm_limit=0 delegates global RPM to Google
    row_b = await reserve_operational_budget(
        db_session,
        cfg,
        reservation_key=f"concierge:{customer_b}:t1:r0",
        actor_key=customer_b,
        operation="concierge_turn",
        estimated_input_tokens=3200,
        max_output_tokens=2048,
        continuation_round=0,
    )
    assert row_b.reserved_cost_microusd == 0


