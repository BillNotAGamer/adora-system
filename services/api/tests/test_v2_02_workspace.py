"""V2-02 tests: dates, narrative guard, editorial overlay, and Workspace mutations."""

from __future__ import annotations

from datetime import date

import pytest

from app.modules.concierge.dates import format_date_vi, resolve_vietnamese_date
from app.modules.concierge.editorial_catalog import (
    OVERLAY_VERSION,
    build_editorial_catalog,
    entry_slug,
    get_destination_detail,
)
from app.modules.concierge.narrative_guard import validate_and_reconcile_narrative
from app.modules.concierge.orchestrator import ConciergeOrchestrator
from app.modules.concierge.schemas import (
    JourneyCanvasState,
    ReorderDayInput,
    ReplaceActivityInput,
    TravelPreferences,
    WorkspaceMutationRequest,
)
from app.modules.concierge.tools import ConciergeToolRegistry
from app.modules.concierge.workspace import (
    WorkspaceValidationError,
    apply_workspace_mutation,
    list_eligible_alternatives,
)
from app.modules.demo_planning.dataset import verified_document
from app.modules.demo_planning.knowledge import load_verified
from app.modules.demo_planning.regions import REGIONS


def _knowledge():
    return load_verified()


# ---------------------------------------------------------------------------
# Section 6D — Relative & explicit Vietnamese date interpretation
# ---------------------------------------------------------------------------


def test_relative_vietnamese_dates_asia_ho_chi_minh():
    ref = date(2026, 11, 18)  # Wednesday

    r_today = resolve_vietnamese_date("Mình muốn đi Đà Lạt hôm nay 3 ngày", reference_date=ref)
    assert r_today.status == "resolved"
    assert r_today.iso_date == "2026-11-18"
    assert format_date_vi("2026-11-18") == "Thứ Tư, 18/11/2026"

    r_tomorrow = resolve_vietnamese_date("Khởi hành ngày mai từ TP.HCM", reference_date=ref)
    assert r_tomorrow.status == "resolved"
    assert r_tomorrow.iso_date == "2026-11-19"

    r_weekend = resolve_vietnamese_date("Cuối tuần này đi Đà Lạt nhé", reference_date=ref)
    assert r_weekend.status == "resolved"
    assert r_weekend.iso_date == "2026-11-21"  # Saturday

    # Ambiguous ranges MUST ask clarification instead of silently picking an arbitrary date
    r_end_month = resolve_vietnamese_date(
        "Cuối tháng này hai vợ chồng đi Hà Nội", reference_date=ref
    )
    assert r_end_month.status == "ambiguous_range"
    assert r_end_month.range_start_iso == "2026-11-24"
    assert r_end_month.range_end_iso == "2026-11-30"
    assert r_end_month.clarification_vi and "24/11/2026" in r_end_month.clarification_vi

    r_next_month = resolve_vietnamese_date("Tháng sau mình muốn đi Đà Nẵng", reference_date=ref)
    assert r_next_month.status == "ambiguous_range"
    assert r_next_month.range_start_iso == "2026-12-01"
    assert r_next_month.range_end_iso == "2026-12-31"


def test_date_year_and_month_boundaries_and_conflicts():
    nye = date(2026, 12, 31)  # Thursday, last day of year
    r_tom = resolve_vietnamese_date("Khởi hành ngày mai nhé", reference_date=nye)
    assert r_tom.status == "resolved"
    assert r_tom.iso_date == "2027-01-01"

    r_next_month = resolve_vietnamese_date("Đầu tháng sau đi Hà Nội", reference_date=nye)
    assert r_next_month.status == "ambiguous_range"
    assert r_next_month.range_start_iso == "2027-01-01"
    assert r_next_month.range_end_iso == "2027-01-10"

    r_last_day = resolve_vietnamese_date("Cuối tháng này đi Đà Lạt", reference_date=nye)
    assert r_last_day.status == "resolved"
    assert r_last_day.iso_date == "2026-12-31"

    # Conflicting explicit dates must ask user to confirm one start date
    r_conflict = resolve_vietnamese_date(
        "Đi ngày 12/12/2026 hay ngày 20/12/2026 nhỉ?", reference_date=date(2026, 11, 30)
    )
    assert r_conflict.status == "conflict"
    assert r_conflict.conflicting_dates == ("2026-12-12", "2026-12-20")
    assert r_conflict.clarification_vi is not None


# ---------------------------------------------------------------------------
# Section 6C — Grounded narrative consistency guard
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_narrative_guard_catches_canvas_mismatches():
    knowledge = _knowledge()
    registry = ConciergeToolRegistry(knowledge)
    _, _, canvas = await registry.execute(
        "compose_itinerary",
        {
            "destination_id_or_cluster": "dalat",
            "origin": "SGN",
            "days": 4,
            "preferred_transport_mode": "coach",
            "avoid_flight": True,
            "pace": "slow",
            "travelers": 2,
        },
        JourneyCanvasState(),
    )
    assert canvas.composition is not None
    assert canvas.selected_transport is not None
    assert canvas.selected_transport.mode == "coach"

    # Consistent concise narrative passes untouched
    good = validate_and_reconcile_narrative(
        "Mình đã cập nhật hành trình Đà Lạt 4 ngày bằng xe khách (mô phỏng) với nhịp chậm. "
        "Bạn có thể xem lịch trình chi tiết ở bảng Hành trình bên cạnh.",
        canvas,
    )
    assert good.consistent is True
    assert good.reconciled is False

    # Contradictory day count + wrong transport + hallucinated hotel price are caught & reconciled
    bad = validate_and_reconcile_narrative(
        "Hành trình 2 ngày bằng máy bay với giá phòng khách sạn 2.500.000 VNĐ/đêm.",
        canvas,
    )
    assert bad.consistent is False
    assert bad.reconciled is True
    assert any("day_count_mismatch" in i for i in bad.issues)
    assert any("transport_mode_mismatch" in i for i in bad.issues)
    assert "unverified_accommodation_or_ticket_price_claim" in bad.issues
    assert "Đối chiếu theo Bảng Hành Trình hiện tại" in bad.text

    # Fabricated itinerary for unsupported destination is replaced with honest disclosure
    unsupported_canvas = JourneyCanvasState(
        preferences=TravelPreferences(requested_unsupported_destination="Phú Quốc")
    )
    fake_plan = validate_and_reconcile_narrative(
        "Ngày 1: Bãi Sao và chợ đêm. Ngày 2: Hòn Thơm cáp treo. Ngày 3: VinWonders.",
        unsupported_canvas,
    )
    assert fake_plan.consistent is False
    assert fake_plan.reconciled is True
    assert "không tạo lịch trình giả" in fake_plan.text


# ---------------------------------------------------------------------------
# Section 3 — Editorial catalog audit & overlay integrity
# ---------------------------------------------------------------------------


def test_editorial_catalog_counts_every_place_once():
    knowledge = _knowledge()
    catalog = build_editorial_catalog(knowledge)
    assert catalog["overlay_version"] == OVERLAY_VERSION
    replaced = len(verified_document()["supersedes"])
    listed = len(knowledge.published) + 155 - replaced
    assert catalog["total_entries"] == listed
    assert catalog["province_count"] == 34
    assert catalog["planning_eligible_entries"] == len(knowledge.places)
    assert catalog["discovery_only_entries"] == listed - len(knowledge.places)
    assert catalog["settlement_anchor_count"] == 44
    assert catalog["attraction_reference_count"] == listed - 44
    # Most records with a refined label have since been replaced by a checked sight.
    assert catalog["editorial_labels_refined_count"] >= 5
    assert len(catalog["featured_clusters"]) == len(REGIONS)

    # Refined raw English label keeps original source_name intact
    hp = next(e for e in catalog["entries"] if e["id"] == "geonames:1581298")
    assert hp["display_name"] == "Hải Phòng"
    assert hp["source_name"] == "Haiphong"
    assert hp["reference_kind"] == "settlement"

    # Detail resolution works for all 3 pilot clusters and non-pilot entries
    dalat_detail = get_destination_detail(knowledge, "da-lat")
    assert dalat_detail is not None and dalat_detail["planning_eligible"] is True
    assert dalat_detail["eligible_activity_count"] > 0

    sondoong = get_destination_detail(knowledge, "gn-10281266")
    # The old record's link opens the checked sight that replaced it.
    assert sondoong is not None
    assert sondoong["slug"] == entry_slug(verified_document()["supersedes"]["geonames:10281266"])
    assert "Sơn Đoòng" in sondoong["name"]


# ---------------------------------------------------------------------------
# Section 4 & 5 — Workspace mutations & bidirectional Concierge context sync
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_workspace_mutations_and_concierge_bidirectional_context():
    knowledge = _knowledge()
    # 1. Initialize 4-day Da Lat journey directly via Workspace mutation
    canvas, summary = await apply_workspace_mutation(
        JourneyCanvasState(),
        WorkspaceMutationRequest(
            expected_revision=0,
            destination_cluster="dalat",
            origin="SGN",
            days=4,
            pace="balanced",
            travelers=2,
            preferred_transport_mode="coach",
            avoid_flight=True,
        ),
        knowledge,
    )
    assert canvas.composition is not None
    assert len(canvas.composition.days) == 4
    assert canvas.selected_transport is not None
    assert canvas.selected_transport.mode == "coach"
    assert "Đà Lạt" in summary

    # 2. Eligible alternatives exclude scheduled stops
    alts = list_eligible_alternatives(canvas, knowledge)
    assert len(alts) >= 3
    scheduled_ids = {v.place.id for d in canvas.composition.days for v in d.visits}
    assert all(a.id not in scheduled_ids for a in alts)

    # 3. Replace an activity with an eligible alternative & regenerate valid receipt
    first_active_day = next(d for d in canvas.composition.days if d.visits)
    first_stop_id = first_active_day.visits[0].place.id
    replacement_id = alts[0].id
    old_receipt = canvas.composition.generation_receipt
    canvas_replaced, _ = await apply_workspace_mutation(
        canvas,
        WorkspaceMutationRequest(
            expected_revision=1,
            replace_activity=ReplaceActivityInput(old_id=first_stop_id, new_id=replacement_id),
        ),
        knowledge,
    )
    assert canvas_replaced.composition is not None
    new_ids = {v.place.id for d in canvas_replaced.composition.days for v in d.visits}
    assert replacement_id in new_ids
    assert first_stop_id not in new_ids
    assert canvas_replaced.composition.generation_receipt != old_receipt

    # 4. Reorder stops within a day that has >=2 stops
    day_with_two = next(d for d in canvas_replaced.composition.days if len(d.visits) >= 2)
    reversed_ids = [v.place.id for v in reversed(day_with_two.visits)]
    canvas_reordered, _ = await apply_workspace_mutation(
        canvas_replaced,
        WorkspaceMutationRequest(
            expected_revision=2,
            reorder_day=ReorderDayInput(day=day_with_two.day, ordered_place_ids=reversed_ids),
        ),
        knowledge,
    )
    assert canvas_reordered.composition is not None
    actual_ids = [
        v.place.id for v in canvas_reordered.composition.days[day_with_two.day - 1].visits
    ]
    assert actual_ids == reversed_ids

    # 5. Reject invalid / non-existent activity IDs cleanly
    with pytest.raises(WorkspaceValidationError) as exc_info:
        await apply_workspace_mutation(
            canvas_reordered,
            WorkspaceMutationRequest(
                expected_revision=3, remove_activity_id="wikidata:Q999999999999"
            ),
            knowledge,
        )
    assert exc_info.value.code == "invalid_activity_id"

    # 6. Bidirectional Concierge sync: next model payload reflects latest Workspace edits
    from app.core.config import Settings

    orchestrator = ConciergeOrchestrator(Settings(), knowledge)
    contents = orchestrator._build_model_contents(
        [], "Gợi ý thêm buổi tối nhẹ nhàng nhé", canvas_reordered
    )
    payload_text = contents[-1]["parts"][0]["text"]
    assert '"selected_transport_mode": "coach"' in payload_text
    assert '"days": 4' in payload_text
    assert "server_reference_date_vn" in payload_text


@pytest.mark.asyncio
async def test_v2_02_workspace_and_editorial_catalog_http_api(
    api_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End-to-end PostgreSQL + FastAPI API test for V2-02 endpoints & security invariants."""

    from app.core.config import get_settings
    from app.infrastructure.rate_limit import AuthRateLimiter
    from app.main import app
    from app.modules.concierge.router import get_concierge_rate_limiter

    class _AllowLimiter(AuthRateLimiter):
        async def consume(self, action: str, subject: str, limit: int) -> None:
            del action, subject, limit

    monkeypatch.setenv("ADORA_DEMO_REFERENCE_ENABLED", "true")
    monkeypatch.setenv("ADORA_ENVIRONMENT", "test")
    monkeypatch.setenv("ADORA_GEMINI_ENABLED", "false")
    get_settings.cache_clear()
    app.dependency_overrides[get_concierge_rate_limiter] = lambda: _AllowLimiter()
    try:
        # 1. Editorial catalogue across 34 provinces
        cat = await api_client.get("/api/v1/concierge/destinations")
        assert cat.status_code == 200
        cat_data = cat.json()
        assert cat_data["total_entries"] == (
            len(_knowledge().published) + 155 - len(verified_document()["supersedes"])
        )
        assert cat_data["province_count"] == 34
        assert cat_data["settlement_anchor_count"] == 44
        assert len(cat_data["featured_clusters"]) == len(REGIONS)

        # 2. Pilot cluster detail & discovery-only detail
        dalat_detail = await api_client.get("/api/v1/concierge/destinations/da-lat")
        assert dalat_detail.status_code == 200
        assert dalat_detail.json()["planning_eligible"] is True

        sondong = await api_client.get("/api/v1/concierge/destinations/gn-10281266")
        assert sondong.status_code == 200
        assert sondong.json()["planning_eligible"] is False
        assert sondong.json()["name"] == "Hang Sơn Đoòng"

        missing = await api_client.get("/api/v1/concierge/destinations/not-a-real-slug")
        assert missing.status_code == 404

        # 3. Create conversation & mutate via Workspace API
        created = await api_client.post(
            "/api/v1/concierge/conversations", json={"ai_consent": False}
        )
        assert created.status_code == 201
        conv_id = created.json()["id"]
        guest_token = created.json()["guest_token"]

        init_ws = await api_client.post(
            f"/api/v1/concierge/conversations/{conv_id}/workspace",
            headers={"X-Adora-Concierge-Guest": guest_token},
            json={
                "expected_revision": 0,
                "destination_cluster": "dalat",
                "origin": "SGN",
                "days": 4,
                "pace": "balanced",
                "travelers": 2,
                "preferred_transport_mode": "coach",
            },
        )
        assert init_ws.status_code == 200
        ws_data = init_ws.json()
        assert ws_data["revision"] == 1
        assert ws_data["canvas"]["selected_transport"]["mode"] == "coach"

        # 4. Stale expected_revision returns 409 Conflict
        stale = await api_client.post(
            f"/api/v1/concierge/conversations/{conv_id}/workspace",
            headers={"X-Adora-Concierge-Guest": guest_token},
            json={"expected_revision": 0, "days": 3},
        )
        assert stale.status_code == 409

        # 5. Invalid activity ID returns 422 Unprocessable Entity
        bad_act = await api_client.post(
            f"/api/v1/concierge/conversations/{conv_id}/workspace",
            headers={"X-Adora-Concierge-Guest": guest_token},
            json={"expected_revision": 1, "remove_activity_id": "wikidata:Q999999999"},
        )
        assert bad_act.status_code == 422

        # 6. Eligible alternatives list
        alts = await api_client.get(
            f"/api/v1/concierge/conversations/{conv_id}/alternatives",
            headers={"X-Adora-Concierge-Guest": guest_token},
        )
        assert alts.status_code == 200
        assert len(alts.json()["alternatives"]) >= 3

        # 7. Foreign/missing guest token cannot mutate or read alternatives (404)
        foreign_ws = await api_client.post(
            f"/api/v1/concierge/conversations/{conv_id}/workspace",
            headers={"X-Adora-Concierge-Guest": "invalid-foreign-token"},
            json={"expected_revision": 1, "days": 3},
        )
        assert foreign_ws.status_code == 404
    finally:
        app.dependency_overrides.pop(get_concierge_rate_limiter, None)
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# V2-02C — Overnight return semantics, coach hubs, dossier unresolved labels & grounding
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_v2_02c_overnight_return_coach_hubs_and_dossier_labels() -> None:
    """Verify 4-day Da Lat coach overnight Day-5 return, city coach hubs, and dossier HTML."""
    from app.modules.concierge.trip_semantics import (
        COACH_HUB_OVERLAY_VERSION,
        compute_trip_span_semantics,
        customer_day_area_label,
        detect_strict_duration_constraint,
    )
    from app.modules.service_commerce.travel_pack import pack_html

    knowledge = _knowledge()
    canvas, _ = await apply_workspace_mutation(
        JourneyCanvasState(),
        WorkspaceMutationRequest(
            expected_revision=0,
            destination_cluster="dalat",
            origin="SGN",
            days=4,
            pace="slow",
            travelers=2,
            preferred_transport_mode="coach",
            avoid_flight=True,
        ),
        knowledge,
    )
    assert canvas.composition is not None
    assert canvas.composition.composition is not None
    assert canvas.trip_span is not None
    assert canvas.trip_span.planned_destination_days == 4
    assert canvas.trip_span.has_overnight_return is True
    assert canvas.trip_span.total_calendar_days == 5
    assert canvas.trip_span.actual_return_time_vi == "02:00"
    assert canvas.trip_span.transport_hub_overlay_version == COACH_HUB_OVERLAY_VERSION
    assert "nội đô TP. Hồ Chí Minh (mô phỏng)" in (canvas.trip_span.inbound_origin_label or "")
    assert "trung tâm Đà Lạt (mô phỏng)" in (canvas.trip_span.inbound_destination_label or "")
    assert "Tân Sơn Nhất" not in (canvas.trip_span.inbound_origin_label or "")
    assert "Liên Khương" not in (canvas.trip_span.inbound_destination_label or "")

    # Strict 4-day total-trip constraint detects conflict explicitly
    assert detect_strict_duration_constraint("Tôi chỉ đi trọn trong 4 ngày, không qua ngày thứ 5")
    strict_span = compute_trip_span_semantics(
        canvas.composition.composition, strict_total_days_requested=True
    )
    assert strict_span is not None
    assert strict_span.strict_duration_conflict is True
    assert strict_span.return_semantics_note_vi is not None
    assert "vượt giới hạn" in strict_span.return_semantics_note_vi

    # Customer-facing unresolved label never leaks raw `unresolved`
    day1_label = customer_day_area_label("unresolved", 1, False)
    assert "unresolved" not in day1_label.lower()
    assert "Ngày đến" in day1_label

    # Travel Dossier HTML renders natural Vietnamese instead of raw `unresolved` & city coach hubs
    receipt = {
        "journey_id": "synthetic-v202c-journey",
        "journey_revision": 1,
        "order_id": "synthetic-v202c-order",
        "transaction_id": "synthetic-v202c-tx",
        "timestamp": "2026-11-30T04:30:00+00:00",
        "amount_vnd": 100000,
        "service_name": "ADORA DEMO",
    }
    html_out = pack_html(canvas.composition, receipt)
    assert "<h2>unresolved</h2>" not in html_out
    assert "Điểm đón/trả nội đô TP. Hồ Chí Minh (mô phỏng)" in html_out
    assert "Lưu ý di chuyển qua đêm:" in html_out

    # Also verify explicit raw `unresolved` area in composition never leaks into rendered HTML
    comp_unresolved = canvas.composition.model_copy(deep=True)
    assert comp_unresolved.composition is not None
    comp_unresolved.composition.days[0].area = "unresolved"
    html_unresolved = pack_html(comp_unresolved, receipt)
    assert "<h2>unresolved</h2>" not in html_unresolved
    assert "Ngày đến — chưa bố trí hoạt động tham quan" in html_unresolved


@pytest.mark.asyncio
async def test_v2_02c_adversarial_narrative_grounding_and_active_stops_sync() -> None:
    """Verify adversarial hallucinations are caught and latest stops sync into model payload."""
    from app.core.config import Settings

    knowledge = _knowledge()
    canvas, _ = await apply_workspace_mutation(
        JourneyCanvasState(),
        WorkspaceMutationRequest(
            expected_revision=0,
            destination_cluster="dalat",
            origin="SGN",
            days=3,
            pace="balanced",
            travelers=2,
            preferred_transport_mode="flight",
        ),
        knowledge,
    )
    # 1. Ungrounded venue hallucination caught
    hallucinated = validate_and_reconcile_narrative(
        "Chiều ngày 2 bạn nhớ ghé Đồi Chè Cầu Đất săn mây nhé!",
        canvas,
    )
    assert hallucinated.consistent is False
    assert any("ungrounded_activity_name" in i for i in hallucinated.issues)
    assert "Đối chiếu theo Bảng Hành Trình hiện tại" in hallucinated.text

    # 2. Unverified opening hours / availability caught
    unverified_hours = validate_and_reconcile_narrative(
        "Điểm này mở cửa từ 7h đến 17h và hiện còn trống 3 phòng đẹp.",
        canvas,
    )
    assert unverified_hours.consistent is False
    assert "unverified_availability_or_opening_hours_claim" in unverified_hours.issues

    # 3. Model payload contains scheduled_stops_by_day and trip_span for bidirectional sync
    orchestrator = ConciergeOrchestrator(Settings(), knowledge)
    contents = orchestrator._build_model_contents([], "Tóm tắt lịch hiện tại giúp mình", canvas)
    payload_text = contents[-1]["parts"][0]["text"]
    assert '"scheduled_stops_by_day":' in payload_text
    assert '"trip_span":' in payload_text
