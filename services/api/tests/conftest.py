"""PostgreSQL/Redis integration fixtures that never reset existing data."""

from __future__ import annotations

import asyncio
import os
import platform
from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.core.config import get_settings
from app.infrastructure.database import engine, get_session
from app.infrastructure.database_safety import attest_disposable, validate_local_target
from app.main import app

# The whole suite calls from one address and the counters outlive a run, so the per-address
# ceilings must not depend on how often the suite ran today. Tests of a ceiling set their own.
os.environ.setdefault("ADORA_AUTH_IP_RATE_LIMIT", "1000")
os.environ.setdefault("ADORA_IDENTITY_EMAIL_DAILY_PER_IP", "5000")
get_settings.cache_clear()


@pytest.fixture(autouse=True)
def protect_direct_integration_sessions(request: pytest.FixtureRequest) -> None:
    """Cover legacy tests which instantiate their own sessions outside db_session."""
    modules = {
        "test_identity_integration",
        "test_geospatial_seed",
        "test_catalog_integration",
        "test_partner_catalog",
        "test_atelier_database",
    }
    if request.path.stem not in modules:
        return
    if not os.getenv("ADORA_DISPOSABLE_TOKEN"):
        pytest.skip("Disposable PostgreSQL/PostGIS attestation unavailable")
    url = get_settings().database_url
    validate_local_target(url)
    verifier = create_engine(url, connect_args={"connect_timeout": 3})
    try:
        with verifier.connect() as connection:
            attest_disposable(connection)
    finally:
        verifier.dispose()


def pytest_asyncio_loop_factories(config: object, item: object):  # type: ignore[no-untyped-def]
    del config, item
    if platform.system() == "Windows":
        return {"selector": asyncio.SelectorEventLoop}
    return {"default": asyncio.new_event_loop}


@pytest_asyncio.fixture
async def database_connection() -> AsyncIterator[AsyncConnection]:
    validate_local_target(get_settings().database_url)
    if not os.getenv("ADORA_DISPOSABLE_TOKEN"):
        pytest.skip("Requires an explicitly attested disposable PE-01 PostgreSQL/PostGIS database")
    async with engine.connect() as connection:
        await connection.run_sync(attest_disposable)
        await connection.rollback()
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()


@pytest_asyncio.fixture
async def db_session(database_connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(
        bind=database_connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    ) as session:
        yield session


@pytest_asyncio.fixture
async def api_client(database_connection: AsyncConnection) -> AsyncIterator[httpx.AsyncClient]:
    async def override_session() -> AsyncIterator[AsyncSession]:
        async with AsyncSession(
            bind=database_connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        ) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)


_EXTERNAL_WORKSPACE_TEST_NAMES: frozenset[str] = frozenset(
    {
        "test_real_customer_crud_revision_and_account_isolation",
        "test_save_requires_auth_confirmation_signed_grounding_and_mode",
        "test_old_snapshot_is_truthfully_unavailable",
        "test_checkout_idempotency_ownership_cancellation",
        "test_tampering_expiry_price_and_revision",
        "test_history_survives_price_changes_and_catalog_failure",
        "test_real_concurrent_http_submissions",
        "test_controlled_database_failure_rolls_back_order_and_registry",
        "test_outcomes_atomic_replay_and_receipt",
        "test_forged_events_amount_cancelled_and_cross_account",
        "test_expiry_pending_recovery_and_key_conflict",
        "test_concurrent_initiation_completion_exactly_once",
        "test_failed_completion_rolls_back_and_recovers",
        "test_purchased_snapshot_payment_pack_isolation_and_immutability",
        "test_composition_receipt_tampering_rejected",
        "test_account_conversations_journeys_rename_and_delete_isolation",
        "test_admin_auth_isolation_and_rbac_hard_gates",
        "test_travel_knowledge_cms_live_runtime_media_and_governance",
        "test_v2_05_complete_rbac_endpoint_matrix",
        "test_v2_05_multi_worker_cms_cache_consistency_and_workspace_overlay",
        "test_v2_05_full_catalog_coverage_and_cms_concurrency",
        "test_v2_05_commerce_idempotency_idor_and_dossier_immutability",
        "test_v2_05_guest_draft_attach_requires_valid_proof",
        "test_v2_05c_admin_mutation_authorization_matrix",
        "test_v2_05c_immutable_dataset_cache_integrity",
        "test_v2_05c_ai_telemetry_and_kill_switch_enforcement",
        "test_commerce_bootstrap_checkout_immutable_pdf_attachments_and_dedup",
        "test_f_to_n_end_to_end_media_lifecycle_rbac_concurrency_and_legacy",
        "test_m03_full_six_entity_association_matrix_lifecycle_and_isolation",
        "test_m03_concurrency_stale_revision_cross_worker_and_orphan_consistency",
        "test_v2_1_03_taxonomy_audit_and_honest_coverage",
        "test_v2_1_03_mandatory_acceptance_scenarios_a_to_l",
        "test_j01_minimal_change_proposals_stale_and_auth_guards",
        "test_j02_half_day_duration_invariant_and_conflict",
        "test_gate_b_telemetry_reconciliation_and_cancellation_capture",
        "test_gate_c_cms_grounding_metadata_and_post_auth_continuity",
    }
)


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """In hosted GitHub Actions without external adora-data-workspace, skip workspace-bound tests.

    Third-party geographic datasets (ODbL-1.0 / external coverage batches) are intentionally
    excluded from the Git repository by data-governance policy. On local developer workstations
    where the workspace is configured, all tests execute unconditionally.
    """
    del config
    if os.getenv("GITHUB_ACTIONS") != "true":
        return
    workspace = get_settings().demo_knowledge_workspace
    if workspace is not None and workspace.is_dir():
        return
    skip_marker = pytest.mark.skip(
        reason=(
            "Requires external non-Git adora-data-workspace dataset "
            "(excluded from GitHub Actions by data-governance policy)"
        )
    )
    for item in items:
        base_name = item.name.split("[", 1)[0]
        if base_name in _EXTERNAL_WORKSPACE_TEST_NAMES:
            item.add_marker(skip_marker)
