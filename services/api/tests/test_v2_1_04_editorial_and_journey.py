"""ADORA V2.1-04 Focused Tests: J-01 Minimal-Change Proposals, J-02 Half-Day Invariant,
Taxonomy Mapping Audit, Template Versioning & Gemini Operational Safety."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.models import AiOperationalUsage, DiscoverySurvey
from app.modules.concierge.editorial_catalog import get_cached_knowledge
from app.modules.concierge.minimal_change import (
    apply_minimal_change_modification,
    build_proposal_before_after_diff,
)
from app.modules.concierge.operational_budget import (
    evaluate_operational_status,
    reconcile_operational_budget,
    recover_stale_reservations,
    reserve_operational_budget,
)
from app.modules.concierge.schemas import JourneyCanvasState, ModifyItineraryInput
from app.modules.demo_planning.schemas import ReferenceResult
from app.modules.discovery_survey.taxonomy import audit_taxonomy
from app.modules.email.templates import TEMPLATE_VERSION as EMAIL_TEMPLATE_VERSION
from app.modules.email.templates import render_email_template
from app.modules.service_commerce.travel_pack import (
    TEMPLATE_VERSION as DOSSIER_TEMPLATE_VERSION,
)
from app.modules.service_commerce.travel_pack import pack_html


def _has_disposable_db() -> bool:
    return bool(os.environ.get("ADORA_DISPOSABLE_TOKEN"))


async def _bootstrap_confirmed_survey(
    client: httpx.AsyncClient,
    *,
    cluster_id: str,
    origin: str,
    duration_kind: str,
    days: int,
    budget_vnd: int,
    pick_count: int,
) -> tuple[dict, dict[str, str], dict]:
    r0 = await client.post("/api/v1/discovery-surveys", json={"ai_consent": False})
    assert r0.status_code == 201, r0.text
    sv = r0.json()
    hdr = {"X-Adora-Survey-Guest": sv["guest_token"]}
    r1 = await client.patch(
        f"/api/v1/discovery-surveys/{sv['id']}/stages",
        headers=hdr,
        json={
            "stage": "profile",
            "emotional_answers": {
                "mood_tags": ["need_calm"],
                "desired_outcome_tags": ["cultural_depth"],
                "meaningful_tags": ["unhurried_pace"],
            },
            "destination_preferences": {
                "category_codes": ["historical_sites", "mountains_highlands"],
                "strict_category_match": False,
            },
            "travel_profile": {
                "companions": "couple" if duration_kind != "half_day" else "solo",
                "travelers": 2 if duration_kind != "half_day" else 1,
                "departure_origin": origin,
                "duration_kind": duration_kind,
                "days": days,
                "flexible_dates": True,
                "total_budget_vnd": budget_vnd,
                "budget_scope": "total_group",
                "review_importance": "medium",
                "mobility_preferences": "standard",
                "pace": "balanced",
                "avoid_flight": duration_kind == "half_day",
            },
        },
    )
    assert r1.status_code == 200, r1.text
    r2 = await client.post(
        f"/api/v1/discovery-surveys/{sv['id']}/complete",
        headers=hdr,
        json={"ai_consent": False},
    )
    assert r2.status_code == 200, r2.text
    r3 = await client.post(
        f"/api/v1/discovery-surveys/{sv['id']}/select-destination",
        headers=hdr,
        json={"destination_id": cluster_id},
    )
    assert r3.status_code == 200, r3.text
    r4 = await client.get(f"/api/v1/discovery-surveys/{sv['id']}/activities", headers=hdr)
    assert r4.status_code == 200, r4.text
    acts = r4.json()["activities"]
    chosen = [a["entity_id"] for a in acts[:pick_count]]
    r5 = await client.put(
        f"/api/v1/discovery-surveys/{sv['id']}/select-activities",
        headers=hdr,
        json={"activity_ids": chosen},
    )
    assert r5.status_code == 200, r5.text
    r6 = await client.post(
        f"/api/v1/discovery-surveys/{sv['id']}/confirm-and-compose",
        headers=hdr,
        json={"confirm_selections": True},
    )
    assert r6.status_code == 200, r6.text
    return sv, hdr, {"composed": r6.json(), "all_activities": acts, "chosen_ids": chosen}


@pytest.mark.skipif(not _has_disposable_db(), reason="Requires attested disposable PE-01 database")
async def test_j01_minimal_change_proposals_stale_and_auth_guards(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
) -> None:
    """J-01: Verify minimal-change preservation, structured diffs, stale & repeat confirm 409,
    atomic survey snapshot sync, and cross-account authorization."""
    sv, _sv_hdr, bundle = await _bootstrap_confirmed_survey(
        api_client,
        cluster_id="cluster:dalat",
        origin="SGN",
        duration_kind="multi_day",
        days=3,
        budget_vnd=16_000_000,
        pick_count=3,
    )
    composed = bundle["composed"]
    chosen_ids: list[str] = bundle["chosen_ids"]
    all_acts: list[dict] = bundle["all_activities"]
    conv_id = composed["conversation_id"]
    conv_token = composed["composition"]["conversation_guest_token"]
    conv_hdr = {"X-Adora-Concierge-Guest": conv_token}

    # 1. Request 3 -> 4 days via Concierge: MUST preserve exact 3 selected stops (NEVER jump to 12!)
    r_msg = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/messages",
        headers=conv_hdr,
        json={
            "content": "Đổi giúp mình sang lịch trình 4 ngày nhé",
            "client_request_key": f"j01-dur-{uuid4().hex[:8]}",
        },
    )
    assert r_msg.status_code == 200, r_msg.text
    conv_after_msg = r_msg.json()
    pending = [p for p in conv_after_msg["canvas"]["pending_proposals"] if p["status"] == "pending"]
    assert len(pending) == 1
    prop = pending[0]
    diff = prop["before_after_diff"]
    assert diff is not None
    assert diff["duration_before_days"] == 3
    assert diff["duration_after_days"] == 4
    assert len(diff["retained_activities"]) == 3
    assert {a["entity_id"] for a in diff["retained_activities"]} == set(chosen_ids)
    assert diff["added_activities"] == []
    assert diff["removed_activities"] == []

    # 2. Cross-account / wrong guest token MUST be rejected on /confirm and /dismiss
    wrong_hdr = {"X-Adora-Concierge-Guest": "invalid-guest-token-for-other-user"}
    r_unauth_confirm = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/proposals/{prop['id']}/confirm",
        headers=wrong_hdr,
    )
    assert r_unauth_confirm.status_code in {401, 403, 404}
    r_unauth_dismiss = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/proposals/{prop['id']}/dismiss",
        headers=wrong_hdr,
    )
    assert r_unauth_dismiss.status_code in {401, 403, 404}

    # 3. Direct minimal-change unit checks on reorder, replace 1, add 1, remove 1, transport switch
    knowledge = get_cached_knowledge()
    base_canvas = JourneyCanvasState.model_validate(conv_after_msg["canvas"])
    extra_id = next(a["entity_id"] for a in all_acts if a["entity_id"] not in set(chosen_ids))

    # 3a. Replace 1 activity changes ONLY that 1 activity
    c_rep = JourneyCanvasState.model_validate(base_canvas.model_dump(mode="json"))
    out_rep = apply_minimal_change_modification(
        ModifyItineraryInput(
            replace_activity_old_id=chosen_ids[0], replace_activity_new_id=extra_id
        ),
        c_rep,
        knowledge,
        set(),
    )
    assert out_rep.ok
    diff_rep = build_proposal_before_after_diff(base_canvas, c_rep)
    assert [a.entity_id for a in diff_rep.removed_activities] == [chosen_ids[0]]
    assert [a.entity_id for a in diff_rep.added_activities] == [extra_id]
    assert {a.entity_id for a in diff_rep.retained_activities} == set(chosen_ids[1:])

    # 3b. Add 1 activity identifies only the addition
    c_add = JourneyCanvasState.model_validate(base_canvas.model_dump(mode="json"))
    out_add = apply_minimal_change_modification(
        ModifyItineraryInput(add_activity_ids=[extra_id]), c_add, knowledge, set()
    )
    assert out_add.ok
    diff_add = build_proposal_before_after_diff(base_canvas, c_add)
    assert [a.entity_id for a in diff_add.added_activities] == [extra_id]
    assert len(diff_add.retained_activities) == 3

    # 3c. Transport switch keeps all 3 activities intact and computes cost/time delta
    cur_mode = base_canvas.selected_transport.mode if base_canvas.selected_transport else "flight"
    target_mode = "coach" if cur_mode == "flight" else "flight"
    c_tr = JourneyCanvasState.model_validate(base_canvas.model_dump(mode="json"))
    out_tr = apply_minimal_change_modification(
        ModifyItineraryInput(preferred_transport_mode=target_mode), c_tr, knowledge, set()
    )
    assert out_tr.ok
    diff_tr = build_proposal_before_after_diff(base_canvas, c_tr)
    assert diff_tr.added_activities == [] and diff_tr.removed_activities == []
    assert len(diff_tr.retained_activities) == 3
    assert diff_tr.transport_change_vi is not None

    # 4. Confirm the 3 -> 4 day proposal atomically
    r_confirm = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/proposals/{prop['id']}/confirm",
        headers=conv_hdr,
    )
    assert r_confirm.status_code == 200, r_confirm.text
    conv_confirmed = r_confirm.json()
    assert conv_confirmed["canvas"]["preferences"]["days"] == 4
    confirmed_stops = [
        v["place"]["id"]
        for d in conv_confirmed["canvas"]["composition"]["days"]
        for v in d["visits"]
    ]
    assert set(confirmed_stops) == set(chosen_ids)
    assert len(confirmed_stops) == 3

    # Verify atomic commercial-selection sync on DiscoverySurvey
    survey_row = await db_session.scalar(
        select(DiscoverySurvey).where(DiscoverySurvey.id == sv["id"])
    )
    assert survey_row is not None
    assert survey_row.commercial_selection is not None
    assert survey_row.commercial_selection["days"] == 4

    # 5. Repeated confirmation MUST return 409 Conflict
    r_repeat = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/proposals/{prop['id']}/confirm",
        headers=conv_hdr,
    )
    assert r_repeat.status_code == 409

    # 6. Stale proposal rejection: create proposal #2 (4 -> 5 days), mutate workspace directly,
    #    then confirming stale proposal #2 MUST return 409 Conflict!
    r_msg2 = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/messages",
        headers=conv_hdr,
        json={
            "content": "Tăng giúp mình lên 5 ngày nhé",
            "client_request_key": f"j01-stale-{uuid4().hex[:8]}",
        },
    )
    assert r_msg2.status_code == 200, r_msg2.text
    conv_m2 = r_msg2.json()
    prop2 = next(p for p in conv_m2["canvas"]["pending_proposals"] if p["status"] == "pending")
    r_ws = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/workspace",
        headers=conv_hdr,
        json={"expected_revision": conv_m2["revision"], "pace": "slow"},
    )
    assert r_ws.status_code == 200, r_ws.text
    r_stale = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/proposals/{prop2['id']}/confirm",
        headers=conv_hdr,
    )
    assert r_stale.status_code == 409

    ev_dir = os.environ.get("ADORA_V2104_EVIDENCE_DIR")
    if ev_dir:
        out = Path(ev_dir) / "verification" / "j01-concierge-proposal-verification.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(
                {
                    "duration_change_3_to_4_stops_preserved": len(confirmed_stops),
                    "exact_selected_ids": chosen_ids,
                    "before_after_diff": diff,
                    "replace_one_diff": diff_rep.model_dump(mode="json"),
                    "add_one_diff": diff_add.model_dump(mode="json"),
                    "transport_switch_diff": diff_tr.model_dump(mode="json"),
                    "repeat_confirm_status": r_repeat.status_code,
                    "stale_revision_confirm_status": r_stale.status_code,
                    "cross_account_confirm_status": r_unauth_confirm.status_code,
                    "cross_account_dismiss_status": r_unauth_dismiss.status_code,
                    "survey_commercial_snapshot_synced_days": 4,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )


@pytest.mark.skipif(not _has_disposable_db(), reason="Requires attested disposable PE-01 database")
async def test_j02_half_day_duration_invariant_and_conflict(
    api_client: httpx.AsyncClient,
) -> None:
    """J-02: Verify explicit 240-minute half-day time budget, actionable 409 conflict on overflow,
    half-day local mobility cap (never full-day charge), and 'Nửa ngày' Travel Dossier output."""
    r0 = await api_client.post("/api/v1/discovery-surveys", json={"ai_consent": False})
    assert r0.status_code == 201
    sv = r0.json()
    hdr = {"X-Adora-Survey-Guest": sv["guest_token"]}
    await api_client.patch(
        f"/api/v1/discovery-surveys/{sv['id']}/stages",
        headers=hdr,
        json={
            "stage": "profile",
            "emotional_answers": {"mood_tags": ["curious"]},
            "destination_preferences": {"category_codes": ["art_culture", "historical_sites"]},
            "travel_profile": {
                "companions": "solo",
                "travelers": 1,
                "departure_origin": "HAN",
                "duration_kind": "half_day",
                "days": 1,
                "flexible_dates": True,
                "total_budget_vnd": 1_000_000,
                "budget_scope": "total_group",
                "review_importance": "low",
                "mobility_preferences": "standard",
                "pace": "balanced",
                "avoid_flight": True,
            },
        },
    )
    await api_client.post(
        f"/api/v1/discovery-surveys/{sv['id']}/complete", headers=hdr, json={"ai_consent": False}
    )
    await api_client.post(
        f"/api/v1/discovery-surveys/{sv['id']}/select-destination",
        headers=hdr,
        json={"destination_id": "cluster:hanoi"},
    )
    r_acts = await api_client.get(f"/api/v1/discovery-surveys/{sv['id']}/activities", headers=hdr)
    acts = r_acts.json()["activities"]
    # Three visits of 75 minutes are 225 minutes before any travel or pause: more than 240 in all.
    museums = [a["entity_id"] for a in acts if a["estimated_visit_minutes"] == 75][:3]
    assert len(museums) == 3
    await api_client.put(
        f"/api/v1/discovery-surveys/{sv['id']}/select-activities",
        headers=hdr,
        json={"activity_ids": museums},
    )
    r_overflow = await api_client.post(
        f"/api/v1/discovery-surveys/{sv['id']}/confirm-and-compose",
        headers=hdr,
        json={"confirm_selections": True},
    )
    assert r_overflow.status_code == 409, r_overflow.text

    # Now pick 2 museums (150 min visit + travel + 30 min buffer <= 240 min) -> succeeds!
    valid_two = museums[:2]
    await api_client.put(
        f"/api/v1/discovery-surveys/{sv['id']}/select-activities",
        headers=hdr,
        json={"activity_ids": valid_two},
    )
    r_ok = await api_client.post(
        f"/api/v1/discovery-surveys/{sv['id']}/confirm-and-compose",
        headers=hdr,
        json={"confirm_selections": True},
    )
    assert r_ok.status_code == 200, r_ok.text
    composed = r_ok.json()
    comm = composed["commercial_selection"]
    assert comm["duration_kind"] == "half_day"
    assert comm["duration_label_vi"] == "Nửa ngày"
    assert comm["time_budget_minutes"] == 240
    assert comm["accommodation"]["nights"] == 0
    # Half-day local mobility MUST NOT equal full-day 700,000 VND
    assert comm["local_transport"]["estimated_total_vnd"] <= 350_000

    # Verify Travel Dossier HTML renders "Nửa ngày" and template v4
    ref_res = ReferenceResult.model_validate(composed["composition"]["reference_result"])
    html_doc = pack_html(
        ref_res,
        {
            "order_id": str(uuid4()),
            "transaction_id": "SIM-HALF-DAY",
            "journey_id": composed["conversation_id"],
            "journey_revision": 1,
            "timestamp": datetime.now(UTC).isoformat(),
            "amount_vnd": 100_000,
            "service_name": "ADORA Travel Planning Dossier (DEMO)",
        },
    )
    assert "Nửa ngày" in html_doc
    assert DOSSIER_TEMPLATE_VERSION == "adora-personal-dossier-v4"
    assert DOSSIER_TEMPLATE_VERSION in html_doc
    assert "Hành trình nửa ngày không phát sinh lưu trú qua đêm." in html_doc

    ev_dir = os.environ.get("ADORA_V2104_EVIDENCE_DIR")
    if ev_dir:
        out = Path(ev_dir) / "verification" / "j02-half-day-duration-verification.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(
                {
                    "half_day_time_budget_minutes": 240,
                    "invalid_3_museums_status": r_overflow.status_code,
                    "valid_2_museums_status": r_ok.status_code,
                    "commercial_duration_kind": comm["duration_kind"],
                    "commercial_duration_label_vi": comm["duration_label_vi"],
                    "commercial_nights": comm["accommodation"]["nights"],
                    "commercial_local_transport_vnd": comm["local_transport"][
                        "estimated_total_vnd"
                    ],
                    "dossier_template_version": DOSSIER_TEMPLATE_VERSION,
                    "dossier_contains_nua_ngay": "Nửa ngày" in html_doc,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )


@pytest.mark.skipif(not _has_disposable_db(), reason="Requires attested disposable PE-01 database")
async def test_v2104_gemini_operational_safety_thinking_and_crash_recovery(
    db_session: AsyncSession,
) -> None:
    """Audit thinking-token billing, non-release on ambiguous post-transport failure,
    and stale reservation crash recovery."""
    settings = Settings(
        gemini_enabled=True,
        gemini_profile_mode="operational",
        gemini_operational_enabled=True,
        gemini_api_key="test-placeholder-key-never-sent",  # type: ignore[arg-type]
        gemini_planner_model="gemini-3.5-flash-lite",
        gemini_fast_model="gemini-3.5-flash-lite",
        gemini_daily_budget_usd=0.50,
        gemini_monthly_budget_usd=5.00,
        gemini_max_requests_per_day=100,
        gemini_max_tokens_per_request=4096,
        gemini_customer_rpm_limit=6,
        gemini_app_rpm_limit=20,
    )
    key1 = f"v2104-think-{uuid4().hex[:8]}"
    await reserve_operational_budget(
        db_session,
        settings,
        reservation_key=key1,
        actor_key="anon-actor-1",
        operation="concierge_turn",
        estimated_input_tokens=600,
        max_output_tokens=500,
    )
    rec1 = await reconcile_operational_budget(
        db_session,
        key1,
        status="completed",
        actual_input_tokens=500,
        actual_output_tokens=200,
        actual_thinking_tokens=300,  # Billed at output rate -> total output = 500
        http_status=200,
        latency_ms=420,
    )
    assert rec1 is not None
    assert rec1.actual_output_tokens == 500
    assert rec1.actual_cost_microusd == 1400  # (500*0.30 + 500*2.50)/1e6 * 1e6 = 1400 microUSD

    # Ambiguous post-transport failure MUST NEVER release reservation to 0
    key2 = f"v2104-ambig-{uuid4().hex[:8]}"
    res2 = await reserve_operational_budget(
        db_session,
        settings,
        reservation_key=key2,
        actor_key="anon-actor-1",
        operation="concierge_turn",
        estimated_input_tokens=600,
        max_output_tokens=500,
    )
    rec2 = await reconcile_operational_budget(
        db_session,
        key2,
        status="released_pre_transport",
        transport_dispatched=True,
        error_code="ai_timeout_usage_unknown",
    )
    assert rec2 is not None
    assert rec2.status == "failed_unknown"
    assert rec2.actual_cost_microusd is None  # Keeps reserved_cost_microusd counted!
    assert res2.reserved_cost_microusd > 0

    # Stale reservation crash recovery
    key3 = f"v2104-stale-{uuid4().hex[:8]}"
    await reserve_operational_budget(
        db_session,
        settings,
        reservation_key=key3,
        actor_key="anon-actor-2",
        operation="survey_normalize",
        estimated_input_tokens=400,
        max_output_tokens=400,
    )
    await db_session.execute(
        update(AiOperationalUsage)
        .where(AiOperationalUsage.reservation_key == key3)
        .values(created_at=datetime.now(UTC) - timedelta(seconds=600))
    )
    recovered = await recover_stale_reservations(db_session, stale_after_seconds=180)
    assert recovered >= 1
    row3 = await db_session.scalar(
        select(AiOperationalUsage).where(AiOperationalUsage.reservation_key == key3)
    )
    assert row3 is not None and row3.status == "failed_unknown"
    status_now = await evaluate_operational_status(db_session, settings)
    assert status_now.daily_requests_used >= 3
    assert status_now.daily_spend_usd > 0


def test_v2104_editorial_templates_and_taxonomy_audit() -> None:
    """Verify v1.1.0 email templates contain zero banned AI slop and taxonomy audit is grounded."""
    assert EMAIL_TEMPLATE_VERSION == "adora-email-v1.2.0"
    rendered = render_email_template(
        "welcome_verified",
        {"recipient_name": "Minh Anh", "app_url": "https://adora.example/discover"},
    )
    assert rendered.template_version == "adora-email-v1.2.0"
    banned = ("hành trình độc bản", "chạm đến cảm xúc", "chữa lành tâm hồn", "kiến tạo trải nghiệm")
    for phrase in banned:
        assert phrase not in rendered.html_content.lower()
        assert phrase not in rendered.text_content.lower()

    if os.environ.get("ADORA_DEMO_KNOWLEDGE_WORKSPACE"):
        os.environ.setdefault("ADORA_DEMO_REFERENCE_ENABLED", "true")
        audit = audit_taxonomy(get_cached_knowledge())
        by_code = {c.code: c for c in audit.categories}
        assert by_code["waterfalls"].itinerary_ready_count >= 5
        assert by_code["beaches_islands"].itinerary_ready_count >= 8
        assert by_code["traditional_villages"].itinerary_ready_count >= 14
        assert by_code["camping"].itinerary_ready_count == 0
        assert by_code["camping"].coverage_status == "unavailable_in_current_dataset"
