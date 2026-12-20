"""Explicitly allowlisted, strictly typed grounded AI tools backed by ADORA services."""

from __future__ import annotations

import time
import unicodedata
from datetime import date, datetime, timedelta
from datetime import time as clock_time
from typing import Any, Literal, cast

from pydantic import ValidationError

from app.modules.admin.runtime_catalog import PublishedRuntimeOverlay
from app.modules.concierge.schemas import (
    ALLOWED_TOOL_NAMES,
    AllowedToolName,
    BudgetEstimate,
    BudgetEstimateItem,
    CompareDestinationsInput,
    ComposeItineraryInput,
    DestinationCard,
    EstimateTripBudgetInput,
    FindTransportOptionsInput,
    GetDestinationDetailsInput,
    JourneyCanvasState,
    ModifyItineraryInput,
    PrepareJourneyInput,
    SaveJourneyPreview,
    SearchDestinationsInput,
    ToolExecutionOutput,
    ToolExecutionRecord,
    TravelPreferences,
)
from app.modules.concierge.ticket_facts import (
    cost_disclaimer,
    cost_items,
    plan_tickets,
    tickets_sentence,
)
from app.modules.demo_planning import regions
from app.modules.demo_planning.itinerary import (
    ZONE,
    choose_connection,
    modeled_options,
    return_connection,
    transport_gap_note,
)
from app.modules.demo_planning.journeys import receipt as build_receipt
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.schemas import ReferenceResult
from app.modules.demo_planning.smart import (
    CLUSTER_HUB,
)
from app.modules.demo_planning.smart import (
    compose as smart_compose,
)
from app.modules.demo_planning.smart import (
    discovery as smart_discovery,
)
from app.modules.demo_planning.smart import (
    recommendations as smart_recommendations,
)
from app.modules.demo_planning.smart import (
    transport_options as smart_transport_options,
)
from app.modules.demo_planning.smart_schemas import Intent, SmartRequest, TransportOption

# A published template has no timetable, so its simulated departure is 08:00 on the trip date.
CMS_DEPARTURE = clock_time(8, 0)

CLUSTER_LABELS = regions.CLUSTER_LABELS
CLUSTER_STORIES: dict[str, str] = {key: r.text["tagline"] for key, r in regions.REGIONS.items()}
# Sight that stands for the whole region when a tool needs one grounded ID.
CLUSTER_ANCHOR_PREFERENCE: dict[str, str] = {
    key: r.stay_anchor for key, r in regions.REGIONS.items()
}
DISCOVERY_NOTE = (
    "{place} hiện mới có trong danh mục khám phá, chưa đủ địa điểm đã kiểm tra để xếp lịch trình "
    "chi tiết. Bạn có thể chọn một khu vực khác mà ADORA đã lên được lịch trình."
)

ORIGIN_LABELS: dict[str, str] = {
    "SGN": "TP. Hồ Chí Minh (SGN)",
    "HAN": "Hà Nội (HAN)",
    "DAD": "Đà Nẵng (DAD)",
    "DLI": "Đà Lạt (DLI)",
}


class ToolNotAllowedError(PermissionError):
    """Raised when a model or caller requests any tool outside the strict allowlist."""


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.lower().strip())
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d")


def default_start_date() -> str:
    candidate = date.today() + timedelta(days=14)
    if candidate.year < 2026:
        return "2026-12-10"
    if candidate.year > 2039:
        return "2026-12-10"
    return candidate.isoformat()


def _cluster_from_text(text: str) -> str | None:
    """Planning region a tool argument names, by key, name, province or well-known sight."""
    key = text.strip().removeprefix("cluster:")
    if key in regions.READY:
        return key
    return next((c for c in regions.mentioned(text) if c in regions.READY), None)


def too_many_days(
    tool_name: AllowedToolName, region: regions.Region, days: int
) -> ToolExecutionOutput:
    """A longer trip than the checked sights can fill is refused, never padded."""
    return ToolExecutionOutput(
        ok=False,
        tool_name=tool_name,
        summary=(
            f"{region.name} hiện có đủ địa điểm đã kiểm tra cho tối đa {region.max_days} ngày, "
            f"ít hơn {days} ngày bạn muốn đi. Hãy chọn từ {region.max_days} ngày trở xuống, hoặc "
            "lên thêm một hành trình riêng cho khu vực khác."
        ),
        error_code="days_beyond_verified_coverage",
        model_signal={
            "ok": False,
            "error": "days_beyond_verified_coverage",
            "max_days": region.max_days,
        },
    )


def _province_lookup(catalog: dict[str, Any]) -> dict[str, str]:
    return {p["code"]: p["name"] for p in catalog["provinces"]}


def children_within(child_ages: list[int], travelers: int) -> list[int]:
    """Children are part of the party and never travel without an adult."""
    return child_ages[: max(0, travelers - 1)]


def _build_smart_request(
    prefs: TravelPreferences, destination_id: str, *, include_transport: bool = True
) -> SmartRequest:
    interests: list[Intent] = list(prefs.interests) if prefs.interests else ["nature", "culture"]
    return SmartRequest(
        destination_id=destination_id,
        origin=prefs.origin or "SGN",
        start_date=prefs.start_date or default_start_date(),
        days=prefs.days or 3,
        intents=interests[:5],
        budget=prefs.budget or "balanced",
        pace=prefs.pace or "balanced",
        travelers=prefs.travelers or 2,
        child_ages=children_within(prefs.child_ages, prefs.travelers or 2),
        transport_id=prefs.transport_id if include_transport else None,
        mobility=prefs.mobility,
        excluded_ids=list(prefs.excluded_ids),
    )


def _select_transport_option(
    options: list[TransportOption], prefs: TravelPreferences
) -> TransportOption | None:
    """The stated mode, or nothing: an unavailable mode is never swapped for another one."""
    return choose_connection(
        options,
        transport_id=prefs.transport_id,
        preferred_mode=prefs.preferred_transport_mode,
        avoid_flight=prefs.avoid_flight,
        budget=prefs.budget,
    )


def _transport_options_with_overlay(
    req: SmartRequest,
    cluster: str,
    overlay: PublishedRuntimeOverlay | None,
    *,
    trip_days: int | None = None,
) -> list[TransportOption]:
    base = modeled_options(req, cluster, trip_days=trip_days or req.days)
    if overlay is None:
        return base
    seen_ids = {opt.id for opt in base}
    leaves = datetime.combine(date.fromisoformat(req.start_date), CMS_DEPARTURE, ZONE)
    for raw in overlay.transport_by_route.get((req.origin, cluster), []):
        opt_id = str(raw["id"])
        if opt_id in seen_ids:
            continue
        minutes = int(raw["estimated_minutes"])
        base.append(
            TransportOption(
                id=opt_id,
                mode=cast(Literal["flight", "coach", "local"], raw["mode"]),
                carrier=str(raw["carrier"]),
                origin_hub=str(raw["hub_origin"]),
                destination_hub=str(raw["hub_destination"]),
                departure=leaves.isoformat(),
                arrival=(leaves + timedelta(minutes=minutes)).isoformat(),
                estimated_minutes=minutes,
                estimated_door_to_door_minutes=int(raw["estimated_door_to_door_minutes"]),
                illustrative_fare_vnd=int(raw["illustrative_fare_vnd"]),
                version="cms-simulated-v1",
                explanation=str(
                    raw.get("city_pickup_note")
                    or "Phương án di chuyển mô phỏng do ADORA biên soạn."
                ),
            )
        )
        seen_ids.add(opt_id)
    return base


def _entry_to_card(
    entry: dict[str, Any],
    provinces: dict[str, str],
    score: float,
    reasons: list[str],
    options: list[TransportOption],
    overlay: PublishedRuntimeOverlay | None = None,
) -> DestinationCard:
    cluster = str(entry["cluster"])
    eligible = cluster in CLUSTER_HUB
    min_fare = min((o.illustrative_fare_vnd for o in options), default=None)
    min_minutes = min((o.estimated_door_to_door_minutes for o in options), default=None)
    transport_summary = None
    if options:
        modes = sorted(
            {
                {"flight": "Máy bay", "coach": "Xe khách", "local": "Nội vùng"}[o.mode]
                for o in options
            }
        )
        transport_summary = f"{' / '.join(modes)} (mô phỏng)"
    elif not eligible:
        transport_summary = "Chỉ khám phá địa lý · chưa có tuyến di chuyển mô phỏng"
    cms_cluster = overlay.clusters_by_key.get(cluster) if overlay else None
    cms_entry = overlay.entries_by_source_id.get(str(entry["id"])) if overlay else None
    card_name = (
        str(cms_cluster["display_name"])
        if cms_cluster and cms_cluster.get("display_name")
        else (
            str(cms_entry["display_name"])
            if cms_entry and cms_entry.get("display_name")
            else CLUSTER_LABELS.get(cluster, str(entry["name"]))
        )
    )
    card_story = (
        str(cms_cluster["story_excerpt"])
        if cms_cluster and cms_cluster.get("story_excerpt")
        else (
            str(cms_entry["story_excerpt"])
            if cms_entry and cms_entry.get("story_excerpt")
            else CLUSTER_STORIES.get(cluster)
        )
    )
    merged_intents = list(
        dict.fromkeys(
            [str(t) for t in entry.get("intent_tags", [])]
            + [str(t) for t in (cms_cluster or {}).get("intent_tags", [])]
            + [str(t) for t in (cms_entry or {}).get("intent_tags", [])]
        )
    )
    return DestinationCard(
        id=str(entry["id"]),
        name=card_name,
        province_name=provinces.get(str(entry["province_code"]), str(entry["province_code"])),
        province_code=str(entry["province_code"]),
        cluster=cluster,
        planning_eligible=eligible,
        intent_tags=merged_intents,
        score=round(float(score), 1),
        reasons=reasons[:3],
        transport_summary=transport_summary,
        min_fare_vnd=min_fare,
        min_minutes=min_minutes,
        story=card_story,
    )


def _anchor_entry_for_cluster(catalog: dict[str, Any], cluster: str) -> dict[str, Any] | None:
    preferred_id = CLUSTER_ANCHOR_PREFERENCE.get(cluster)
    if preferred_id:
        found = next((e for e in catalog["entries"] if e["id"] == preferred_id), None)
        if found is not None:
            return cast(dict[str, Any], found)
    return cast(
        dict[str, Any] | None,
        next((e for e in catalog["entries"] if e["cluster"] == cluster), None),
    )


def _compute_unresolved_decisions(canvas: JourneyCanvasState) -> list[str]:
    prefs = canvas.preferences
    open_items: list[str] = []
    if not prefs.origin:
        open_items.append("Điểm xuất phát (TP.HCM, Hà Nội, Đà Nẵng hoặc Đà Lạt)")
    if not prefs.destination_cluster:
        open_items.append(
            "Chọn một điểm đến hỗ trợ ghép lịch trình"
        )
    if not prefs.days:
        open_items.append("Số ngày dự kiến (từ 2 đến 7 ngày)")
    if not prefs.interests:
        open_items.append("Gu trải nghiệm ưu tiên (thiên nhiên, văn hóa, thư giãn…)")
    region = regions.REGIONS.get(prefs.destination_cluster or "")
    # There is nothing to choose between where no route is modeled.
    if region is not None and region.hub and not canvas.selected_transport:
        open_items.append("Chọn phương tiện di chuyển khứ hồi mô phỏng")
    if not prefs.start_date:
        open_items.append("Ngày khởi hành dự kiến (đang tạm dùng ngày mặc định khi ghép)")
    if not canvas.composition:
        open_items.append("Chưa ghép lịch trình chi tiết theo ngày")
    return open_items


def _build_budget_estimate(result: ReferenceResult | None) -> BudgetEstimate | None:
    if result is None or result.composition is None:
        return None
    comp = result.composition
    travelers = comp.request.travelers
    items: list[BudgetEstimateItem] = []
    if comp.inbound:
        items.append(
            BudgetEstimateItem(
                label=f"Chặng đi · {comp.inbound.carrier} ({travelers} khách)",
                amount_vnd=comp.inbound.illustrative_fare_vnd * travelers,
                basis="Giá vé ước tính mô phỏng, chưa phải báo giá.",
                status="simulated",
            )
        )
    if comp.outbound:
        items.append(
            BudgetEstimateItem(
                label=f"Chặng về · {comp.outbound.carrier} ({travelers} khách)",
                amount_vnd=comp.outbound.illustrative_fare_vnd * travelers,
                basis="Giá vé ước tính mô phỏng, chưa phải báo giá.",
                status="simulated",
            )
        )
    intercity = [leg.illustrative_fare_vnd for leg in (comp.inbound, comp.outbound) if leg]
    local_sum = comp.estimated_transport_subtotal_vnd - sum(intercity) * travelers
    items.append(
        BudgetEstimateItem(
            label=(
                "Di chuyển nội vùng "
                f"({'xe 4 chỗ' if comp.request.mobility == 'car' else 'xe 8 chỗ'})"
            ),
            amount_vnd=local_sum,
            basis="Ước tính cho các chặng di chuyển tại điểm đến",
            status="estimated",
        )
    )
    items.extend(cost_items(comp.tickets))
    return BudgetEstimate(
        estimated_transport_subtotal_vnd=comp.estimated_transport_subtotal_vnd,
        total_trip_price_vnd=None,
        disclaimer=cost_disclaimer(comp.tickets),
        items=items,
    )


def _refresh_save_preview(canvas: JourneyCanvasState) -> None:
    comp = canvas.composition
    if (
        comp is not None
        and comp.status != "unsupported"
        and comp.generation_receipt
        and any(day.visits for day in comp.days)
    ):
        cluster_label = CLUSTER_LABELS.get(comp.request.cluster, comp.request.cluster)
        stop_count = sum(len(d.visits) for d in comp.days)
        canvas.can_save_journey = True
        canvas.save_preview = SaveJourneyPreview(
            suggested_title=f"Hành trình {cluster_label} · {comp.request.days} ngày",
            cluster=comp.request.cluster,
            days=comp.request.days,
            stop_count=stop_count,
            has_valid_receipt=True,
            mode=comp.mode,
            manifest_sha256=comp.manifest_sha256,
        )
    else:
        canvas.can_save_journey = False
        canvas.save_preview = None


class ConciergeToolRegistry:
    """Bounded, server-validated tool executor over existing ADORA services."""

    def __init__(
        self,
        knowledge: Knowledge,
        overlay: PublishedRuntimeOverlay | None = None,
    ) -> None:
        self.knowledge = knowledge
        self.overlay = overlay

    async def execute(
        self,
        tool_name: str,
        raw_args: dict[str, Any],
        canvas: JourneyCanvasState,
        *,
        correlation_id: str | None = None,
        journey_revision: int | None = None,
    ) -> tuple[ToolExecutionOutput, ToolExecutionRecord, JourneyCanvasState]:
        started = time.perf_counter()
        pub_rev = self.overlay.publication_version if self.overlay is not None else None
        if tool_name not in ALLOWED_TOOL_NAMES:
            record = ToolExecutionRecord(
                tool_name=tool_name[:60],
                status="blocked",
                summary="Công cụ không nằm trong danh sách được phép của ADORA.",
                duration_ms=0,
                grounded_refs=[],
                correlation_id=correlation_id,
                published_catalog_revision=pub_rev,
                journey_revision=journey_revision,
                execution_outcome="blocked",
            )
            raise ToolNotAllowedError(f"Tool '{tool_name}' is not allowlisted")

        typed_name = cast(AllowedToolName, tool_name)
        try:
            updated_sections: set[str] = set(canvas.updated_sections)
            if typed_name == "search_destinations":
                output = self._search_destinations(
                    SearchDestinationsInput.model_validate(raw_args), canvas, updated_sections
                )
            elif typed_name == "compare_destinations":
                output = self._compare_destinations(
                    CompareDestinationsInput.model_validate(raw_args), canvas, updated_sections
                )
            elif typed_name == "get_destination_details":
                output = self._get_destination_details(
                    GetDestinationDetailsInput.model_validate(raw_args), canvas, updated_sections
                )
            elif typed_name == "find_transport_options":
                output = self._find_transport_options(
                    FindTransportOptionsInput.model_validate(raw_args), canvas, updated_sections
                )
            elif typed_name == "compose_itinerary":
                output = await self._compose_itinerary(
                    ComposeItineraryInput.model_validate(raw_args), canvas, updated_sections
                )
            elif typed_name == "modify_itinerary":
                output = await self._modify_itinerary(
                    ModifyItineraryInput.model_validate(raw_args), canvas, updated_sections
                )
            elif typed_name == "estimate_trip_budget":
                output = self._estimate_trip_budget(
                    EstimateTripBudgetInput.model_validate(raw_args), canvas, updated_sections
                )
            else:
                output = self._prepare_journey(
                    PrepareJourneyInput.model_validate(raw_args), canvas, updated_sections
                )
            from app.modules.concierge.trip_semantics import enrich_canvas_semantics

            enrich_canvas_semantics(
                canvas,
                strict_total_days_requested=canvas.preferences.strict_total_days,
            )
            canvas.unresolved_decisions = _compute_unresolved_decisions(canvas)
            canvas.updated_sections = sorted(updated_sections)
            _refresh_save_preview(canvas)
            elapsed = max(0, int((time.perf_counter() - started) * 1000))
            record = ToolExecutionRecord(
                tool_name=typed_name,
                status="ok" if output.ok else "error",
                summary=output.summary,
                duration_ms=elapsed,
                grounded_refs=output.grounded_refs[:12],
                correlation_id=correlation_id,
                published_catalog_revision=pub_rev,
                journey_revision=journey_revision,
                execution_outcome="succeeded" if output.ok else "runtime_error",
            )
            return output, record, canvas
        except ValidationError:
            elapsed = max(0, int((time.perf_counter() - started) * 1000))
            output = ToolExecutionOutput(
                ok=False,
                tool_name=typed_name,
                summary="Tham số công cụ không hợp lệ theo chuẩn xác thực máy chủ.",
                error_code="tool_input_validation_failed",
                model_signal={"ok": False, "error": "invalid_arguments"},
            )
            record = ToolExecutionRecord(
                tool_name=typed_name,
                status="error",
                summary=output.summary,
                duration_ms=elapsed,
                grounded_refs=[],
                correlation_id=correlation_id,
                published_catalog_revision=pub_rev,
                journey_revision=journey_revision,
                execution_outcome="validation_error",
            )
            return output, record, canvas
        except ValueError as exc:
            elapsed = max(0, int((time.perf_counter() - started) * 1000))
            output = ToolExecutionOutput(
                ok=False,
                tool_name=typed_name,
                summary=f"Không thể hoàn tất bước xử lý dữ liệu: {exc}",
                error_code=str(exc),
                model_signal={"ok": False, "error": str(exc)},
            )
            record = ToolExecutionRecord(
                tool_name=typed_name,
                status="error",
                summary=output.summary,
                duration_ms=elapsed,
                grounded_refs=[],
                correlation_id=correlation_id,
                published_catalog_revision=pub_rev,
                journey_revision=journey_revision,
                execution_outcome="runtime_error",
            )
            return output, record, canvas

    def _search_destinations(
        self,
        args: SearchDestinationsInput,
        canvas: JourneyCanvasState,
        updated: set[str],
    ) -> ToolExecutionOutput:
        prefs = canvas.preferences
        if args.origin:
            prefs.origin = args.origin
            updated.add("preferences")
        if args.days:
            prefs.days = args.days
            updated.add("preferences")
        if args.pace:
            prefs.pace = args.pace
            updated.add("preferences")
        if args.budget:
            prefs.budget = args.budget
            updated.add("preferences")
        if args.avoid_flight is not None:
            prefs.avoid_flight = args.avoid_flight
            updated.add("preferences")
        if args.interests:
            for item in args.interests:
                if item not in prefs.interests:
                    prefs.interests.append(item)
            prefs.interests = prefs.interests[:5]
            updated.add("preferences")

        catalog = smart_discovery(self.knowledge)
        provinces = _province_lookup(catalog)
        seed_anchor = _anchor_entry_for_cluster(catalog, "dalat") or catalog["entries"][0]
        req = _build_smart_request(prefs, str(seed_anchor["id"]), include_transport=False)
        ranked = smart_recommendations(req, self.knowledge)["ranked"]

        # Deduplicate pilot clusters to 1 editorial representative per cluster, plus matching
        # discovery-only entries
        query_norm = _normalize(args.query or args.province_name or "")
        pilot_cards: list[DestinationCard] = []
        seen_clusters: set[str] = set()
        discovery_matches: list[DestinationCard] = []

        for row in ranked:
            entry = row["entry"]
            cluster = str(entry["cluster"])
            prov_name = provinces.get(str(entry["province_code"]), "")
            options = [TransportOption.model_validate(o) for o in row["options"]]
            score = float(row["score"])
            if prefs.avoid_flight and options:
                has_non_flight = any(o.mode != "flight" for o in options)
                score += 25 if has_non_flight else -30
            if prefs.crowd_preference == "quiet" and cluster == "dalat":
                score += 18
            if cluster in CLUSTER_HUB:
                if cluster in seen_clusters:
                    continue
                # Prefer canonical editorial anchor for the cluster
                anchor = _anchor_entry_for_cluster(catalog, cluster) or entry
                card = _entry_to_card(
                    anchor, provinces, score, row["reasons"], options, self.overlay
                )
                pilot_cards.append(card)
                seen_clusters.add(cluster)
            elif query_norm:
                haystack = _normalize(f"{entry['name']} {prov_name} {entry['province_code']}")
                if query_norm in haystack and len(discovery_matches) < 3:
                    discovery_matches.append(
                        _entry_to_card(entry, provinces, score, row["reasons"], [], self.overlay)
                    )

        pilot_cards.sort(key=lambda c: (-c.score, c.cluster))
        combined = (discovery_matches + pilot_cards)[: args.limit]
        canvas.recommendations = combined
        updated.add("recommendations")

        # Note unsupported request honestly if query matched only discovery-only entries
        if discovery_matches and not _cluster_from_text(query_norm):
            prefs.requested_unsupported_destination = discovery_matches[0].province_name
            canvas.planning_coverage_note = DISCOVERY_NOTE.format(
                place=discovery_matches[0].province_name
            )
            updated.add("coverage")

        # Opaque, non-raw-record signal safe for model reasoning
        opaque_results = [
            {
                "ref_token": f"dest_{idx + 1}",
                "cluster": card.cluster,
                "planning_eligible": card.planning_eligible,
                "province_code": card.province_code,
                "has_non_flight_mode": bool(
                    card.cluster in CLUSTER_HUB
                    and any(
                        o.mode != "flight"
                        for o in smart_transport_options(req, CLUSTER_HUB.get(card.cluster))
                    )
                ),
                "min_fare_vnd": card.min_fare_vnd,
                "min_minutes": card.min_minutes,
            }
            for idx, card in enumerate(combined)
        ]

        return ToolExecutionOutput(
            ok=True,
            tool_name="search_destinations",
            summary=f"Đã đối chiếu {len(combined)} gợi ý điểm đến từ danh mục của ADORA.",
            grounded_refs=[c.id for c in combined],
            model_signal={
                "ok": True,
                "total_discovery_entries": catalog["verified_source_identity_entries"],
                "planning_clusters": self.knowledge.planning_regions(),
                "matches": opaque_results,
                "discovery_only_requested": bool(
                    discovery_matches and not _cluster_from_text(query_norm)
                ),
            },
        )

    def _compare_destinations(
        self,
        args: CompareDestinationsInput,
        canvas: JourneyCanvasState,
        updated: set[str],
    ) -> ToolExecutionOutput:
        prefs = canvas.preferences
        if args.origin:
            prefs.origin = args.origin
        if args.days:
            prefs.days = args.days
        if args.budget:
            prefs.budget = args.budget
        catalog = smart_discovery(self.knowledge)
        provinces = _province_lookup(catalog)
        compared: list[DestinationCard] = []
        opaque: list[dict[str, Any]] = []
        for q in args.destination_queries:
            cluster = _cluster_from_text(q)
            if cluster:
                anchor = _anchor_entry_for_cluster(catalog, cluster)
                if anchor:
                    req = _build_smart_request(prefs, str(anchor["id"]), include_transport=False)
                    options = _transport_options_with_overlay(req, cluster, self.overlay)
                    card = _entry_to_card(
                        anchor,
                        provinces,
                        90.0,
                        [CLUSTER_STORIES[cluster]],
                        options,
                        self.overlay,
                    )
                    compared.append(card)
                    opaque.append(
                        {
                            "cluster": cluster,
                            "planning_eligible": True,
                            "modes": [o.mode for o in options],
                            "min_fare_vnd": card.min_fare_vnd,
                            "min_minutes": card.min_minutes,
                        }
                    )
        if compared:
            canvas.recommendations = compared
            updated.add("recommendations")
        return ToolExecutionOutput(
            ok=bool(compared),
            tool_name="compare_destinations",
            summary=(
                f"Đã so sánh {len(compared)} điểm đến trên tiêu chí di chuyển và độ phủ dữ liệu."
            ),
            grounded_refs=[c.id for c in compared],
            model_signal={"ok": bool(compared), "comparisons": opaque},
            error_code=None if compared else "no_comparable_destinations_found",
        )

    def _get_destination_details(
        self,
        args: GetDestinationDetailsInput,
        canvas: JourneyCanvasState,
        updated: set[str],
    ) -> ToolExecutionOutput:
        catalog = smart_discovery(self.knowledge)
        provinces = _province_lookup(catalog)
        query = args.destination_id_or_name.strip()
        cluster = _cluster_from_text(query)
        entry = next((e for e in catalog["entries"] if e["id"] == query), None)
        if entry is None and cluster:
            entry = _anchor_entry_for_cluster(catalog, cluster)
        if entry is None:
            q_norm = _normalize(query)
            entry = next(
                (
                    e
                    for e in catalog["entries"]
                    if q_norm in _normalize(f"{e['name']} {provinces.get(e['province_code'], '')}")
                ),
                None,
            )
        if entry is None:
            return ToolExecutionOutput(
                ok=False,
                tool_name="get_destination_details",
                summary="Không tìm thấy điểm đến khớp trong danh mục của ADORA.",
                error_code="destination_not_found",
                model_signal={"ok": False, "error": "destination_not_found"},
            )
        resolved_cluster = str(entry["cluster"])
        eligible = resolved_cluster in CLUSTER_HUB
        prefs = canvas.preferences
        if args.origin:
            prefs.origin = args.origin
        options: list[TransportOption] = []
        if eligible:
            req = _build_smart_request(prefs, str(entry["id"]), include_transport=False)
            options = _transport_options_with_overlay(req, resolved_cluster, self.overlay)
            canvas.transport_options = options
            updated.add("transport")
        card = _entry_to_card(
            entry,
            provinces,
            95.0 if eligible else 40.0,
            [
                CLUSTER_STORIES[resolved_cluster]
                if eligible
                else (
                    "Địa điểm khám phá · chưa đủ hoạt động "
                    "để xếp lịch trình."
                )
            ],
            options,
            self.overlay,
        )
        if eligible:
            canvas.selected_destination = card
            prefs.destination_id = card.id
            prefs.destination_cluster = resolved_cluster
            prefs.destination_name = card.name
            prefs.requested_unsupported_destination = None
            canvas.planning_coverage_note = None
            updated.add("destination")
        else:
            prefs.requested_unsupported_destination = card.province_name
            canvas.planning_coverage_note = DISCOVERY_NOTE.format(place=card.province_name)
            updated.add("coverage")
        activity_count = sum(
            1 for p in self.knowledge.places.values() if p.cluster == resolved_cluster
        )
        return ToolExecutionOutput(
            ok=True,
            tool_name="get_destination_details",
            summary=f"Đã tra cứu thông tin đã xác thực cho {card.name}.",
            grounded_refs=[card.id],
            model_signal={
                "ok": True,
                "cluster": resolved_cluster,
                "province_code": card.province_code,
                "planning_eligible": eligible,
                "eligible_activity_count": activity_count,
                "available_modes": [o.mode for o in options],
                "operational_claims_verified": False,
            },
        )

    def _find_transport_options(
        self,
        args: FindTransportOptionsInput,
        canvas: JourneyCanvasState,
        updated: set[str],
    ) -> ToolExecutionOutput:
        prefs = canvas.preferences
        if args.origin:
            prefs.origin = args.origin
        if args.start_date:
            prefs.start_date = args.start_date
        if args.days:
            prefs.days = args.days
        if args.budget:
            prefs.budget = args.budget
        if args.avoid_flight is not None:
            prefs.avoid_flight = args.avoid_flight
        if args.preferred_mode:
            prefs.preferred_transport_mode = args.preferred_mode

        catalog = smart_discovery(self.knowledge)
        anchor = _anchor_entry_for_cluster(catalog, args.destination_cluster)
        if anchor is None:
            raise ValueError("cluster_anchor_unavailable")
        req = _build_smart_request(prefs, str(anchor["id"]), include_transport=False)
        options = _transport_options_with_overlay(req, args.destination_cluster, self.overlay)
        selected = _select_transport_option(options, prefs)
        prefs.transport_id = selected.id if selected else None
        canvas.transport_options = options
        canvas.selected_transport = selected
        updated.update({"transport", "preferences"})
        return ToolExecutionOutput(
            ok=True,
            tool_name="find_transport_options",
            summary=(
                f"Đã tìm thấy {len(options)} phương án di chuyển mô phỏng tới "
                f"{CLUSTER_LABELS[args.destination_cluster]}."
            ),
            grounded_refs=[o.id for o in options],
            model_signal={
                "ok": True,
                "cluster": args.destination_cluster,
                "origin": req.origin,
                "options": [
                    {
                        "id": o.id,
                        "mode": o.mode,
                        "estimated_minutes": o.estimated_minutes,
                        "door_to_door_minutes": o.estimated_door_to_door_minutes,
                        "illustrative_fare_vnd": o.illustrative_fare_vnd,
                        "simulated": True,
                    }
                    for o in options
                ],
                "selected_id": selected.id if selected else None,
                "traveler_refused_flight_and_coach": prefs.refuses_intercity_transport,
            },
        )

    async def _compose_itinerary(
        self,
        args: ComposeItineraryInput,
        canvas: JourneyCanvasState,
        updated: set[str],
    ) -> ToolExecutionOutput:
        prefs = canvas.preferences
        catalog = smart_discovery(self.knowledge)
        provinces = _province_lookup(catalog)

        if args.destination_id_or_cluster:
            cluster = _cluster_from_text(args.destination_id_or_cluster)
            if cluster:
                anchor = _anchor_entry_for_cluster(catalog, cluster)
                if anchor:
                    prefs.destination_id = str(anchor["id"])
                    prefs.destination_cluster = cluster
                    prefs.destination_name = CLUSTER_LABELS[cluster]
                    prefs.requested_unsupported_destination = None
            else:
                direct = next(
                    (e for e in catalog["entries"] if e["id"] == args.destination_id_or_cluster),
                    None,
                )
                if direct is not None and direct["cluster"] in CLUSTER_HUB:
                    prefs.destination_id = str(direct["id"])
                    prefs.destination_cluster = str(direct["cluster"])
                    prefs.destination_name = CLUSTER_LABELS[prefs.destination_cluster]
                    prefs.requested_unsupported_destination = None
                else:
                    prefs.requested_unsupported_destination = args.destination_id_or_cluster
                    canvas.planning_coverage_note = DISCOVERY_NOTE.format(
                        place=f"'{args.destination_id_or_cluster}'"
                    )
                    updated.add("coverage")
                    return ToolExecutionOutput(
                        ok=False,
                        tool_name="compose_itinerary",
                        summary=(
                            "Điểm đến này chưa được hỗ trợ xếp lịch "
                            "trình chi tiết."
                        ),
                        error_code="discovery_only_destination_no_planning_coverage",
                        model_signal={
                            "ok": False,
                            "error": "discovery_only_destination_no_planning_coverage",
                            "supported_clusters": self.knowledge.planning_regions(),
                        },
                    )

        if args.origin:
            prefs.origin = args.origin
        if args.start_date:
            prefs.start_date = args.start_date
        if args.days:
            prefs.days = args.days
        if args.interests:
            prefs.interests = list(args.interests)[:5]
        if args.budget:
            prefs.budget = args.budget
        if args.pace:
            prefs.pace = args.pace
        if args.travelers:
            prefs.travelers = args.travelers
        if args.child_ages is not None:
            prefs.child_ages = args.child_ages
        if args.avoid_flight is not None:
            prefs.avoid_flight = args.avoid_flight
        if args.preferred_transport_mode:
            prefs.preferred_transport_mode = args.preferred_transport_mode
        if args.transport_id:
            prefs.transport_id = args.transport_id
        if args.mobility:
            prefs.mobility = args.mobility

        if not prefs.destination_cluster:
            return ToolExecutionOutput(
                ok=False,
                tool_name="compose_itinerary",
                summary="Cần chọn một khu vực ADORA đã hỗ trợ trước khi ghép lịch trình.",
                error_code="destination_required",
                model_signal={"ok": False, "error": "destination_required"},
            )

        region = regions.REGIONS[prefs.destination_cluster]
        if prefs.days and prefs.days > region.max_days:
            return too_many_days("compose_itinerary", region, prefs.days)

        anchor = _anchor_entry_for_cluster(catalog, prefs.destination_cluster)
        if anchor is None:
            raise ValueError("cluster_anchor_unavailable")
        prefs.destination_id = str(anchor["id"])
        prefs.destination_name = CLUSTER_LABELS[prefs.destination_cluster]

        prefs.excluded_ids = [i for i in prefs.excluded_ids if i in self.knowledge.places]

        # Resolve transport option matching current constraints
        base_req = _build_smart_request(prefs, prefs.destination_id, include_transport=False)
        options = _transport_options_with_overlay(base_req, prefs.destination_cluster, self.overlay)
        selected_transport = _select_transport_option(options, prefs)
        prefs.transport_id = selected_transport.id if selected_transport else None
        gap_note = (
            None
            if selected_transport
            else transport_gap_note(
                base_req.origin,
                prefs.destination_cluster,
                options,
                preferred_mode=prefs.preferred_transport_mode,
                avoid_flight=prefs.avoid_flight,
            )
        )
        result = await smart_compose(
            base_req,
            self.knowledge,
            without_transport=selected_transport is None,
            connection=(
                selected_transport,
                return_connection(
                    selected_transport,
                    modeled_options(
                        base_req,
                        prefs.destination_cluster,
                        trip_days=base_req.days,
                        reverse=True,
                    ),
                    start_date=base_req.start_date,
                    trip_days=base_req.days,
                ),
            )
            if selected_transport
            else None,
            schedule_without_transport=selected_transport is None,
        )
        if gap_note:
            result.warnings.insert(0, gap_note)
        result.generation_receipt = build_receipt(result)

        canvas.selected_destination = _entry_to_card(
            anchor,
            provinces,
            100.0,
            [CLUSTER_STORIES[prefs.destination_cluster]],
            options,
            self.overlay,
        )
        canvas.transport_options = options
        canvas.selected_transport = selected_transport
        accom = result.composition.accommodation if result.composition else None
        if accom is not None and self.overlay is not None:
            cms_areas = self.overlay.accommodation_by_cluster.get(prefs.destination_cluster, [])
            if cms_areas:
                top_area = cms_areas[0]
                area_label = f"{top_area['area_name']} · {top_area['editorial_rationale'][:110]}"
                accom = accom.model_copy(update={"label": area_label})
        canvas.accommodation_area = accom
        canvas.composition = result
        canvas.budget_estimate = _build_budget_estimate(result)
        canvas.planning_coverage_note = gap_note
        if canvas.commercial_selection is not None:
            from app.modules.concierge.minimal_change import refresh_commercial_selection

            refresh_commercial_selection(canvas)
        updated.update(
            {"destination", "preferences", "transport", "itinerary", "budget", "accommodation"}
        )

        stop_refs = [v.place.id for d in result.days for v in d.visits]
        return ToolExecutionOutput(
            ok=True,
            tool_name="compose_itinerary",
            summary=(
                f"Đã ghép lịch trình {prefs.destination_name} {base_req.days} ngày với "
                f"{len(stop_refs)} điểm tham quan." + (f" {gap_note}" if gap_note else "")
            ),
            grounded_refs=stop_refs,
            model_signal={
                "ok": True,
                "cluster": prefs.destination_cluster,
                "days": base_req.days,
                "pace": base_req.pace,
                "status": result.status,
                "stop_count": len(stop_refs),
                "stops_per_day": [len(d.visits) for d in result.days],
                "transport_mode": canvas.selected_transport.mode
                if canvas.selected_transport
                else None,
                "transport_id": canvas.selected_transport.id if canvas.selected_transport else None,
                "traveler_refused_flight_and_coach": prefs.refuses_intercity_transport,
                "estimated_transport_subtotal_vnd": (
                    result.composition.estimated_transport_subtotal_vnd
                    if result.composition
                    else None
                ),
                "total_trip_price_vnd": None,
                "has_editorial_area_guidance": canvas.accommodation_area is not None,
            },
        )

    async def _modify_itinerary(
        self,
        args: ModifyItineraryInput,
        canvas: JourneyCanvasState,
        updated: set[str],
    ) -> ToolExecutionOutput:
        prefs = canvas.preferences
        if not prefs.destination_cluster:
            return ToolExecutionOutput(
                ok=False,
                tool_name="modify_itinerary",
                summary="Chưa có lịch trình hiện tại để điều chỉnh; hãy chọn điểm đến trước.",
                error_code="no_active_itinerary",
                model_signal={"ok": False, "error": "no_active_itinerary"},
            )

        region = regions.REGIONS[prefs.destination_cluster]
        if args.days and args.days > region.max_days:
            return too_many_days("modify_itinerary", region, args.days)

        # J-01 Minimal-change principle: an existing itinerary keeps its exact activity set unless
        # the customer moves to another destination or explicitly asks for a new one.
        if (
            canvas.composition is not None
            and canvas.composition.composition is not None
            and canvas.composition.request.cluster == prefs.destination_cluster
            and any(day.visits for day in canvas.composition.days)
            and not args.full_regeneration
        ):
            from app.modules.concierge.minimal_change import (
                apply_minimal_change_modification,
                suggestions_for_new_days,
            )

            ideas = await suggestions_for_new_days(canvas, self.knowledge, args.days)
            if ideas and not args.add_activity_ids:
                extended = apply_minimal_change_modification(
                    args.model_copy(update={"add_activity_ids": [p.id for p in ideas]}),
                    canvas,
                    self.knowledge,
                    updated,
                    overlay=self.overlay,
                )
                if extended.ok:
                    return extended
            return apply_minimal_change_modification(
                args, canvas, self.knowledge, updated, overlay=self.overlay
            )

        if args.days is not None:
            prefs.days = args.days
        if args.budget is not None:
            prefs.budget = args.budget
        if args.pace is not None:
            prefs.pace = args.pace
        if args.travelers is not None:
            prefs.travelers = args.travelers
        if args.child_ages is not None:
            prefs.child_ages = args.child_ages
        if args.origin is not None:
            prefs.origin = args.origin
            prefs.transport_id = None
        if args.start_date is not None:
            prefs.start_date = args.start_date
        if args.avoid_flight is not None:
            prefs.avoid_flight = args.avoid_flight
            prefs.transport_id = None
        if args.preferred_transport_mode is not None:
            prefs.preferred_transport_mode = args.preferred_transport_mode
            prefs.transport_id = None
        if args.transport_id is not None:
            prefs.transport_id = args.transport_id
        if args.mobility is not None:
            prefs.mobility = args.mobility
        if args.add_interests:
            for item in args.add_interests:
                if item not in prefs.interests:
                    prefs.interests.append(item)
            prefs.interests = prefs.interests[:5]

        # Handle activity exclusion on the current itinerary safely (grounded IDs only)
        removed_ids: list[str] = []
        if args.remove_activity_id and args.remove_activity_id in self.knowledge.places:
            if args.remove_activity_id not in prefs.excluded_ids:
                prefs.excluded_ids.append(args.remove_activity_id)
                removed_ids.append(args.remove_activity_id)
        elif canvas.composition is not None and (
            args.remove_activity_on_day is not None or args.remove_activity_count > 0
        ):
            target_day_num = args.remove_activity_on_day
            count_to_remove = max(1, args.remove_activity_count)
            target_days = (
                [d for d in canvas.composition.days if d.day == target_day_num]
                if target_day_num is not None
                else list(reversed(canvas.composition.days))
            )
            for day_obj in target_days:
                for visit in reversed(day_obj.visits):
                    if len(removed_ids) >= count_to_remove:
                        break
                    pid = visit.place.id
                    if pid not in prefs.excluded_ids and pid in self.knowledge.places:
                        prefs.excluded_ids.append(pid)
                        removed_ids.append(pid)
                if len(removed_ids) >= count_to_remove:
                    break

        prefs.excluded_ids = prefs.excluded_ids[:28]

        recomposed = await self._compose_itinerary(ComposeItineraryInput(), canvas, updated)
        if not recomposed.ok:
            return recomposed

        # If user asked to drop an activity, also reduce stop count on the current day if pace
        # kept same count
        # by guaranteeing removed_ids are never present in the newly composed itinerary.
        summary = recomposed.summary
        if removed_ids:
            summary = (
                f"Đã cập nhật lịch trình và loại bỏ {len(removed_ids)} hoạt động theo yêu cầu."
            )
        return ToolExecutionOutput(
            ok=True,
            tool_name="modify_itinerary",
            summary=summary,
            grounded_refs=recomposed.grounded_refs,
            model_signal={
                **recomposed.model_signal,
                "excluded_ids_added_count": len(removed_ids),
                "total_excluded_count": len(prefs.excluded_ids),
            },
        )

    def _estimate_trip_budget(
        self,
        args: EstimateTripBudgetInput,
        canvas: JourneyCanvasState,
        updated: set[str],
    ) -> ToolExecutionOutput:
        if args.budget:
            canvas.preferences.budget = args.budget
        if args.travelers:
            canvas.preferences.travelers = args.travelers
        estimate = _build_budget_estimate(canvas.composition)
        canvas.budget_estimate = estimate
        if estimate is None:
            return ToolExecutionOutput(
                ok=False,
                tool_name="estimate_trip_budget",
                summary="Cần ghép lịch trình trước khi tạm tính chi phí di chuyển.",
                error_code="itinerary_required_for_budget",
                model_signal={"ok": False, "error": "itinerary_required_for_budget"},
            )
        updated.add("budget")
        tickets = plan_tickets(canvas)
        return ToolExecutionOutput(
            ok=True,
            tool_name="estimate_trip_budget",
            summary=(
                "Đã tạm tính chi phí di chuyển mô phỏng và vé tham quan đã có giá "
                "(lưu trú và ăn uống giữ nguyên là chưa biết)."
            ),
            grounded_refs=[],
            model_signal={
                "ok": True,
                "estimated_transport_subtotal_vnd": estimate.estimated_transport_subtotal_vnd,
                "total_trip_price_vnd": None,
                "accommodation_and_food_known": False,
                "entry_tickets_vi": tickets_sentence(tickets) if tickets else None,
            },
        )

    def _prepare_journey(
        self,
        args: PrepareJourneyInput,
        canvas: JourneyCanvasState,
        updated: set[str],
    ) -> ToolExecutionOutput:
        _refresh_save_preview(canvas)
        if not canvas.can_save_journey or canvas.save_preview is None:
            return ToolExecutionOutput(
                ok=False,
                tool_name="prepare_journey",
                summary="Hành trình chưa đủ điểm tham quan để chuẩn bị lưu.",
                error_code="journey_not_ready_to_save",
                model_signal={"ok": False, "error": "journey_not_ready_to_save"},
            )
        if args.title_hint and args.title_hint.strip():
            canvas.save_preview.suggested_title = args.title_hint.strip()[:120]
        updated.add("handoff")
        return ToolExecutionOutput(
            ok=True,
            tool_name="prepare_journey",
            summary=(
                "Bản nháp hành trình đã sẵn sàng, chờ "
                "bạn xác nhận lưu."
            ),
            grounded_refs=[canvas.save_preview.manifest_sha256],
            model_signal={
                "ok": True,
                "ready_to_save": True,
                "requires_explicit_user_confirmation": True,
                "can_auto_pay_or_book": False,
            },
        )
