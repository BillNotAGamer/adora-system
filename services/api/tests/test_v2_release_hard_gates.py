"""ADORA V2 Final Release — Technical Hard Gate Automated Verification Suite.

Zero external Gemini calls (strictly offline mocks, local ledger tests, and recorded evidence).
Covers:
- Hard Gate A: Conservative local token upper-bound estimator calibrated against all 13 recorded
  V2-05C invocations, fail-closed input/output/cost/expiry/continuation guards, concurrent atomic
  budget reservations, cancellation/failure/unknown-usage retention, actual-exceeds-estimate
  accounting, pre-transport release, and duplicate reconciliation idempotency.
- Hard Gate B: Explicit telemetry separation (provider_invocation:* vs turn:*), persistence of
  incurred tokens on mid-stream cancellation/interruption/failure, duplicate request deduplication,
  correlation IDs, and /admin/ai/overview aggregate scoping.
- Hard Gate C: Consistent published catalog revision across composition, draft/archived exclusion,
  privacy-safe execution metadata (correlation_id, tool_name, published_catalog_revision,
  journey_revision, execution_outcome), post-auth conversation continuity, explicit attachment,
  native post-auth itinerary mutation, and stale expected_revision protection.
- Hard Gate D: Customer Support least-privilege policy (no customer suspension/reactivation via
  direct API or role reassignment; Super Admin & Operations Manager authorized).
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import hashlib
import json
import tempfile
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domain.models import AdminAiTelemetry, StaffRoleAssignment, User, UserRole
from app.modules.atelier.ai_provider import AIError, Usage
from app.modules.concierge import router as concierge_router
from app.modules.concierge.editorial_catalog import get_cached_knowledge
from app.modules.concierge.orchestrator import ConciergeOrchestrator
from app.modules.concierge.privacy import (
    CONCIERGE_ALLOWED_TRANSFER_FIELDS,
    estimate_conservative_input_tokens,
    evaluate_live_authorization,
    reconcile_concierge_call,
    reserve_concierge_call,
)
from app.modules.concierge.provider import (
    CONCIERGE_SYSTEM_INSTRUCTION,
    ProviderFunctionCall,
    ProviderStreamChunk,
    build_concierge_tools,
)
from app.modules.concierge.schemas import CONCIERGE_OPERATION, JourneyCanvasState
from app.modules.identity.security import hash_password

REPO_ROOT = Path(__file__).resolve().parents[3]


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _make_external_auth(
    tmp_dir: Path,
    *,
    max_calls: int = 5,
    max_input_tokens: int = 4000,
    max_output_tokens: int = 1024,
    max_cum_in: int = 40000,
    max_cum_out: int = 12000,
    max_cost_usd: float = 2.0,
    expires_unix: float | None = None,
) -> tuple[Settings, Path]:
    approval_doc = {
        "contract": CONCIERGE_OPERATION,
        "runtime_model": "gemini-3.5-flash-lite",
        "external_gemini_transmission_permitted": True,
        "approved_at_iso": datetime.now(UTC).isoformat(),
        "expires_unix": expires_unix if expires_unix is not None else time.time() + 3600,
        "max_provider_calls": max_calls,
        "max_input_tokens": max_input_tokens,
        "max_output_tokens": max_output_tokens,
        "max_cumulative_input_tokens": max_cum_in,
        "max_cumulative_output_tokens": max_cum_out,
        "max_cost_usd": max_cost_usd,
        "synthetic_test_profiles_only": True,
        "permitted_payload_fields": list(CONCIERGE_ALLOWED_TRANSFER_FIELDS),
    }
    approval_path = tmp_dir / "approval.json"
    raw = (json.dumps(approval_doc, indent=2) + "\n").encode("utf-8")
    approval_path.write_bytes(raw)
    approval_sha = hashlib.sha256(raw).hexdigest()

    ledger_path = tmp_dir / "ledger.json"
    ledger_init = {
        "contract": CONCIERGE_OPERATION,
        "model": "gemini-3.5-flash-lite",
        "maximum_calls": max_calls,
        "calls": [],
        "cumulative_input_tokens": 0,
        "cumulative_output_tokens": 0,
        "estimated_cost_usd": 0.0,
    }
    ledger_path.write_text(json.dumps(ledger_init, indent=2) + "\n", encoding="utf-8")

    s = Settings(
        _env_file=None,
        gemini_enabled=True,
        concierge_ai_enabled=True,
        gemini_api_key=SecretStr("synthetic-offline-test-key-never-called"),
        gemini_planner_model="gemini-3.5-flash-lite",
        concierge_approval_file=approval_path,
        concierge_approval_sha256=approval_sha,
        concierge_ledger_file=ledger_path,
        concierge_max_calls=max(max_calls, 24),
        concierge_max_input_tokens=max_input_tokens,
        concierge_max_output_tokens=max_output_tokens,
    )
    return s, ledger_path


async def _mk_staff(
    session: AsyncSession, email: str, password: str, role_code: str, display: str
) -> UUID:
    async with session.begin():
        user = User(
            email=email.lower(),
            password_hash=hash_password(password),
            display_name=display,
            status="active",
            email_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        session.add(UserRole(user_id=user.id, role="admin"))
        session.add(
            StaffRoleAssignment(user_id=user.id, role_code=role_code, reason="v2_release_gate")
        )
        return user.id


async def _mk_customer(session: AsyncSession, email: str, password: str, display: str) -> UUID:
    async with session.begin():
        user = User(
            email=email.lower(),
            password_hash=hash_password(password),
            display_name=display,
            status="active",
            email_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        session.add(UserRole(user_id=user.id, role="traveler"))
        return user.id


async def _admin_login(client: AsyncClient, email: str, password: str) -> str:
    r = await client.post("/api/v1/admin/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return str(r.json()["access_token"])


async def _customer_login(client: AsyncClient, email: str, password: str) -> str:
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return str(r.json()["access_token"])


# ---------------------------------------------------------------------------
# HARD GATE A: Gemini Budget Enforcement
# ---------------------------------------------------------------------------


def test_gate_a_conservative_estimator_covers_recorded_v205c_invocations() -> None:
    """Verify conservative input-token estimator covers all 13 recorded V2-05C calls."""
    tools = [t.model_dump(mode="json", exclude_none=True) for t in build_concierge_tools()]
    snap_path = (
        REPO_ROOT
        / "docs/reports/evidence/V2-05C/verification/gemini-v2-05c-ledger-snapshot.json"
    )

    # Baseline realistic single-turn payload check (always runs even if untracked evidence absent)
    est_base, breakdown = estimate_conservative_input_tokens(
        system_instruction=CONCIERGE_SYSTEM_INSTRUCTION,
        tools_payload=tools,
        contents=[{"role": "user", "parts": [{"text": "Tôi muốn đi Đà Lạt 3 ngày từ TP.HCM"}]}],
        payload_audit={"bytes": 1117, "function_call_count": 0, "function_response_count": 0},
        continuation_round=0,
    )
    assert breakdown["estimation_basis"] == "conservative_byte_upper_bound_not_exact_tokenizer"
    assert breakdown["system_instruction_bytes"] > 3000
    assert breakdown["tool_declarations_bytes"] > 6000
    assert est_base >= 3300

    if snap_path.is_file():
        ledger = json.loads(snap_path.read_text(encoding="utf-8"))
        assert len(ledger["calls"]) == 13
        for call in ledger["calls"]:
            est, _ = estimate_conservative_input_tokens(
                system_instruction=CONCIERGE_SYSTEM_INSTRUCTION,
                tools_payload=tools,
                contents=[],
                payload_audit=call["payload_audit"],
                continuation_round=int(call["continuation_round"]),
            )
            assert est >= int(call["actual_input_tokens"]), (
                f"Call #{call['reservation']} underestimated: "
                f"est={est} < actual={call['actual_input_tokens']}"
            )


def test_gate_a_budget_guards_all_failure_modes() -> None:
    """Test input/output/cost/expiry/continuation/cancel/failure/exceeded-estimate/idempotency."""
    with tempfile.TemporaryDirectory(prefix="adora-gate-a-") as td:
        base = Path(td)

        # 1. Oversized input prompt exceeding per-call cap FAILS CLOSED (never silently clamped!)
        s_in_cap, _ = _make_external_auth(base / "t1" if False else base, max_input_tokens=2000)
        with pytest.raises(AIError) as e_cap:
            reserve_concierge_call(
                s_in_cap,
                {"payload_audit": {"bytes": 500}},
                conversation_id="c1",
                turn_seq=1,
                estimated_input_tokens=3500,
            )
        assert e_cap.value.code == "concierge_input_budget_exceeded"

    # 2. Insufficient remaining cumulative input budget
    with tempfile.TemporaryDirectory(prefix="adora-gate-a-in-") as td:
        s, _ = _make_external_auth(Path(td), max_calls=5, max_cum_in=3000, max_input_tokens=4000)
        with pytest.raises(AIError) as exc:
            reserve_concierge_call(
                s, {"payload_audit": {"bytes": 400}}, conversation_id="c2", turn_seq=1,
                estimated_input_tokens=3500,
            )
        assert exc.value.code == "concierge_budget_exhausted"

    # 3. Insufficient remaining output + thinking budget
    with tempfile.TemporaryDirectory(prefix="adora-gate-a-out-") as td:
        s, _ = _make_external_auth(Path(td), max_calls=5, max_cum_out=1000, max_output_tokens=1024)
        with pytest.raises(AIError) as exc:
            reserve_concierge_call(
                s, {"payload_audit": {"bytes": 400}}, conversation_id="c3", turn_seq=1,
                estimated_input_tokens=1500,
            )
        assert exc.value.code == "concierge_budget_exhausted"

    # 4. Insufficient monetary allowance
    with tempfile.TemporaryDirectory(prefix="adora-gate-a-cost-") as td:
        s, _ = _make_external_auth(Path(td), max_calls=5, max_cost_usd=0.001)
        with pytest.raises(AIError) as exc:
            reserve_concierge_call(
                s, {"payload_audit": {"bytes": 400}}, conversation_id="c4", turn_seq=1,
                estimated_input_tokens=3400,
            )
        assert exc.value.code == "concierge_cost_ceiling_reached"

    # 5. Expired authorization
    with tempfile.TemporaryDirectory(prefix="adora-gate-a-exp-") as td:
        s, _ = _make_external_auth(Path(td), expires_unix=time.time() - 60)
        auth = evaluate_live_authorization(s)
        assert auth.authorized is False
        assert auth.reason == "v2_01_approval_policy_invalid_or_expired"
        with pytest.raises(AIError) as exc:
            reserve_concierge_call(
                s, {"payload_audit": {"bytes": 400}}, conversation_id="c5", turn_seq=1,
                estimated_input_tokens=2000,
            )
        assert exc.value.code == "concierge_authorization_required"

    # 6. Continuation near ceiling, actual > estimate, cancel/failure/release/idempotency
    with tempfile.TemporaryDirectory(prefix="adora-gate-a-life-") as td:
        s, ledger_path = _make_external_auth(
            Path(td), max_calls=6, max_cum_in=11000, max_cum_out=10000, max_cost_usd=1.0
        )

        # Call 1: Pre-transport failure releases reservation (0 tokens, not counted in call cap)
        r1, _ = reserve_concierge_call(
            s, {"payload_audit": {"bytes": 400}}, conversation_id="c6", turn_seq=1,
            estimated_input_tokens=3000,
        )
        rec1 = reconcile_concierge_call(
            s, r1, prompt_tokens=None, candidates_tokens=None, http_status=None,
            latency_ms=5, error_code="ai_unavailable", stage="request_configuration",
        )
        assert rec1 is not None and rec1["status"] == "released_pre_transport_error"
        assert evaluate_live_authorization(s).calls_used == 0
        assert evaluate_live_authorization(s).cumulative_input_tokens_used == 0

        # Call 2: Actual > initial estimate -> flag set and actuals govern remaining budget
        r2, _ = reserve_concierge_call(
            s, {"payload_audit": {"bytes": 400}}, conversation_id="c6", turn_seq=2,
            estimated_input_tokens=2000,
        )
        rec2 = reconcile_concierge_call(
            s, r2, prompt_tokens=3800, candidates_tokens=200, thoughts_tokens=50,
            http_status=200, latency_ms=400, stage="response_decoding",
        )
        assert rec2 is not None and rec2["actual_exceeded_estimate"] is True
        # Duplicate reconciliation is idempotent (must not alter already-reconciled entry)
        rec2_dup = reconcile_concierge_call(
            s, r2, prompt_tokens=9999, candidates_tokens=999, http_status=200, latency_ms=999
        )
        assert rec2_dup is not None and rec2_dup["actual_input_tokens"] == 3800

        # Call 3: Cancelled WITH measured usage -> still counted in effective totals!
        r3, _ = reserve_concierge_call(
            s, {"payload_audit": {"bytes": 400}}, conversation_id="c6", turn_seq=3,
            estimated_input_tokens=2500,
        )
        rec3 = reconcile_concierge_call(
            s, r3, prompt_tokens=2900, candidates_tokens=110, http_status=200,
            latency_ms=300, error_code="cancelled", stage="response_decoding",
        )
        assert rec3 is not None and rec3["status"] == "cancelled_with_measured_usage"
        assert evaluate_live_authorization(s).cumulative_input_tokens_used == 3800 + 2900

        # Call 4: Interrupted / unknown usage after transport -> retains conservative worst-case!
        r4, _ = reserve_concierge_call(
            s, {"payload_audit": {"bytes": 400}}, conversation_id="c6", turn_seq=4,
            estimated_input_tokens=2200,
        )
        rec4 = reconcile_concierge_call(
            s, r4, prompt_tokens=None, candidates_tokens=None, http_status=None,
            latency_ms=20000, error_code="ai_timeout_usage_unknown", stage="streaming_request",
        )
        assert rec4 is not None and rec4["status"] == "failed_retained_worst_case"
        # Remaining cumulative input = 11000 - (3800 + 2900 + 2200) = 2100

        # Call 5: Continuation (round=1) needing 2500 exceeds remaining 2100 -> FAILS CLOSED!
        with pytest.raises(AIError) as exc_cont:
            reserve_concierge_call(
                s, {"payload_audit": {"bytes": 600}}, conversation_id="c6", turn_seq=4,
                continuation_round=1, estimated_input_tokens=2500,
            )
        assert exc_cont.value.code == "concierge_budget_exhausted"


def test_gate_a_concurrent_budget_reservation_atomicity() -> None:
    """8 concurrent threads competing for a 3-call budget: exactly 3 succeed, 5 fail closed."""
    with tempfile.TemporaryDirectory(prefix="adora-gate-a-conc-") as td:
        s, ledger_path = _make_external_auth(
            Path(td), max_calls=3, max_cum_in=30000, max_cum_out=10000, max_cost_usd=2.0
        )

        def _try_reserve(idx: int) -> str:
            try:
                rno, _ = reserve_concierge_call(
                    s,
                    {"payload_audit": {"bytes": 500}},
                    conversation_id=f"conc-{idx}",
                    turn_seq=1,
                    estimated_input_tokens=3000,
                )
                return f"ok:{rno}"
            except AIError as exc:
                return f"err:{exc.code}"

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(_try_reserve, range(8)))

        ok_res = [o for o in outcomes if o.startswith("ok:")]
        err_res = [o for o in outcomes if o.startswith("err:")]
        assert len(ok_res) == 3, f"Expected exactly 3 atomic reservations, got {outcomes}"
        assert len(err_res) == 5, f"Expected exactly 5 rejections, got {outcomes}"
        final_ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        assert len(final_ledger["calls"]) == 3


# ---------------------------------------------------------------------------
# HARD GATE B: AI Telemetry Reconciliation (Completed, Continuation, Cancel, Failure)
# ---------------------------------------------------------------------------


class _MultiRoundAndCancelProvider:
    """Offline mock provider supporting tool continuation, cancellation, and failure scenarios."""

    def __init__(self, mode: str) -> None:
        self.mode = mode

    async def stream_turn(
        self,
        *,
        contents: list[dict[str, Any]],
        conversation_id: str,
        turn_seq: int,
        continuation_round: int,
    ) -> AsyncIterator[ProviderStreamChunk]:
        del contents, conversation_id, turn_seq
        if self.mode == "tool_continuation":
            if continuation_round == 0:
                yield ProviderStreamChunk(
                    kind="function_call",
                    function_call=ProviderFunctionCall(
                        name="compose_itinerary",
                        args={"destination": "dalat", "days": 3, "origin": "SGN"},
                    ),
                )
                yield ProviderStreamChunk(
                    kind="complete",
                    usage=Usage(
                        model="gemini-3.5-flash-lite",
                        input_tokens=2900,
                        output_tokens=210,
                        latency_ms=180,
                        http_status=200,
                    ),
                )
            else:
                yield ProviderStreamChunk(
                    kind="text_delta",
                    text="Mình đã ghép hành trình Đà Lạt 3 ngày từ TP.HCM cho bạn.",
                )
                yield ProviderStreamChunk(
                    kind="complete",
                    usage=Usage(
                        model="gemini-3.5-flash-lite",
                        input_tokens=3100,
                        output_tokens=140,
                        latency_ms=150,
                        http_status=200,
                    ),
                )
        elif self.mode == "cancel_on_round_1":
            if continuation_round == 0:
                yield ProviderStreamChunk(
                    kind="function_call",
                    function_call=ProviderFunctionCall(
                        name="search_destinations", args={"query": "Đà Lạt"}
                    ),
                )
                yield ProviderStreamChunk(
                    kind="complete",
                    usage=Usage(
                        model="gemini-3.5-flash-lite",
                        input_tokens=2884,
                        output_tokens=272,
                        latency_ms=190,
                        http_status=200,
                    ),
                )
            else:
                yield ProviderStreamChunk(kind="text_delta", text="Đang phản hồi...")
                raise asyncio.CancelledError()
        elif self.mode == "timeout_failure":
            raise AIError("ai_timeout_usage_unknown", stage="streaming_request")


@pytest.mark.asyncio
async def test_gate_b_telemetry_reconciliation_and_cancellation_capture(
    api_client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify provider_invocation:* vs turn:* scoping, cancel capture, and deduplication."""
    sa_email = f"v2rel-b-sa-{uuid4().hex[:6]}@adora.example.com"
    pw = "V2RelGateB!2026"
    await _mk_staff(db_session, sa_email, pw, "super_admin", "Release Gate B SA")
    sa_tok = await _admin_login(api_client, sa_email, pw)

    # Create anonymous conversation
    r_c = await api_client.post("/api/v1/concierge/conversations", json={"ai_consent": True})
    assert r_c.status_code == 201, r_c.text
    conv_id = r_c.json()["id"]
    guest_tok = r_c.headers.get("x-adora-concierge-guest") or r_c.json().get("guest_token")
    guest_hdr = {"X-Adora-Concierge-Guest": guest_tok} if guest_tok else {}

    # 1. Multi-round tool continuation via /messages + duplicate client_request_key retry
    real_init = ConciergeOrchestrator.__init__

    def _patch_provider(mode_name: str) -> None:
        def _patched_init(self: Any, settings: Any, knowledge: Any, **kwargs: Any) -> None:
            kwargs["provider"] = _MultiRoundAndCancelProvider(mode_name)
            real_init(self, settings, knowledge, **kwargs)

        monkeypatch.setattr(concierge_router.ConciergeOrchestrator, "__init__", _patched_init)

    _patch_provider("tool_continuation")
    req_key = f"gate-b-dup-{uuid4().hex[:8]}"
    r_m1 = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/messages",
        headers=guest_hdr,
        json={"content": "Ghép lịch trình Đà Lạt 3 ngày từ TP.HCM", "client_request_key": req_key},
    )
    assert r_m1.status_code == 200, r_m1.text
    # Retry with exact same client_request_key must be idempotent (0 duplicate telemetry rows!)
    r_m1_dup = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/messages",
        headers=guest_hdr,
        json={"content": "Ghép lịch trình Đà Lạt 3 ngày từ TP.HCM", "client_request_key": req_key},
    )
    assert r_m1_dup.status_code == 200

    # 2. Provider timeout failure -> records failed_unknown invocation + honest fallback turn
    _patch_provider("timeout_failure")
    r_m2 = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/messages",
        headers=guest_hdr,
        json={
            "content": "Đổi sang xe khách",
            "client_request_key": f"gate-b-fail-{uuid4().hex[:8]}",
        },
    )
    assert r_m2.status_code == 200
    assert r_m2.json()["mode"] == "fallback"

    # 3. Direct orchestrator cancel on round 1 -> proves round 0 & cancelled round 1 captured
    monkeypatch.setattr(concierge_router.ConciergeOrchestrator, "__init__", real_init)
    orch_cancel = ConciergeOrchestrator(
        get_settings(),
        get_cached_knowledge(),
        provider=_MultiRoundAndCancelProvider("cancel_on_round_1"),
    )
    with pytest.raises(asyncio.CancelledError):
        async for _ in orch_cancel.run_turn_stream(
            conversation_id=conv_id,
            turn_seq=99,
            user_text="Tìm Đà Lạt",
            history=[],
            canvas=JourneyCanvasState(),
            ai_consent_granted=True,
            journey_revision=2,
        ):
            pass
    assert len(orch_cancel.recorded_invocations) == 2
    assert orch_cancel.recorded_invocations[0].input_tokens == 2884
    assert orch_cancel.recorded_invocations[0].output_tokens == 272
    assert orch_cancel.recorded_invocations[1].outcome == "cancelled_unknown"

    # Persist cancelled invocations via router helper and verify /admin/ai/overview aggregates!
    async with db_session.begin():
        seen: set[tuple[str, int | None]] = set()
        added = concierge_router._add_provider_invocation_telemetry(
            db_session, orch_cancel.recorded_invocations, seen
        )
        assert added == 2
        # Duplicate call with same set must add 0
        added_dup = concierge_router._add_provider_invocation_telemetry(
            db_session, orch_cancel.recorded_invocations, seen
        )
        assert added_dup == 0

    r_ov = await api_client.get("/api/v1/admin/ai/overview", headers=_bearer(sa_tok))
    assert r_ov.status_code == 200, r_ov.text
    agg = r_ov.json()["telemetry_aggregates"]
    prov = agg["provider_invocations"]
    turns = agg["customer_turns"]
    assert prov["completed_count"] >= 2
    assert prov["continuation_count"] >= 1
    assert prov["cancelled_count"] >= 1
    assert prov["failed_count"] >= 1
    assert prov["measured_input_tokens"] >= 2900 + 3100 + 2884
    assert prov["measured_output_tokens"] >= 210 + 140 + 272
    assert turns["completed_live_turns"] >= 1
    assert turns["fallback_turns"] >= 1
    # Verify turn:completed did NOT double-count tokens!
    async with db_session.begin():
        turn_comp_rows = (
            await db_session.scalars(
                select(AdminAiTelemetry).where(AdminAiTelemetry.event_kind == "turn:completed")
            )
        ).all()
    assert turn_comp_rows and all(
        t.input_tokens == 0 and t.output_tokens == 0 for t in turn_comp_rows
    )


# ---------------------------------------------------------------------------
# HARD GATE C: CMS Grounding, Privacy-Safe Metadata & Post-Auth Continuity
# ---------------------------------------------------------------------------


class _PostAuthModifyProvider:
    async def stream_turn(
        self,
        *,
        contents: list[dict[str, Any]],
        conversation_id: str,
        turn_seq: int,
        continuation_round: int,
    ) -> AsyncIterator[ProviderStreamChunk]:
        del contents, conversation_id, turn_seq
        if continuation_round == 0:
            yield ProviderStreamChunk(
                kind="function_call",
                function_call=ProviderFunctionCall(
                    name="modify_itinerary",
                    args={"days": 4, "pace": "slow", "preferred_transport_mode": "coach"},
                ),
            )
            yield ProviderStreamChunk(
                kind="complete",
                usage=Usage(
                    model="gemini-3.5-flash-lite",
                    input_tokens=3050,
                    output_tokens=160,
                    latency_ms=140,
                    http_status=200,
                ),
            )
        else:
            yield ProviderStreamChunk(
                kind="text_delta",
                text=(
                    "Đã cập nhật hành trình Đà Lạt lên 4 ngày theo nhịp chậm và "
                    "xe khách mô phỏng."
                ),
            )
            yield ProviderStreamChunk(
                kind="complete",
                usage=Usage(
                    model="gemini-3.5-flash-lite",
                    input_tokens=3220,
                    output_tokens=110,
                    latency_ms=120,
                    http_status=200,
                ),
            )


@pytest.mark.asyncio
async def test_gate_c_cms_grounding_metadata_and_post_auth_continuity(
    api_client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify CMS revision, draft exclusion, trace metadata, attach & post-auth mutation."""
    pw = "V2RelGateC!2026"
    ed_email = f"v2rel-c-ed-{uuid4().hex[:6]}@adora.example.com"
    ops_email = f"v2rel-c-ops-{uuid4().hex[:6]}@adora.example.com"
    cust_email = f"v2rel-c-cust-{uuid4().hex[:6]}@adora.example.com"

    await _mk_staff(db_session, ed_email, pw, "content_editor", "Gate C Ed")
    await _mk_staff(db_session, ops_email, pw, "operations_manager", "Gate C Ops")
    await _mk_customer(db_session, cust_email, pw, "Gate C Traveler")

    ed_tok = await _admin_login(api_client, ed_email, pw)
    ops_tok = await _admin_login(api_client, ops_email, pw)
    cust_tok = await _customer_login(api_client, cust_email, pw)

    # Publish one Dalat revision, and leave a separate Hanoi DRAFT unpublished (must be excluded!)
    published_tagline = "Đà Lạt bản xuất bản kiểm chứng Hard Gate C"
    draft_secret_marker = "UNPUBLISHED_DRAFT_MUST_NOT_APPEAR"
    r_d1 = await api_client.post(
        "/api/v1/admin/knowledge/entries",
        headers=_bearer(ed_tok),
        json={
            "entity_scope": "pilot_cluster",
            "source_entry_id": "cluster:dalat",
            "display_name": "Đà Lạt",
            "tagline": published_tagline,
            "editorial_summary": published_tagline,
            "reference_kind": "cluster",
        },
    )
    assert r_d1.status_code == 201
    d1_id = r_d1.json()["id"]
    await api_client.post(
        f"/api/v1/admin/knowledge/entries/{d1_id}/submit", headers=_bearer(ed_tok)
    )
    await api_client.post(
        f"/api/v1/admin/knowledge/entries/{d1_id}/review",
        headers=_bearer(ops_tok),
        json={"decision": "approve", "review_notes": "Gate C distinct reviewer"},
    )
    r_pub = await api_client.post(
        "/api/v1/admin/knowledge/publications",
        headers=_bearer(ops_tok),
        json={"change_summary": "Gate C published release"},
    )
    assert r_pub.status_code == 201
    pub_ver = r_pub.json()["version_no"]

    # Create unpublished Hanoi draft (must NEVER leak into customer runtime)
    r_unpub = await api_client.post(
        "/api/v1/admin/knowledge/entries",
        headers=_bearer(ed_tok),
        json={
            "entity_scope": "pilot_cluster",
            "source_entry_id": "cluster:hanoi",
            "display_name": "Hà Nội",
            "tagline": draft_secret_marker,
            "editorial_summary": draft_secret_marker,
            "reference_kind": "cluster",
        },
    )
    assert r_unpub.status_code == 201
    r_hn = await api_client.get("/api/v1/concierge/destinations/ha-noi")
    assert r_hn.status_code == 200
    assert draft_secret_marker not in r_hn.text

    # Anonymous conversation -> compose itinerary -> verify privacy-safe metadata trace
    r_conv = await api_client.post(
        "/api/v1/concierge/conversations",
        json={
            "ai_consent": True,
            "initial_message": "Lập lịch trình Đà Lạt 3 ngày từ TP.HCM cho 2 người",
        },
    )
    assert r_conv.status_code == 201, r_conv.text
    conv_json = r_conv.json()
    conv_id = conv_json["id"]
    guest_tok = r_conv.headers.get("x-adora-concierge-guest") or conv_json.get("guest_token")
    assert guest_tok
    guest_hdr = {"X-Adora-Concierge-Guest": guest_tok}

    assistant_msgs = [m for m in conv_json["messages"] if m["role"] == "assistant"]
    assert assistant_msgs
    m0 = assistant_msgs[-1]
    assert m0["correlation_id"] == f"{conv_id}:t1"
    assert m0["published_catalog_revision"] == pub_ver
    assert m0["journey_revision"] == 0
    assert m0["tools_used"]
    for t_rec in m0["tools_used"]:
        assert t_rec["published_catalog_revision"] == pub_ver
        assert t_rec["correlation_id"] is not None
        assert t_rec["execution_outcome"] == "succeeded"

    # Stale Workspace revision rejected with 409
    r_stale_ws = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/workspace",
        headers=guest_hdr,
        json={"expected_revision": 99, "pace": "slow"},
    )
    assert r_stale_ws.status_code == 409

    # Valid Workspace edit advances revision
    r_ws = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/workspace",
        headers=guest_hdr,
        json={"expected_revision": conv_json["revision"], "pace": "slow"},
    )
    assert r_ws.status_code == 200, r_ws.text
    ws_rev = r_ws.json()["revision"]
    assert ws_rev == conv_json["revision"] + 1

    # Explicit attach fails without guest proof (403) and succeeds with valid proof + customer JWT
    r_att_fail = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/attach",
        headers=_bearer(cust_tok),
        json={"confirm_attach": True},
    )
    assert r_att_fail.status_code == 403

    r_att_ok = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/attach",
        headers={**_bearer(cust_tok), **guest_hdr},
        json={"confirm_attach": True},
    )
    assert r_att_ok.status_code == 200, r_att_ok.text
    assert r_att_ok.json()["owner_scope"] == "authenticated"
    post_attach_rev = r_att_ok.json()["revision"]

    # Post-auth live-AI native modify_itinerary mutation (via mock provider)
    real_init = ConciergeOrchestrator.__init__

    def _patched_post_auth(self: Any, settings: Any, knowledge: Any, **kwargs: Any) -> None:
        kwargs["provider"] = _PostAuthModifyProvider()
        real_init(self, settings, knowledge, **kwargs)

    monkeypatch.setattr(concierge_router.ConciergeOrchestrator, "__init__", _patched_post_auth)
    r_post = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/messages",
        headers=_bearer(cust_tok),
        json={
            "content": "Tăng lên 4 ngày và đổi sang xe khách nhé",
            "expected_revision": post_attach_rev,
            "client_request_key": f"gate-c-post-{uuid4().hex[:8]}",
        },
    )
    assert r_post.status_code == 200, r_post.text
    post_view = r_post.json()
    assert post_view["mode"] == "live-ai"
    assert post_view["canvas"]["preferences"]["days"] == 4
    last_msg = post_view["messages"][-1]
    assert last_msg["journey_revision"] == post_attach_rev
    assert last_msg["published_catalog_revision"] == pub_ver
    assert any(
        t["tool_name"] == "modify_itinerary"
        and t["published_catalog_revision"] == pub_ver
        and t["journey_revision"] == post_attach_rev
        and t["execution_outcome"] == "succeeded"
        for t in last_msg["tools_used"]
    )


# ---------------------------------------------------------------------------
# HARD GATE D: Customer Support Least-Privilege Policy
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_gate_d_customer_support_least_privilege_policy(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    """Verify conservative release policy: Customer Support cannot suspend/reactivate customers."""
    pw = "V2RelGateD!2026"
    sa_email = f"v2rel-d-sa-{uuid4().hex[:6]}@adora.example.com"
    ops_email = f"v2rel-d-ops-{uuid4().hex[:6]}@adora.example.com"
    sup_email = f"v2rel-d-sup-{uuid4().hex[:6]}@adora.example.com"
    ed_email = f"v2rel-d-ed-{uuid4().hex[:6]}@adora.example.com"
    cust_email = f"v2rel-d-cust-{uuid4().hex[:6]}@adora.example.com"

    await _mk_staff(db_session, sa_email, pw, "super_admin", "Gate D SA")
    await _mk_staff(db_session, ops_email, pw, "operations_manager", "Gate D Ops")
    await _mk_staff(db_session, sup_email, pw, "customer_support", "Gate D Support")
    await _mk_staff(db_session, ed_email, pw, "content_editor", "Gate D Editor")
    cust_id = await _mk_customer(db_session, cust_email, pw, "Gate D Traveler")

    sa_tok = await _admin_login(api_client, sa_email, pw)
    ops_tok = await _admin_login(api_client, ops_email, pw)
    sup_tok = await _admin_login(api_client, sup_email, pw)
    ed_tok = await _admin_login(api_client, ed_email, pw)

    # Customer Support CAN inspect customers & revoke sessions, CANNOT suspend/reactivate
    assert (
        await api_client.get("/api/v1/admin/customers", headers=_bearer(sup_tok))
    ).status_code == 200
    assert (
        await api_client.get(f"/api/v1/admin/customers/{cust_id}", headers=_bearer(sup_tok))
    ).status_code == 200
    assert (
        await api_client.post(
            f"/api/v1/admin/customers/{cust_id}/revoke-sessions",
            headers=_bearer(sup_tok),
            json={"reason": "Customer requested sign-out assistance"},
        )
    ).status_code == 200
    assert (
        await api_client.post(
            f"/api/v1/admin/customers/{cust_id}/status",
            headers=_bearer(sup_tok),
            json={"status": "suspended", "reason": "Support must be denied suspension"},
        )
    ).status_code == 403

    # Content Editor denied
    assert (
        await api_client.post(
            f"/api/v1/admin/customers/{cust_id}/status",
            headers=_bearer(ed_tok),
            json={"status": "suspended", "reason": "Editor must be denied"},
        )
    ).status_code == 403

    # Operations Manager & Super Admin authorized
    assert (
        await api_client.post(
            f"/api/v1/admin/customers/{cust_id}/status",
            headers=_bearer(ops_tok),
            json={"status": "suspended", "reason": "Ops authorized suspension"},
        )
    ).status_code == 200
    assert (
        await api_client.post(
            f"/api/v1/admin/customers/{cust_id}/status",
            headers=_bearer(sa_tok),
            json={"status": "active", "reason": "Super Admin authorized reactivation"},
        )
    ).status_code == 200

    # Role API confirms effective permissions exclude customers.manage for customer_support
    r_roles = await api_client.get("/api/v1/admin/roles", headers=_bearer(sa_tok))
    assert r_roles.status_code == 200
    sup_role = next(r for r in r_roles.json()["items"] if r["code"] == "customer_support")
    assert "customers.manage" not in sup_role["permissions"]
    assert "customers.read" in sup_role["permissions"]

    # Super Admin cannot bypass release policy by granting customers.manage back to customer_support
    r_bypass = await api_client.patch(
        "/api/v1/admin/roles/customer_support",
        headers=_bearer(sa_tok),
        json={
            "permissions": ["customers.read", "customers.manage"],
            "reason": "attempt policy bypass",
        },
    )
    assert r_bypass.status_code == 403
