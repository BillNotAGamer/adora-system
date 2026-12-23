"""ADORA V2.1-03 comprehensive acceptance, constraint, and operational Gemini budget tests.

Covers:
- Live-audited taxonomy & honest coverage (waterfalls/camping = 0 verified records)
- All 12 mandatory acceptance scenarios (A through L)
- Hard invariant: zero itinerary composition before explicit customer confirmation
- Duration overflow conflict detection without silently dropping customer-selected activities
- Contextual Concierge proposal confirmation guard (confirm & dismiss)
- Durable PostgreSQL Gemini operational budget accounting, fail-closed checks, and concurrency
"""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest

from app.core.config import Settings, get_settings
from app.infrastructure.database import AsyncSessionFactory
from app.main import app
from app.modules.atelier.ai_provider import AIError
from app.modules.concierge.operational_budget import (
    evaluate_operational_status,
    reconcile_operational_budget,
    reserve_operational_budget,
)
from app.modules.demo_planning.dataset import verified_document
from app.modules.demo_planning.knowledge import load_verified
from app.modules.demo_planning.regions import READY
from tests.verified_accounts import mark_email_verified

pytestmark = pytest.mark.asyncio


def _has_disposable_db() -> bool:
    url = os.environ.get("DATABASE_URL") or os.environ.get("ADORA_DATABASE_URL") or ""
    return "adora_pe01_" in url


@pytest.fixture
async def api_client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
        yield client


@pytest.mark.skipif(not _has_disposable_db(), reason="Requires attested disposable PE-01 database")
async def test_v2_1_03_taxonomy_audit_and_honest_coverage(
    api_client: httpx.AsyncClient,
) -> None:
    resp = await api_client.get("/api/v1/discovery-surveys/taxonomy")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    attractions = load_verified().places.values()
    listed = len(load_verified().published) + 155 - len(verified_document()["supersedes"])
    assert data["total_national_discovery_refs"] == listed
    assert data["total_activity_refs"] == len(attractions)
    assert set(data["itinerary_ready_clusters"]) == set(READY)

    by_code = {c["code"]: c for c in data["categories"]}
    assert by_code["historical_sites"]["coverage_status"] == "itinerary_ready"
    assert by_code["historical_sites"]["itinerary_ready_count"] >= 40
    assert by_code["art_culture"]["coverage_status"] == "itinerary_ready"
    assert by_code["art_culture"]["itinerary_ready_count"] >= 15
    assert by_code["entertainment"]["coverage_status"] == "itinerary_ready"
    assert by_code["entertainment"]["itinerary_ready_count"] >= 3
    # Waterfalls and beaches come from reviewed places;
    # camping genuinely has 0 records and stays truthfully unavailable.
    assert by_code["waterfalls"]["coverage_status"] == "itinerary_ready"
    assert by_code["waterfalls"]["itinerary_ready_count"] >= 5
    assert by_code["beaches_islands"]["itinerary_ready_count"] >= 4
    assert by_code["camping"]["coverage_status"] == "unavailable_in_current_dataset"
    assert by_code["camping"]["itinerary_ready_count"] == 0


@pytest.mark.skipif(not _has_disposable_db(), reason="Requires attested disposable PE-01 database")
async def test_v2_1_03_mandatory_acceptance_scenarios_a_to_l(
    api_client: httpx.AsyncClient,
    database_connection: Any,
) -> None:
    del database_connection
    evidence: dict[str, Any] = {}

    async def _create_and_complete(
        *,
        emotional: dict[str, Any],
        prefs: dict[str, Any],
        profile: dict[str, Any],
        ai_consent: bool = False,
    ) -> tuple[dict[str, Any], dict[str, str]]:
        r_create = await api_client.post("/api/v1/discovery-surveys", json={"ai_consent": False})
        assert r_create.status_code == 201, r_create.text
        created = r_create.json()
        sid = created["id"]
        token = created["guest_token"]
        assert token
        hdrs = {"X-Adora-Survey-Guest": token}

        # Updating stages MUST NOT generate any recommendations or itinerary yet
        r_stage = await api_client.patch(
            f"/api/v1/discovery-surveys/{sid}/stages",
            headers=hdrs,
            json={
                "stage": "profile",
                "emotional_answers": emotional,
                "destination_preferences": prefs,
                "travel_profile": profile,
            },
        )
        assert r_stage.status_code == 200, r_stage.text
        staged = r_stage.json()
        assert staged["recommendation_snapshot"] is None
        assert staged["composed_conversation_id"] is None

        # Attempting to compose before explicit survey completion must fail (409)
        r_early = await api_client.post(
            f"/api/v1/discovery-surveys/{sid}/confirm-and-compose",
            headers=hdrs,
            json={"confirm_selections": True},
        )
        assert r_early.status_code == 409

        r_comp = await api_client.post(
            f"/api/v1/discovery-surveys/{sid}/complete",
            headers=hdrs,
            json={"ai_consent": ai_consent},
        )
        assert r_comp.status_code == 200, r_comp.text
        return r_comp.json(), hdrs

    # Scenario A — Couple seeking relaxation and nature
    sv_a, hdr_a = await _create_and_complete(
        emotional={
            "mood_text": "Muốn rời phố ồn ào để thư giãn chậm rãi bên nhau",
            "mood_tags": ["need_calm", "celebrate"],
            "desired_outcome_text": "Nghỉ ngơi giữa thiên nhiên yên tĩnh",
            "desired_outcome_tags": ["recharge", "scenic_nature"],
            "meaningful_text": "Nhịp đi thong thả, có nhiều khoảng lặng",
            "meaningful_tags": ["unhurried_pace", "nature_views"],
        },
        prefs={
            "category_codes": ["mountains_highlands", "forests_parks", "resort_relaxation"],
            "strict_category_match": False,
        },
        profile={
            "companions": "couple",
            "travelers": 2,
            "departure_origin": "SGN",
            "duration_kind": "multi_day",
            "days": 3,
            "flexible_dates": True,
            "total_budget_vnd": 12_000_000,
            "budget_scope": "total_group",
            "review_importance": "high",
            "mobility_preferences": "standard",
            "pace": "slow",
            "avoid_flight": False,
        },
    )
    cands_a = sv_a["recommendation_snapshot"]["candidates"]
    assert cands_a and cands_a[0]["destination_id"] == "cluster:dalat"
    assert sv_a["composed_conversation_id"] is None
    evidence["A_couple_relaxation_nature"] = {
        "survey_id": sv_a["id"],
        "top_destination_id": cands_a[0]["destination_id"],
        "score": cands_a[0]["match_score"],
        "reasons": cands_a[0]["match_reasons"],
        "itinerary_generated_before_confirm": False,
    }

    # Scenario B — Family seeking entertainment and suitable activities
    sv_b, _ = await _create_and_complete(
        emotional={
            "mood_text": "Gia đình muốn đi chơi vui vẻ cuối tuần",
            "mood_tags": ["family_bonding"],
            "desired_outcome_text": "Trải nghiệm giải trí đa dạng cho cả nhà",
            "desired_outcome_tags": ["fun_variety"],
            "meaningful_text": "Kỷ niệm vui cùng gia đình",
            "meaningful_tags": ["shared_memories"],
        },
        prefs={
            "category_codes": ["entertainment", "beaches_islands"],
            "strict_category_match": False,
        },
        profile={
            "companions": "family",
            "travelers": 4,
            "departure_origin": "SGN",
            "duration_kind": "multi_day",
            "days": 3,
            "flexible_dates": True,
            "total_budget_vnd": 25_000_000,
            "budget_scope": "total_group",
            "review_importance": "medium",
            "mobility_preferences": "standard",
            "pace": "balanced",
            "avoid_flight": False,
        },
    )
    cands_b = sv_b["recommendation_snapshot"]["candidates"]
    # The whole country competes now: first comes a place with both fun parks and beaches.
    assert cands_b
    assert set(cands_b[0]["matched_categories"]) == {"entertainment", "beaches_islands"}
    evidence["B_family_entertainment"] = {
        "survey_id": sv_b["id"],
        "top_destination_id": cands_b[0]["destination_id"],
        "score": cands_b[0]["match_score"],
        "reasons": cands_b[0]["match_reasons"],
    }

    # Scenario C — Solo traveler interested in culture and discovery
    sv_c, _ = await _create_and_complete(
        emotional={
            "mood_text": "Đi một mình để tìm hiểu lịch sử, bảo tàng và văn hóa",
            "mood_tags": ["curious"],
            "desired_outcome_text": "Hiểu sâu kiến trúc và di sản",
            "desired_outcome_tags": ["cultural_depth"],
            "meaningful_text": "Khám phá các bảo tàng và di tích lịch sử",
            "meaningful_tags": ["architecture_stories"],
        },
        prefs={
            "category_codes": ["historical_sites", "art_culture", "architecture_heritage"],
            "strict_category_match": False,
        },
        profile={
            "companions": "solo",
            "travelers": 1,
            "departure_origin": "SGN",
            "duration_kind": "multi_day",
            "days": 3,
            "flexible_dates": True,
            "total_budget_vnd": 8_000_000,
            "budget_scope": "per_person",
            "review_importance": "low",
            "mobility_preferences": "standard",
            "pace": "balanced",
            "avoid_flight": False,
        },
    )
    cands_c = sv_c["recommendation_snapshot"]["candidates"]
    # Saigon's own museums win on distance from SGN; the capital is still among the suggestions.
    assert cands_c and set(cands_c[0]["matched_categories"]) >= {"historical_sites", "art_culture"}
    assert "cluster:hanoi" in {c["destination_id"] for c in cands_c}
    evidence["C_solo_culture_discovery"] = {
        "survey_id": sv_c["id"],
        "top_destination_id": cands_c[0]["destination_id"],
        "score": cands_c[0]["match_score"],
        "reasons": cands_c[0]["match_reasons"],
    }

    # Scenario D — Budget-constrained short-duration (half-day from HAN, 1,000,000 VND)
    sv_d, hdr_d = await _create_and_complete(
        emotional={"mood_tags": ["curious"], "desired_outcome_tags": ["local_rhythm"]},
        prefs={"category_codes": ["historical_sites"], "strict_category_match": False},
        profile={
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
            "pace": "slow",
            "avoid_flight": True,
        },
    )
    cands_d = sv_d["recommendation_snapshot"]["candidates"]
    # Half a day from Hà Nội only reaches the city itself and its nearby countryside.
    assert cands_d[0]["destination_id"] == "cluster:hanoi"
    assert {c["destination_id"] for c in cands_d} <= {"cluster:hanoi", "cluster:hanoi-ngoaithanh"}
    assert len(sv_d["recommendation_snapshot"]["filtered_out_reasons"]) >= 2
    r_sel_d = await api_client.post(
        f"/api/v1/discovery-surveys/{sv_d['id']}/select-destination",
        headers=hdr_d,
        json={"destination_id": "cluster:hanoi"},
    )
    assert r_sel_d.status_code == 200
    r_acts_d = await api_client.get(
        f"/api/v1/discovery-surveys/{sv_d['id']}/activities", headers=hdr_d
    )
    assert r_acts_d.status_code == 200
    short = [a for a in r_acts_d.json()["activities"] if a["estimated_visit_minutes"] <= 60]
    acts_d = [a["entity_id"] for a in short[:2]]
    assert len(acts_d) == 2
    r_pick_d = await api_client.put(
        f"/api/v1/discovery-surveys/{sv_d['id']}/select-activities",
        headers=hdr_d,
        json={"activity_ids": acts_d},
    )
    assert r_pick_d.status_code == 200
    r_comp_d = await api_client.post(
        f"/api/v1/discovery-surveys/{sv_d['id']}/confirm-and-compose",
        headers=hdr_d,
        json={"confirm_selections": True},
    )
    assert r_comp_d.status_code == 200, r_comp_d.text
    comp_d = r_comp_d.json()
    assert comp_d["conversation_id"]
    comp_d_days = comp_d["composition"]["reference_result"]["days"]
    assert len(comp_d_days) == 1
    comp_d_stop_ids = [v["place"]["id"] for d in comp_d_days for v in d["visits"]]
    assert set(comp_d_stop_ids) == set(acts_d)
    evidence["D_budget_short_duration"] = {
        "survey_id": sv_d["id"],
        "matched_ids": [c["destination_id"] for c in cands_d],
        "filtered_out_count": len(sv_d["recommendation_snapshot"]["filtered_out_reasons"]),
        "half_day_composed_conversation_id": comp_d["conversation_id"],
        "half_day_selected_activity_ids": acts_d,
        "half_day_composed_stop_ids": comp_d_stop_ids,
    }

    # Scenario E — Discovery-only destination (insufficient itinerary depth)
    disc_highlights = sv_a["recommendation_snapshot"]["discovery_only_highlights"]
    assert disc_highlights, "Expected nationwide GeoNames discovery-only highlights"
    disc_only_id = disc_highlights[0]["destination_id"]
    assert disc_highlights[0]["itinerary_ready"] is False
    r_sel_e = await api_client.post(
        f"/api/v1/discovery-surveys/{sv_a['id']}/select-destination",
        headers=hdr_a,
        json={"destination_id": disc_only_id},
    )
    assert r_sel_e.status_code == 200
    r_act_e = await api_client.get(
        f"/api/v1/discovery-surveys/{sv_a['id']}/activities", headers=hdr_a
    )
    assert r_act_e.status_code == 200
    assert r_act_e.json()["itinerary_ready"] is False
    assert r_act_e.json()["activities"] == []
    r_comp_e = await api_client.post(
        f"/api/v1/discovery-surveys/{sv_a['id']}/confirm-and-compose",
        headers=hdr_a,
        json={"confirm_selections": True},
    )
    assert r_comp_e.status_code == 422
    evidence["E_discovery_only_insufficient_depth"] = {
        "destination_id": disc_only_id,
        "itinerary_ready": False,
        "compose_rejected_status": r_comp_e.status_code,
    }

    # Scenario F — No matching results under strict constraints (waterfalls + camping)
    sv_f, hdr_f = await _create_and_complete(
        emotional={"mood_tags": ["tired_city"]},
        prefs={"category_codes": ["waterfalls", "camping"], "strict_category_match": True},
        profile={
            "companions": "friends",
            "travelers": 3,
            "departure_origin": "SGN",
            "duration_kind": "multi_day",
            "days": 3,
            "flexible_dates": True,
            "total_budget_vnd": 200_000,
            "budget_scope": "total_group",
            "review_importance": "medium",
            "mobility_preferences": "standard",
            "pace": "balanced",
            "avoid_flight": False,
        },
    )
    assert sv_f["recommendation_snapshot"]["candidates"] == []
    assert sv_f["recommendation_snapshot"]["empty_state_message_vi"]
    why = sv_f["recommendation_snapshot"]["filtered_out_reasons"]
    assert why and {r["reason_code"] for r in why} == {"strict_category_unmatched"}
    evidence["F_no_matching_results"] = {
        "survey_id": sv_f["id"],
        "candidate_count": 0,
        "empty_state_message_vi": sv_f["recommendation_snapshot"]["empty_state_message_vi"],
    }

    # Scenario G — Customer modifies survey answers and receives updated recommendations
    r_mod = await api_client.patch(
        f"/api/v1/discovery-surveys/{sv_f['id']}/stages",
        headers=hdr_f,
        json={
            "stage": "profile",
            "destination_preferences": {
                "category_codes": ["historical_sites", "art_culture"],
                "strict_category_match": False,
            },
            "travel_profile": {
                "companions": "couple",
                "travelers": 2,
                "departure_origin": "SGN",
                "duration_kind": "multi_day",
                "days": 2,
                "flexible_dates": True,
                "total_budget_vnd": 15_000_000,
                "budget_scope": "total_group",
                "review_importance": "medium",
                "mobility_preferences": "standard",
                "pace": "slow",
                "avoid_flight": False,
            },
        },
    )
    assert r_mod.status_code == 200
    r_recomp = await api_client.post(
        f"/api/v1/discovery-surveys/{sv_f['id']}/complete",
        headers=hdr_f,
        json={"ai_consent": False},
    )
    assert r_recomp.status_code == 200
    sv_g = r_recomp.json()
    assert len(sv_g["recommendation_snapshot"]["candidates"]) >= 2
    evidence["G_modified_survey_updated_recs"] = {
        "survey_id": sv_g["id"],
        "updated_candidate_ids": [
            c["destination_id"] for c in sv_g["recommendation_snapshot"]["candidates"]
        ],
    }

    # Scenario H — Multi-activity selection, overflow conflict check, then confirmed compose
    r_sel_h = await api_client.post(
        f"/api/v1/discovery-surveys/{sv_g['id']}/select-destination",
        headers=hdr_f,
        json={"destination_id": "cluster:dalat"},
    )
    assert r_sel_h.status_code == 200
    r_acts = await api_client.get(
        f"/api/v1/discovery-surveys/{sv_g['id']}/activities", headers=hdr_f
    )
    assert r_acts.status_code == 200
    acts_payload = r_acts.json()
    assert acts_payload["itinerary_ready"] is True
    dalat = [p for p in load_verified().places.values() if p.cluster == "dalat"]
    assert len(acts_payload["activities"]) == len(dalat)

    # 6 activities for 2-day slow trip (max 4 slots) -> MUST return 409, never silently drop
    too_many_ids = [a["entity_id"] for a in acts_payload["activities"][:6]]
    r_put_over = await api_client.put(
        f"/api/v1/discovery-surveys/{sv_g['id']}/select-activities",
        headers=hdr_f,
        json={"activity_ids": too_many_ids},
    )
    assert r_put_over.status_code == 200
    r_conflict = await api_client.post(
        f"/api/v1/discovery-surveys/{sv_g['id']}/confirm-and-compose",
        headers=hdr_f,
        json={"confirm_selections": True},
    )
    assert r_conflict.status_code == 409
    conflict_detail = (
        r_conflict.json()["error"]["details"]
        if "error" in r_conflict.json()
        else r_conflict.json().get("detail")
    )
    assert conflict_detail is not None

    # Now select 4 valid activities -> confirm & compose succeeds and preserves ALL 4 entity IDs!
    chosen_ids = [a["entity_id"] for a in acts_payload["activities"][:4]]
    r_put_ok = await api_client.put(
        f"/api/v1/discovery-surveys/{sv_g['id']}/select-activities",
        headers=hdr_f,
        json={"activity_ids": chosen_ids},
    )
    assert r_put_ok.status_code == 200
    r_composed = await api_client.post(
        f"/api/v1/discovery-surveys/{sv_g['id']}/confirm-and-compose",
        headers=hdr_f,
        json={"confirm_selections": True},
    )
    assert r_composed.status_code == 200, r_composed.text
    composed = r_composed.json()
    conv_id = composed["conversation_id"]
    conv_guest_token = composed["composition"]["conversation_guest_token"]
    assert conv_guest_token
    composed_stop_ids = [
        v["place"]["id"]
        for d in composed["composition"]["reference_result"]["days"]
        for v in d["visits"]
    ]
    assert set(composed_stop_ids) == set(chosen_ids)
    assert composed["commercial_selection"]["contract_version"] == "adora-commercial-selection-v1"
    assert composed["commercial_selection"]["chargeable_service"]["sku"] == "ADORA-PLANNING-DEMO"
    assert composed["commercial_selection"]["chargeable_service"]["service_fee_vnd"] == 100_000
    evidence["H_selected_activities_and_confirmed_compose"] = {
        "destination_id": "cluster:dalat",
        "overflow_rejected_409": True,
        "confirmed_activity_ids": chosen_ids,
        "composed_stop_ids": composed_stop_ids,
        "conversation_id": conv_id,
        "commercial_contract": composed["commercial_selection"]["contract_version"],
    }

    # Scenario I & J — Contextual Concierge proposal confirmation guard (offline/fallback AI)
    conv_hdr = {"X-Adora-Concierge-Guest": conv_guest_token}
    r_msg = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/messages",
        headers=conv_hdr,
        json={
            "content": "Đổi giúp mình sang lịch trình 4 ngày nhé",
            "client_request_key": f"prop-check-{uuid4().hex[:8]}",
            "ai_consent": True,
        },
    )
    assert r_msg.status_code == 200, r_msg.text
    msg_conv = r_msg.json()
    # Confirmed 2-day itinerary stays unchanged while proposal waits for explicit approval
    assert msg_conv["canvas"]["preferences"]["days"] == 2
    pending = [
        p for p in msg_conv["canvas"].get("pending_proposals", []) if p["status"] == "pending"
    ]
    assert len(pending) == 1
    prop_id = pending[0]["id"]

    # Confirm the proposal explicitly -> now itinerary updates to 4 days!
    r_prop_confirm = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/proposals/{prop_id}/confirm",
        headers=conv_hdr,
    )
    assert r_prop_confirm.status_code == 200, r_prop_confirm.text
    after_confirm = r_prop_confirm.json()
    assert after_confirm["canvas"]["preferences"]["days"] == 4
    evidence["I_concierge_proposal_confirmation"] = {
        "proposal_id": prop_id,
        "days_before_confirm": 2,
        "days_after_explicit_confirm": after_confirm["canvas"]["preferences"]["days"],
    }
    evidence["J_gemini_unavailable_fallback"] = {
        "survey_normalization_source": sv_a["ai_interpreted_profile"]["normalization_source"],
        "concierge_mode": msg_conv["mode"],
        "concierge_provider_status": msg_conv["provider_status"],
    }

    # Scenario K — Anonymous survey -> authentication -> attach -> saved journey
    email = f"v2103.traveler.{uuid4().hex[:8]}@adora-test.dev"
    pw = f"AdoraV2103!{uuid4().hex[:8]}"
    r_reg = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": pw, "display_name": "V2103 Traveler"},
    )
    assert r_reg.status_code == 201, r_reg.text
    await mark_email_verified(email)
    r_login = await api_client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert r_login.status_code == 200, r_login.text
    access_token = r_login.json()["access_token"]
    auth_hdr = {"Authorization": f"Bearer {access_token}"}

    r_attach = await api_client.post(
        f"/api/v1/discovery-surveys/{sv_g['id']}/attach",
        headers={**auth_hdr, **hdr_f},
        json={"confirm_attach": True},
    )
    assert r_attach.status_code == 200, r_attach.text
    assert r_attach.json()["owner_kind"] == "authenticated"

    r_save = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/save-journey",
        headers=auth_hdr,
        json={"title": "Hành trình Đà Lạt từ Khảo sát V2.1-03", "confirm_save": True},
    )
    assert r_save.status_code == 201, r_save.text
    journey_id = r_save.json()["journey_id"]
    evidence["K_anonymous_to_auth_saved_journey"] = {
        "survey_id": sv_g["id"],
        "conversation_id": conv_id,
        "saved_journey_id": journey_id,
    }

    # A newly confirmed survey must save its actual selections without Smart Travel recomposition.
    survey_path = f"/api/v1/discovery-surveys/{sv_a['id']}"
    attached = await api_client.post(
        f"{survey_path}/attach", headers={**auth_hdr, **hdr_a}, json={"confirm_attach": True}
    )
    assert attached.status_code == 200, attached.text
    selected = await api_client.post(
        f"{survey_path}/select-destination",
        headers=auth_hdr,
        json={"destination_id": "cluster:dalat"},
    )
    assert selected.status_code == 200, selected.text
    activities = await api_client.get(f"{survey_path}/activities", headers=auth_hdr)
    one_activity = activities.json()["activities"][0]["entity_id"]
    selection = {"activity_ids": [one_activity]}
    selected_activities = await api_client.put(
        f"{survey_path}/select-activities", headers=auth_hdr, json=selection
    )
    assert selected_activities.status_code == 200, selected_activities.text
    composed = await api_client.post(
        f"{survey_path}/confirm-and-compose",
        headers=auth_hdr,
        json={"confirm_selections": True},
    )
    assert composed.status_code == 200, composed.text
    repeated = await api_client.put(
        f"{survey_path}/select-activities", headers=auth_hdr, json=selection
    )
    assert repeated.status_code == 200, repeated.text
    assert (
        repeated.json()["confirmed_selections_at"]
        == composed.json()["survey"]["confirmed_selections_at"]
    )
    confirmed_id = composed.json()["conversation_id"]
    direct_save = await api_client.post(
        f"/api/v1/concierge/conversations/{confirmed_id}/save-journey",
        headers=auth_hdr,
        json={"title": "Hành trình đã xác nhận", "confirm_save": True},
    )
    assert direct_save.status_code == 201, direct_save.text
    reopened = await api_client.get(
        f"/api/v1/reference-journeys/{direct_save.json()['journey_id']}", headers=auth_hdr
    )
    assert reopened.status_code == 200, reopened.text
    reopened_result = reopened.json()["result"]
    assert reopened_result["request"]["days"] == 3
    assert [visit["place"]["id"] for day in reopened_result["days"] for visit in day["visits"]] == [
        one_activity
    ]
    direct_quote = await api_client.post(
        "/api/v1/service-commerce/quotes",
        headers=auth_hdr,
        json={"journey_id": direct_save.json()["journey_id"], "sku": "ADORA-PLANNING-DEMO"},
    )
    assert direct_quote.status_code == 200, direct_quote.text
    assert direct_quote.json()["claims"]["journey_id"] == direct_save.json()["journey_id"]

    # Scenario L — Completed journey -> existing simulated checkout -> Receipt & Travel Pack PDFs
    r_quote = await api_client.post(
        "/api/v1/service-commerce/quotes",
        headers=auth_hdr,
        json={"journey_id": journey_id, "sku": "ADORA-PLANNING-DEMO"},
    )
    assert r_quote.status_code in (200, 201), r_quote.text
    quote_token = r_quote.json()["quote"]

    r_order = await api_client.post(
        "/api/v1/service-commerce/orders",
        headers=auth_hdr,
        json={
            "quote": quote_token,
            "idempotency_key": f"v2103_ord_{uuid4().hex[:12]}",
            "confirm_demo_order": True,
        },
    )
    assert r_order.status_code in (200, 201), r_order.text
    order_id = r_order.json()["id"]
    assert r_order.json()["amount_vnd"] == 100_000

    r_sim = await api_client.post(
        f"/api/v1/service-commerce/orders/{order_id}/simulations",
        headers=auth_hdr,
        json={
            "outcome": "success",
            "idempotency_key": f"v2103_sim_{uuid4().hex[:12]}",
            "confirm_simulation": True,
        },
    )
    assert r_sim.status_code in (200, 201), r_sim.text
    sim_id = r_sim.json()["id"]
    ev_token = r_sim.json()["event_token"]

    r_done = await api_client.post(
        f"/api/v1/service-commerce/simulations/{sim_id}/complete",
        headers=auth_hdr,
        json={"event_token": ev_token},
    )
    assert r_done.status_code == 200, r_done.text

    r_receipt = await api_client.get(
        f"/api/v1/service-commerce/simulations/{sim_id}/receipt", headers=auth_hdr
    )
    assert r_receipt.status_code == 200 and r_receipt.content.startswith(b"%PDF-")

    r_pack = await api_client.get(
        f"/api/v1/service-commerce/orders/{order_id}/travel-pack", headers=auth_hdr
    )
    assert r_pack.status_code == 200 and r_pack.content.startswith(b"%PDF-")

    evidence["L_checkout_and_documents"] = {
        "order_id": order_id,
        "simulation_id": sim_id,
        "amount_vnd": 100_000,
        "receipt_pdf_bytes": len(r_receipt.content),
        "travel_pack_pdf_bytes": len(r_pack.content),
    }

    evidence_dir = os.environ.get("ADORA_V2103_EVIDENCE_DIR")
    if evidence_dir:
        out_dir = Path(evidence_dir)
        (out_dir / "verification").mkdir(parents=True, exist_ok=True)
        (out_dir / "documents").mkdir(parents=True, exist_ok=True)
        (out_dir / "verification" / "mandatory-scenarios-a-to-l.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (out_dir / "documents" / "demo-receipt-v2103.pdf").write_bytes(r_receipt.content)
        (out_dir / "documents" / "demo-travel-pack-v2103.pdf").write_bytes(r_pack.content)


@pytest.mark.skipif(not _has_disposable_db(), reason="Requires attested disposable PE-01 database")
async def test_v2_1_03_gemini_operational_budget_and_concurrency(
    database_connection: Any,
) -> None:
    del database_connection
    base = get_settings()

    # 1. Fail-closed when operational profile is not explicitly enabled
    disabled_settings = Settings.model_validate(
        {
            **base.model_dump(),
            "gemini_profile_mode": "operational",
            "gemini_enabled": False,
            "gemini_operational_enabled": False,
            "gemini_daily_budget_usd": 0.0,
            "gemini_monthly_budget_usd": 0.0,
            "gemini_max_requests_per_day": 0,
        }
    )
    async with AsyncSessionFactory() as s, s.begin():
        st = await evaluate_operational_status(s, disabled_settings)
        assert st.operational_authorized is False
        with pytest.raises(AIError):
            await reserve_operational_budget(
                s,
                disabled_settings,
                reservation_key=f"failclosed-{uuid4().hex}",
                actor_key="actor-1",
                operation="survey_normalize",
                estimated_input_tokens=400,
                max_output_tokens=200,
            )

    async with AsyncSessionFactory() as s0, s0.begin():
        baseline_status = await evaluate_operational_status(s0, disabled_settings)
    base_used = baseline_status.daily_requests_used
    base_spend = baseline_status.daily_spend_usd

    # 2. Active operational profile with tight daily request cap = base_used + 2 under concurrency
    op_settings = Settings.model_validate(
        {
            **base.model_dump(),
            "gemini_api_key": "synthetic-test-key-not-live-000000000000",
            "gemini_enabled": True,
            "gemini_operational_enabled": True,
            "gemini_profile_mode": "operational",
            "gemini_planner_model": "gemini-3.5-flash-lite",
            "gemini_daily_budget_usd": round(base_spend + 0.05, 4),
            "gemini_monthly_budget_usd": round(base_spend + 1.00, 4),
            "gemini_max_requests_per_day": base_used + 2,
            "gemini_max_tokens_per_request": 4000,
            "gemini_customer_rpm_limit": 10,
            "gemini_app_rpm_limit": 50,
        }
    )

    async def _try_reserve(idx: int) -> str:
        key = f"concurrent-{uuid4().hex[:10]}-{idx}"
        async with AsyncSessionFactory() as session, session.begin():
            try:
                await reserve_operational_budget(
                    session,
                    op_settings,
                    reservation_key=key,
                    actor_key=f"actor-{idx}",
                    operation="concierge_turn",
                    estimated_input_tokens=800,
                    max_output_tokens=400,
                )
                return key
            except AIError as exc:
                return f"ERR:{exc.code}"

    outcomes = await asyncio.gather(*[_try_reserve(i) for i in range(5)])
    reserved_keys = [o for o in outcomes if not o.startswith("ERR:")]
    rejected = [o for o in outcomes if o.startswith("ERR:")]
    # Exactly 2 concurrent reservations succeed; 3 fail closed without overshooting cap=2!
    assert len(reserved_keys) == 2
    assert len(rejected) == 3

    # Reconcile one with measured actual tokens and verify restart-safe status reflects it
    async with AsyncSessionFactory() as s2, s2.begin():
        rec = await reconcile_operational_budget(
            s2,
            reserved_keys[0],
            status="completed",
            actual_input_tokens=600,
            actual_output_tokens=250,
            http_status=200,
            latency_ms=420,
        )
        assert rec is not None and rec.actual_cost_microusd is not None
        post_status = await evaluate_operational_status(s2, op_settings)
        assert post_status.daily_requests_used >= 2
        assert post_status.operational_authorized is False
        assert post_status.reason == "operational_daily_request_cap_reached"
