"""Grounded, explainable intelligent destination matching & Gemini/fallback intent normalization."""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.models import CmsMediaAsset
from app.modules.atelier.ai_provider import AIError
from app.modules.concierge.editorial_catalog import PILOT_CLUSTER_METADATA, build_editorial_catalog
from app.modules.concierge.operational_budget import (
    evaluate_operational_status,
    free_tier_pii_blocked,
    get_dedup_cached,
    get_gemini_concurrency_semaphore,
    reconcile_operational_budget,
    reserve_operational_budget,
    set_dedup_cached,
)
from app.modules.concierge.privacy import (
    audit_outbound_payload,
    detect_prompt_injection,
    evaluate_live_authorization,
    sanitize_for_external_ai,
)
from app.modules.demo_planning import regions
from app.modules.demo_planning.itinerary import modeled_options, transport_gap_note
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.scheduling import budget_tier_for, typical_local_vnd
from app.modules.demo_planning.smart import CLUSTER_HUB, discovery
from app.modules.demo_planning.smart_schemas import SmartRequest
from app.modules.discovery_survey.schemas import (
    AiInterpretedProfile,
    CandidateMediaRef,
    DestinationCandidate,
    DestinationPreferences,
    EmotionalAnswers,
    RecommendationSnapshot,
    SeparatedKnowledgeFacts,
    TravelProfile,
)
from app.modules.discovery_survey.taxonomy import (
    CATEGORY_BY_CODE,
    classify_discovery_entry_categories,
    classify_place_categories,
)

logger = logging.getLogger("adora.discovery_survey.matching")
VN_ZONE = ZoneInfo("Asia/Ho_Chi_Minh")

CLUSTER_TO_DEST_ID = {key: regions.destination_id(key) for key in regions.READY}
# A short list a person can compare; every other region stays reachable from its own page.
MAX_CANDIDATES = 8
MAX_FILTER_REASONS = 8

_TAG_TO_INTENTS: dict[str, tuple[str, ...]] = {
    "need_calm": ("relaxation", "wellness", "nature"),
    "curious": ("discovery", "culture"),
    "tired_city": ("nature", "relaxation"),
    "celebrate": ("romantic", "relaxation"),
    "family_bonding": ("family", "entertainment"),
    "recharge": ("relaxation", "wellness"),
    "cultural_depth": ("culture", "discovery"),
    "scenic_nature": ("nature", "discovery"),
    "fun_variety": ("entertainment", "family"),
    "local_rhythm": ("culture", "food", "discovery"),
    "unhurried_pace": ("relaxation",),
    "shared_memories": ("romantic", "family"),
    "architecture_stories": ("culture", "discovery"),
    "nature_views": ("nature", "relaxation"),
    "transparent_budget": ("discovery",),
}


def _whole_words(alternatives: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{alternatives})\b", re.I)


# Matched as whole words on NFC text: "hồ" is not "hồi" or "Hồ Chí Minh", nor "thông" "thông tin".
_VN_KEYWORD_INTENTS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (
        _whole_words(r"thư\s*giãn|nghỉ\s*ngơi|yên\s*tĩnh|chậm|xả\s*stress|bình\s*yên"),
        ("relaxation", "wellness"),
    ),
    (
        _whole_words(
            r"thiên\s*nhiên|rừng|thông(?!\s+(?:tin|báo|thường|qua|minh))|núi|cao\s*nguyên"
            r"|biển|đảo(?!\s+(?:lộn|ngược))|hồ(?!\s+chí)|cảnh\s*đẹp"
        ),
        ("nature",),
    ),
    (
        _whole_words(
            r"văn\s*hóa|văn\s*hoá|lịch\s*sử|bảo\s*tàng|di\s*sản|kiến\s*trúc|phố\s*cổ|chùa"
        ),
        ("culture", "discovery"),
    ),
    (
        _whole_words(r"gia\s*đình|trẻ\s*em|vui\s*chơi|giải\s*trí|công\s*viên|sôi\s*động"),
        ("family", "entertainment"),
    ),
    (
        _whole_words(r"cặp\s*đôi|lãng\s*mạn|kỷ\s*niệm|hai\s*người|người\s*yêu"),
        ("romantic", "relaxation"),
    ),
    (_whole_words(r"ẩm\s*thực|ăn\s*uống|đặc\s*sản|cà\s*phê"), ("food", "culture")),
    (_whole_words(r"khám\s*phá|trải\s*nghiệm\s*mới|một\s*mình|tự\s*do"), ("discovery",)),
)


def _deterministic_normalize(
    emotional: EmotionalAnswers,
    prefs: DestinationPreferences,
    profile: TravelProfile,
    *,
    fallback_reason: str | None = None,
) -> AiInterpretedProfile:
    intents: list[str] = []

    def _add(*items: str) -> None:
        for item in items:
            if item not in intents:
                intents.append(item)

    for tag in (
        *emotional.mood_tags,
        *emotional.desired_outcome_tags,
        *emotional.meaningful_tags,
    ):
        _add(*_TAG_TO_INTENTS.get(tag, ()))

    combined_text = " ".join(
        part
        for part in (
            emotional.mood_text,
            emotional.desired_outcome_text,
            emotional.meaningful_text,
        )
        if part.strip()
    )
    sanitized_text, redactions = sanitize_for_external_ai(combined_text)
    for pattern, mapped in _VN_KEYWORD_INTENTS:
        if pattern.search(unicodedata.normalize("NFC", sanitized_text)):
            _add(*mapped)

    for code in prefs.category_codes:
        spec = CATEGORY_BY_CODE.get(code)
        if spec:
            _add(*spec.mapped_intents)

    if profile.companions == "couple":
        _add("romantic")
    elif profile.companions == "family":
        _add("family")
    elif profile.companions == "solo":
        _add("discovery")

    if not intents:
        intents = ["discovery", "relaxation"]

    inferred_pace: Literal["slow", "balanced", "active"] = profile.pace
    if (
        "need_calm" in emotional.mood_tags
        or "unhurried_pace" in emotional.meaningful_tags
        or profile.mobility_preferences != "standard"
    ):
        inferred_pace = "slow"
    elif "fun_variety" in emotional.desired_outcome_tags and profile.pace == "active":
        inferred_pace = "active"

    top_vi_map = {
        "relaxation": "thư giãn",
        "nature": "thiên nhiên",
        "culture": "văn hóa – di sản",
        "discovery": "khám phá địa phương",
        "family": "gắn kết gia đình",
        "entertainment": "giải trí",
        "romantic": "không gian cặp đôi",
        "food": "ẩm thực",
        "wellness": "tái tạo nhịp nghỉ",
        "adventure": "ngoài trời",
    }
    labels = [top_vi_map.get(i, i) for i in intents[:4]]
    pace_vi = (
        "thong thả"
        if inferred_pace == "slow"
        else "linh hoạt"
        if inferred_pace == "balanced"
        else "năng động"
    )
    summary_vi = (
        f"Ưu tiên {', '.join(labels)} với nhịp đi {pace_vi}, "
        f"phù hợp nhóm {profile.travelers} người."
    )
    caveats = [
        "Tổng hợp từ câu trả lời khảo sát bằng bộ quy tắc xác định nội bộ (không "
        "dùng AI bên ngoài)."
    ]
    if redactions:
        caveats.append("Thông tin nhạy cảm cá nhân trong văn bản tự do đã được ẩn tự động.")
    if profile.review_importance == "high":
        caveats.append(
            "Đã ghi nhận ưu tiên xem đánh giá du khách; dữ liệu hiện tại chưa có điểm "
            "xếp hạng đã xác thực."
        )

    return AiInterpretedProfile(
        normalization_source="deterministic_fallback",
        model_name=None,
        fallback_reason=fallback_reason,
        normalized_intents=intents[:6],
        inferred_pace=inferred_pace,
        summary_vi=summary_vi,
        caveats=caveats,
    )


async def normalize_survey_intent(
    session: AsyncSession,
    settings: Settings,
    *,
    emotional: EmotionalAnswers,
    prefs: DestinationPreferences,
    profile: TravelProfile,
    actor_key: str,
    ai_consent: bool,
    kill_switch_active: bool = False,
) -> AiInterpretedProfile:
    """Normalize Vietnamese survey reflections via Gemini when authorized, else deterministic."""
    has_free_text = any(
        t.strip()
        for t in (emotional.mood_text, emotional.desired_outcome_text, emotional.meaningful_text)
    )
    if not has_free_text:
        return _deterministic_normalize(
            emotional, prefs, profile, fallback_reason="structured_choices_only"
        )

    raw_combined = " | ".join(
        t.strip()
        for t in (emotional.mood_text, emotional.desired_outcome_text, emotional.meaningful_text)
        if t.strip()
    )
    if detect_prompt_injection(raw_combined):
        return _deterministic_normalize(
            emotional, prefs, profile, fallback_reason="prompt_injection_guarded"
        )

    if kill_switch_active:
        return _deterministic_normalize(
            emotional, prefs, profile, fallback_reason="admin_kill_switch_active"
        )
    if not ai_consent:
        return _deterministic_normalize(
            emotional, prefs, profile, fallback_reason="ai_consent_not_granted"
        )

    # Check active Gemini profile (free_operational / operational / bounded / disabled)
    use_db_operational = settings.gemini_profile_mode in {"operational", "free_operational"}
    if settings.gemini_profile_mode == "disabled":
        return _deterministic_normalize(
            emotional, prefs, profile, fallback_reason="gemini_profile_disabled"
        )
    if use_db_operational:
        op_status = await evaluate_operational_status(
            session, settings, kill_switch_active=kill_switch_active
        )
        if not op_status.operational_authorized:
            return _deterministic_normalize(
                emotional, prefs, profile, fallback_reason=op_status.reason
            )
        runtime_model = op_status.runtime_model
    else:
        auth = evaluate_live_authorization(settings)
        if not auth.authorized:
            return _deterministic_normalize(emotional, prefs, profile, fallback_reason=auth.reason)
        runtime_model = auth.runtime_model

    # Sanitize & audit outbound payload strictly (zero PII, zero raw dataset IDs)
    mood_clean, r1 = sanitize_for_external_ai(emotional.mood_text)
    outcome_clean, r2 = sanitize_for_external_ai(emotional.desired_outcome_text)
    meaningful_clean, r3 = sanitize_for_external_ai(emotional.meaningful_text)
    if settings.gemini_profile_mode == "free_operational" and free_tier_pii_blocked(
        [*r1, *r2, *r3]
    ):
        return _deterministic_normalize(
            emotional, prefs, profile, fallback_reason="free_tier_pii_blocked"
        )

    # Short-lived deduplication protects Gemini Free Tier RPM against rapid repeated clicks.
    dedup_key = (
        f"survey:{runtime_model}:{mood_clean}|{outcome_clean}|{meaningful_clean}"
        f"|{profile.companions}|{profile.pace}"
    )
    cached_profile = get_dedup_cached(dedup_key)
    if isinstance(cached_profile, AiInterpretedProfile):
        return cached_profile
    payload_contents = [
        {
            "role": "user",
            "parts": [
                {
                    "text": json.dumps(
                        {
                            "task": "normalize_travel_survey_intents",
                            "mood": mood_clean,
                            "desired_outcome": outcome_clean,
                            "meaningful": meaningful_clean,
                            "companions": profile.companions,
                            "preferred_pace": profile.pace,
                            "allowed_intents": [
                                "relaxation",
                                "nature",
                                "culture",
                                "discovery",
                                "adventure",
                                "family",
                                "wellness",
                                "entertainment",
                                "food",
                                "romantic",
                            ],
                        },
                        ensure_ascii=False,
                    )
                }
            ],
        }
    ]
    try:
        audit_outbound_payload(payload_contents)
    except AIError:
        return _deterministic_normalize(
            emotional, prefs, profile, fallback_reason="privacy_guard_blocked"
        )

    reservation_key = f"survey_norm:{uuid4().hex}"
    reserved_in_db = False
    if use_db_operational:
        try:
            await reserve_operational_budget(
                session,
                settings,
                reservation_key=reservation_key,
                actor_key=actor_key,
                operation="survey_normalize",
                estimated_input_tokens=450,
                max_output_tokens=256,
                kill_switch_active=kill_switch_active,
            )
            reserved_in_db = True
        except AIError as exc:
            return _deterministic_normalize(emotional, prefs, profile, fallback_reason=exc.code)

    assert settings.gemini_api_key is not None
    try:
        client = genai.Client(
            api_key=settings.gemini_api_key.get_secret_value(),
            http_options=types.HttpOptions(
                timeout=min(15, settings.gemini_timeout_seconds) * 1000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        system_prompt = (
            "You normalize Vietnamese travel survey reflections into strict JSON: "
            '{"intents": [up to 5 from allowed_intents], "pace": "slow"|"balanced"|"active", '
            '"summary_vi": "1 concise Vietnamese sentence"}. '
            "Never diagnose mental health or promise therapeutic outcomes. Return JSON only."
        )
        semaphore = get_gemini_concurrency_semaphore(settings.gemini_max_concurrent_requests)
        async with semaphore, client.aio as asynchronous:
            prompt_payload = json.dumps(
                {
                    "task": "normalize_travel_survey_intents",
                    "mood": mood_clean,
                    "desired_outcome": outcome_clean,
                    "meaningful": meaningful_clean,
                    "companions": profile.companions,
                    "preferred_pace": profile.pace,
                    "allowed_intents": [
                        "relaxation",
                        "nature",
                        "culture",
                        "discovery",
                        "adventure",
                        "family",
                        "wellness",
                        "entertainment",
                        "food",
                        "romantic",
                    ],
                },
                ensure_ascii=False,
            )
            response = await asynchronous.models.generate_content(
                model=runtime_model,
                contents=prompt_payload,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.2,
                    max_output_tokens=256,
                    response_mime_type="application/json",
                ),
            )
        usage = response.usage_metadata
        in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
        out_tok = int(getattr(usage, "candidates_token_count", 0) or 0) + int(
            getattr(usage, "thoughts_token_count", 0) or 0
        )
        if reserved_in_db:
            await reconcile_operational_budget(
                session,
                reservation_key,
                status="completed",
                actual_input_tokens=in_tok,
                actual_output_tokens=out_tok,
                http_status=200,
            )

        parsed = json.loads(response.text or "{}")
        allowed_set = {
            "relaxation",
            "nature",
            "culture",
            "discovery",
            "adventure",
            "family",
            "wellness",
            "entertainment",
            "food",
            "romantic",
        }
        norm_intents = [
            i for i in parsed.get("intents", []) if isinstance(i, str) and i in allowed_set
        ]
        if not norm_intents:
            raise ValueError("empty_normalized_intents")
        pace_raw = parsed.get("pace")
        inferred_pace: Literal["slow", "balanced", "active"] = (
            pace_raw if pace_raw in {"slow", "balanced", "active"} else profile.pace
        )
        summary_vi = str(parsed.get("summary_vi") or "").strip()[:280]
        if not summary_vi:
            raise ValueError("empty_summary")

        result_profile = AiInterpretedProfile(
            normalization_source="gemini",
            model_name=runtime_model,
            fallback_reason=None,
            normalized_intents=norm_intents[:6],
            inferred_pace=inferred_pace,
            summary_vi=summary_vi,
            caveats=[
                "Dịch vụ AI bên ngoài chỉ tóm tắt sở thích bạn mô tả; việc lọc và xếp hạng điểm "
                "đến do ADORA thực hiện."
            ],
        )
        set_dedup_cached(dedup_key, result_profile)
        return result_profile
    except genai_errors.APIError as api_exc:
        fb_code = "ai_rate_limited" if api_exc.code == 429 else "provider_unavailable"
        logger.warning("Survey Gemini API error fallback: status=%s code=%s", api_exc.code, fb_code)
        if reserved_in_db:
            await reconcile_operational_budget(
                session,
                reservation_key,
                status="failed_unknown",
                http_status=api_exc.code,
                error_code=fb_code,
            )
        return _deterministic_normalize(emotional, prefs, profile, fallback_reason=fb_code)
    except Exception as exc:
        logger.warning("Survey Gemini normalization fallback: exc=%s", type(exc).__name__)
        if reserved_in_db:
            await reconcile_operational_budget(
                session,
                reservation_key,
                status="failed_unknown",
                error_code=type(exc).__name__,
            )
        return _deterministic_normalize(
            emotional, prefs, profile, fallback_reason="provider_unavailable"
        )


async def _load_published_media_by_slug(
    session: AsyncSession,
) -> dict[str, CmsMediaAsset]:
    rows = (
        await session.scalars(
            select(CmsMediaAsset)
            .where(
                CmsMediaAsset.status == "published",
                CmsMediaAsset.allowed_scope == "customer_presentation",
                CmsMediaAsset.processing_status == "ready",
            )
            .order_by(
                CmsMediaAsset.is_representative.desc(),
                CmsMediaAsset.display_order.asc(),
                CmsMediaAsset.published_at.desc(),
            )
        )
    ).all()
    by_slug: dict[str, CmsMediaAsset] = {}
    for row in rows:
        slug_key = row.target_slug.lower()
        if slug_key not in by_slug:
            by_slug[slug_key] = row
    return by_slug


def _vnd(amount: int) -> str:
    return f"{amount:,}\u00a0₫".replace(",", ".")


def _effective_group_budget_vnd(profile: TravelProfile) -> int | None:
    if profile.total_budget_vnd is None:
        return None
    if profile.budget_scope == "per_person":
        return profile.total_budget_vnd * profile.travelers
    return profile.total_budget_vnd


def budget_tier(profile: TravelProfile) -> Literal["low", "balanced", "comfortable"] | None:
    """Spending tier of a stated budget. No stated budget means no tier, never a guess."""
    total = _effective_group_budget_vnd(profile)
    return None if total is None else budget_tier_for(total)


@dataclass(frozen=True)
class ClusterTransport:
    group_roundtrip_vnd: int
    per_person_roundtrip_vnd: int
    oneway_door_minutes: int | None
    mode: Literal["flight", "coach", "local"] | None  # None: ADORA models no acceptable route
    note_vi: str | None = None


def _estimate_local_mobility_vnd(profile: TravelProfile, *, intercity: bool) -> int:
    return typical_local_vnd(
        days=profile.days,
        pace=profile.pace,
        travelers=profile.travelers,
        mobility="car" if profile.travelers <= 4 else "minibus",
        intercity=intercity,
        half_day=profile.duration_kind == "half_day",
    )


def _estimate_transport_for_cluster(cluster: str, profile: TravelProfile) -> ClusterTransport:
    """Round trip from the traveler's real origin; a missing route is reported, never replaced."""
    if profile.departure_origin == CLUSTER_HUB[cluster]:
        return ClusterTransport(0, 0, 20, "local")
    request = SmartRequest(
        destination_id=CLUSTER_TO_DEST_ID[cluster],
        origin=profile.departure_origin,
        start_date=profile.start_date
        or (datetime.now(VN_ZONE).date() + timedelta(days=14)).isoformat(),
        days=max(2, profile.days),
        intents=["discovery"],
        budget=budget_tier(profile) or "balanced",
        pace=profile.pace,
        travelers=profile.travelers,
    )
    options = modeled_options(request, cluster, trip_days=profile.days)
    usable = [o for o in options if not (profile.avoid_flight and o.mode == "flight")]
    if not usable:
        return ClusterTransport(
            0,
            0,
            None,
            None,
            transport_gap_note(
                profile.departure_origin, cluster, options, avoid_flight=profile.avoid_flight
            ),
        )
    chosen = min(
        usable,
        key=lambda o: (
            (o.illustrative_fare_vnd, o.estimated_door_to_door_minutes)
            if profile.total_budget_vnd is not None
            else (o.estimated_door_to_door_minutes, o.illustrative_fare_vnd)
        ),
    )
    per_person = chosen.illustrative_fare_vnd * 2
    return ClusterTransport(
        per_person * profile.travelers,
        per_person,
        chosen.estimated_door_to_door_minutes,
        chosen.mode,
    )


async def compute_recommendations(
    session: AsyncSession,
    knowledge: Knowledge,
    *,
    emotional: EmotionalAnswers,
    prefs: DestinationPreferences,
    profile: TravelProfile,
    interpreted: AiInterpretedProfile,
) -> RecommendationSnapshot:
    """Grounded recommendation engine; never invents places or broadens hard constraints."""
    disc = discovery(knowledge)
    catalog = build_editorial_catalog(knowledge)
    media_by_slug = await _load_published_media_by_slug(session)

    places = list(knowledge.places.values())
    published = [*regions.REGIONS]
    places_by_cluster: dict[str, list[Any]] = {key: [] for key in published}
    cluster_categories: dict[str, set[str]] = {key: set() for key in published}
    cluster_cat_counts: dict[str, dict[str, int]] = {key: {} for key in published}
    for p in places:
        places_by_cluster[p.cluster].append(p)
        for cat in classify_place_categories(p):
            cluster_categories[p.cluster].add(cat)
            cluster_cat_counts[p.cluster][cat] = cluster_cat_counts[p.cluster].get(cat, 0) + 1

    group_budget_vnd = _effective_group_budget_vnd(profile)
    requested_cats = [c for c in prefs.category_codes if c in CATEGORY_BY_CODE]
    requested_intents = list(interpreted.normalized_intents)

    candidates: list[DestinationCandidate] = []
    filtered_out: list[dict[str, Any]] = []

    for cluster in knowledge.planning_regions():
        meta, region = PILOT_CLUSTER_METADATA[cluster], regions.REGIONS[cluster]
        dest_id, slug = CLUSTER_TO_DEST_ID[cluster], region.slug
        c_places = places_by_cluster.get(cluster, [])
        avail_cats = cluster_categories.get(cluster, set())
        matched_cats = [c for c in requested_cats if c in avail_cats]
        missing_cats = [c for c in requested_cats if c not in avail_cats]

        # 1. Hard constraint: strict category match NEVER silently broadened
        if prefs.strict_category_match and requested_cats and missing_cats:
            missing_labels = [CATEGORY_BY_CODE[c].label_vi for c in missing_cats]
            filtered_out.append(
                {
                    "destination_id": dest_id,
                    "display_name": meta["name"],
                    "reason_code": "strict_category_unmatched",
                    "reason_vi": (
                        f"{meta['name']} không đáp ứng đủ toàn bộ danh mục lọc chặt: "
                        f"{', '.join(missing_labels)}."
                    ),
                }
            )
            continue

        # A trip is never stretched over more days than the checked sights can fill.
        if profile.days > region.max_days:
            filtered_out.append(
                {
                    "destination_id": dest_id,
                    "display_name": meta["name"],
                    "reason_code": "days_beyond_verified_coverage",
                    "reason_vi": (
                        f"{meta['name']} hiện có đủ địa điểm đã kiểm tra cho tối đa "
                        f"{region.max_days} ngày, ít hơn {profile.days} ngày bạn chọn."
                    ),
                }
            )
            continue

        # 2. Compute simulated transport & geographic feasibility
        transport = _estimate_transport_for_cluster(cluster, profile)
        min_door_min, best_mode = transport.oneway_door_minutes, transport.mode
        local_mobility_vnd = _estimate_local_mobility_vnd(profile, intercity=best_mode != "local")
        subtotal_vnd = transport.group_roundtrip_vnd + local_mobility_vnd

        # Hard constraint: half-day or one-day trips cannot require > 180m one-way door-to-door
        if profile.duration_kind == "half_day" and (min_door_min is None or min_door_min > 90):
            filtered_out.append(
                {
                    "destination_id": dest_id,
                    "display_name": meta["name"],
                    "reason_code": "half_day_geographic_infeasible",
                    "reason_vi": (
                        f"Chuyến đi nửa ngày từ {profile.departure_origin} không khả thi để di "
                        "chuyển"
                        f" tới {meta['name']}"
                        + (f" (ước tính {min_door_min} phút/chiều)." if min_door_min else ".")
                    ),
                }
            )
            continue
        if profile.duration_kind == "one_day" and (min_door_min is None or min_door_min > 240):
            filtered_out.append(
                {
                    "destination_id": dest_id,
                    "display_name": meta["name"],
                    "reason_code": "one_day_geographic_infeasible",
                    "reason_vi": (
                        f"Chuyến đi 1 ngày từ {profile.departure_origin} tới {meta['name']} "
                        + (
                            f"cần khoảng {min_door_min} phút/chiều, không đủ thời gian tham quan."
                            if min_door_min
                            else "chưa có tuyến di chuyển phù hợp trong dữ liệu ADORA."
                        )
                    ),
                }
            )
            continue

        # 3. Hard constraint: total budget compatibility (simulated transport + local mobility)
        budget_fit: Literal["within_budget", "tight", "unknown", "over_budget"] = "unknown"
        if group_budget_vnd is not None:
            if subtotal_vnd > group_budget_vnd:
                filtered_out.append(
                    {
                        "destination_id": dest_id,
                        "display_name": meta["name"],
                        "reason_code": "budget_below_simulated_travel_subtotal",
                        "reason_vi": (
                            f"Chi phí di chuyển & nội vùng mô phỏng cho {meta['name']} "
                            f"(~{_vnd(subtotal_vnd)}) vượt ngân sách "
                            f"({_vnd(group_budget_vnd)})."
                        ),
                    }
                )
                continue
            if best_mode is not None:
                budget_fit = (
                    "tight" if subtotal_vnd > int(group_budget_vnd * 0.72) else "within_budget"
                )

        # 4. Transparent multi-factor scoring
        score = 35
        reasons: list[str] = []

        # Category fit
        if requested_cats:
            cat_ratio = len(matched_cats) / len(requested_cats)
            score += int(round(cat_ratio * 30))
            if matched_cats:
                cat_labels = [
                    f"{CATEGORY_BY_CODE[c].label_vi} ({cluster_cat_counts[cluster].get(c, 0)} điểm)"
                    for c in matched_cats[:3]
                ]
                reasons.append(f"Khớp danh mục ưu tiên: {', '.join(cat_labels)}.")
        else:
            score += 12

        # Intent fit (emotional + profile)
        cluster_intents = set(meta.get("intents") or [])
        if cluster_cat_counts[cluster].get("entertainment", 0) > 0:
            cluster_intents.update({"entertainment", "family"})
        cluster_intents.update(region.text["suits"])

        matched_intents = [i for i in requested_intents if i in cluster_intents]
        score += min(22, len(matched_intents) * 7)
        if matched_intents:
            reasons.append(f"Phù hợp định hướng cảm xúc và gu trải nghiệm ({meta['tagline']}).")

        # Companion & duration suitability
        companion_reason = region.text["companions"].get(profile.companions)
        if companion_reason:
            score += 8
            reasons.append(companion_reason)
        elif (
            profile.companions == "family"
            and cluster_cat_counts[cluster].get("entertainment", 0) >= 2
        ):
            score += 8
            reasons.append(
                f"Có {cluster_cat_counts[cluster].get('entertainment', 0)} điểm công viên/giải trí "
                f"phù hợp cho nhóm gia đình."
            )

        # Geographic convenience
        if best_mode == "local":
            score += 10
            reasons.append(
                f"Xuất phát ngay tại khu vực {meta['name']}, tối ưu thời gian & ngân sách."
            )
        elif min_door_min is not None and min_door_min <= 240:
            score += 4
            reasons.append(
                f"Kết nối di chuyển mô phỏng từ {profile.departure_origin} khoảng "
                f"{min_door_min} phút/chiều."
            )

        # Depth & quality bonus
        score += min(6, len(c_places) // 35)
        score = max(1, min(99, score))

        # Governed media resolution
        pub_media = media_by_slug.get(slug) or media_by_slug.get(cluster)
        if pub_media is not None:
            media_ref = CandidateMediaRef(
                asset_id=str(pub_media.id),
                url=f"/api/customer/concierge?action=media&id={pub_media.id}&variant=card&v={pub_media.version_no}",
                fallback_art_slug=slug,
                alt_text=pub_media.alt_text,
                attribution=pub_media.attribution_text,
                storage_provider=pub_media.storage_provider,
            )
        else:
            media_ref = CandidateMediaRef(
                asset_id=None,
                url=meta["hero_image"],
                fallback_art_slug=slug,
                alt_text=f"Hình ảnh biên tập điểm đến {meta['name']}",
                attribution="ADORA Editorial Reference" if meta["hero_image"] else None,
                storage_provider="editorial_fallback",
            )

        limitations = [
            *([transport.note_vi] if transport.note_vi else []),
            "Chi phí vận chuyển/nội vùng là giá trị mô phỏng; giá lưu trú, vé tham "
            "quan và ăn uống chưa có báo giá xác thực.",
            "Giờ mở cửa và tình trạng hoạt động thực tế cần kiểm tra trực tiếp trước ngày đi.",
        ]
        if profile.review_importance == "high":
            limitations.append(
                "Dữ liệu chưa có điểm đánh giá cộng đồng đã xác thực; ADORA không tự tạo nhận xét."
            )
        if len(region.areas) > 1 and profile.days < 2:
            limitations.append(
                "Chuyến đi 1 ngày chỉ nên tập trung 1 khu vực "
                f"({' hoặc '.join(a.label for a in region.areas)}), không ghép nhiều nơi."
            )

        characteristics = [
            f"{len(c_places)} điểm tham quan & hoạt động",
            meta["region_label"],
            meta["exploration_style"],
        ]

        fit_label = (
            "Rất phù hợp"
            if score >= 85
            else ("Phù hợp cao" if score >= 70 else ("Phù hợp" if score >= 55 else "Đáng cân nhắc"))
        )

        candidates.append(
            DestinationCandidate(
                destination_id=dest_id,
                slug=slug,
                display_name=meta["name"],
                province_code=meta["province_code"],
                province_name=meta["province_name"],
                cluster=cluster,
                coverage_tier="itinerary_ready",
                itinerary_ready=True,
                activity_count=len(c_places),
                discovery_ref_count=5,
                match_score=score,
                fit_label_vi=fit_label,
                match_reasons=reasons[:4],
                matched_categories=matched_cats,
                matched_intents=matched_intents,
                tagline=meta["tagline"],
                characteristics=characteristics,
                # An unmodeled route has an unknown price, not a free one.
                estimated_transport_roundtrip_group_vnd=(
                    transport.group_roundtrip_vnd if best_mode else None
                ),
                estimated_transport_per_person_vnd=(
                    transport.per_person_roundtrip_vnd if best_mode else None
                ),
                estimated_local_mobility_group_vnd=local_mobility_vnd,
                estimated_travel_subtotal_group_vnd=subtotal_vnd,
                min_door_to_door_minutes=min_door_min,
                recommended_days_min=1 if best_mode == "local" else 2,
                recommended_days_max=region.recommended_days,
                budget_fit=budget_fit,
                media=media_ref,
                data_limitations=limitations,
                provenance_summary=(
                    "Dữ liệu địa lý đối chiếu Overture (CDLA-Permissive-2.0) & GeoNames/HDX (CC-BY)"
                    if knowledge.catalog_profile == "public_unrestricted"
                    else "Điểm tham quan do ADORA chọn lọc, đối chiếu Wikidata & Wikipedia"
                    if knowledge.catalog_profile == "verified_attractions"
                    else "Dữ liệu địa lý đối chiếu OpenStreetMap (ODbL) & Overture"
                ),
            )
        )

    candidates.sort(key=lambda c: (-c.match_score, -c.activity_count, c.destination_id))
    candidates = candidates[:MAX_CANDIDATES]

    # Build Discovery-Only nationwide highlights (155 GeoNames refs across 31 provinces)
    # Clearly distinguished as discovery_only — NEVER fabricated into multi-day itineraries!
    discovery_highlights: list[DestinationCandidate] = []
    # Only include discovery-only highlights if strict category match didn't reject everything
    strict_has_zero_available = prefs.strict_category_match and any(
        c in {"camping"} for c in requested_cats
    )
    if not strict_has_zero_available:
        seen_provinces: set[str] = set()
        disc_entries = [e for e in catalog["entries"] if not e["planning_eligible"]]
        scored_disc: list[tuple[int, dict[str, Any], list[str]]] = []
        for item in disc_entries:
            if item["reference_kind"] != "attraction":
                continue
            raw_entry = next((e for e in disc["entries"] if e["id"] == item["id"]), None)
            if raw_entry is None:
                continue
            checked = knowledge.reading.get(item["id"])
            if checked is not None and checked.cluster in regions.READY:
                continue  # its region is already scored above as a whole
            item_cats = (
                classify_place_categories(checked)
                if checked is not None
                else classify_discovery_entry_categories(raw_entry)
            )
            matched_c = [c for c in requested_cats if c in item_cats]
            if (
                prefs.strict_category_match
                and requested_cats
                and len(matched_c) < len(requested_cats)
            ):
                continue
            matched_i = [i for i in requested_intents if i in item["intent_tags"]]
            d_score = 20 + len(matched_c) * 18 + len(matched_i) * 8
            scored_disc.append((d_score, item, matched_c))
        scored_disc.sort(key=lambda t: (-t[0], t[1]["id"]))
        for d_score, item, matched_c in scored_disc:
            pcode = item["province_code"]
            if pcode in seen_provinces:
                continue
            seen_provinces.add(pcode)
            pub_media = media_by_slug.get(item["slug"])
            discovery_highlights.append(
                DestinationCandidate(
                    destination_id=item["id"],
                    slug=item["slug"],
                    display_name=f"{item['display_name']} ({item['province_name']})",
                    province_code=pcode,
                    province_name=item["province_name"],
                    cluster="discovery-only",
                    coverage_tier="discovery_only",
                    itinerary_ready=False,
                    activity_count=0,
                    discovery_ref_count=5,
                    match_score=min(75, d_score),
                    fit_label_vi="Thông tin khám phá",
                    match_reasons=[
                        f"Địa điểm khám phá tại {item['province_name']} ({item['type_label_vi']}).",
                        "Mới có trong danh mục khám phá — chưa đủ hoạt "
                        "động để tự ghép lịch trình nhiều ngày.",
                    ],
                    matched_categories=matched_c,
                    matched_intents=[i for i in requested_intents if i in item["intent_tags"]],
                    tagline=item["editorial_summary"],
                    characteristics=[
                        item["type_label_vi"],
                        f"Tỉnh/thành: {item['province_name']}",
                        "Chỉ hỗ trợ khám phá (chưa xếp lịch trình chi tiết)",
                    ],
                    budget_fit="unknown",
                    media=CandidateMediaRef(
                        asset_id=str(pub_media.id) if pub_media else None,
                        url=(
                            f"/api/customer/concierge?action=media&id={pub_media.id}&variant=card&v={pub_media.version_no}"
                            if pub_media
                            else None
                        ),
                        fallback_art_slug=item["slug"],
                        alt_text=item["display_name"],
                        attribution=pub_media.attribution_text
                        if pub_media
                        else None
                        if item["id"] in knowledge.reading
                        else "GeoNames CC-BY-4.0",
                        storage_provider=pub_media.storage_provider
                        if pub_media
                        else "editorial_fallback",
                    ),
                    data_limitations=[
                        "ADORA đã kiểm tra địa điểm này, nhưng khu vực chưa đủ điểm tham quan để "
                        "ghép lịch trình chi tiết."
                        if item["id"] in knowledge.reading
                        else "Điểm đến này hiện chỉ có thông tin vị trí (GeoNames CC-BY-4.0), "
                        "chưa có danh sách hoạt động đủ sâu để ghép lịch trình chi tiết.",
                        "ADORA không tự bịa điểm tham quan, khách sạn hay tuyến vận chuyển cho "
                        "vùng chưa hỗ trợ.",
                    ],
                    provenance_summary=(
                        "Đối chiếu Wikidata & Wikipedia"
                        if item["id"] in knowledge.reading
                        else "GeoNames CC-BY-4.0 · HDX COD-AB v02"
                    ),
                )
            )
            if len(discovery_highlights) >= 4:
                break

    empty_msg: str | None = None
    relaxations: list[str] = []
    if not candidates:
        empty_msg = (
            "Không tìm thấy điểm đến đủ hoạt động và đáp ứng cùng lúc các điều kiện bắt buộc "
            "bạn đã chọn. ADORA không tự nới điều kiện của bạn."
        )
        if prefs.strict_category_match:
            relaxations.append(
                "Tắt chế độ lọc chặt danh mục hoặc bỏ chọn danh mục chưa có dữ liệu xác thực."
            )
        if group_budget_vnd is not None:
            relaxations.append(
                "Tăng ngân sách di chuyển dự kiến hoặc chọn điểm đến ngay gần điểm xuất phát."
            )
        if profile.duration_kind in {"half_day", "one_day"}:
            relaxations.append(
                "Tăng thời lượng sang 2–3 ngày để mở rộng điểm đến cần di chuyển liên tỉnh."
            )

    facts = SeparatedKnowledgeFacts(
        user_provided_facts={
            "emotional_answers": emotional.model_dump(mode="json"),
            "destination_preferences": prefs.model_dump(mode="json"),
            "travel_profile": profile.model_dump(mode="json"),
            "effective_group_budget_vnd": group_budget_vnd,
        },
        ai_interpreted_preferences=interpreted.model_dump(mode="json"),
        hard_constraints={
            "strict_category_match": prefs.strict_category_match,
            "requested_categories": requested_cats,
            "departure_origin": profile.departure_origin,
            "duration_kind": profile.duration_kind,
            "days": profile.days,
            "effective_group_budget_vnd": group_budget_vnd,
            "avoid_flight": profile.avoid_flight,
        },
        soft_preferences={
            "normalized_intents": interpreted.normalized_intents,
            "companions": profile.companions,
            "pace": interpreted.inferred_pace,
            "review_importance": profile.review_importance,
            "mobility_preferences": profile.mobility_preferences,
        },
        database_sourced_facts={
            "dataset_manifest_sha256": knowledge.manifest_sha256,
            "national_discovery_refs": len(disc["entries"]),
            "pilot_activity_refs": len(places),
            "itinerary_ready_clusters": knowledge.planning_regions(),
        },
        estimated_values={
            "local_mobility_group_vnd": _estimate_local_mobility_vnd(
                profile, intercity=profile.departure_origin not in CLUSTER_HUB.values()
            ),
            "visit_duration_per_stop_minutes": 60,
        },
        simulated_service_data={
            "planning_service_sku": "ADORA-PLANNING-DEMO",
            "planning_service_fee_vnd": 100_000,
            "payment_mode": "simulated_only",
        },
        unknown_information=[
            "Giá phòng lưu trú thực tế và tình trạng còn phòng.",
            "Giá vé và giờ mở cửa của những điểm ADORA chưa xác nhận được; chi phí ăn uống.",
            "Điểm xếp hạng và nhận xét du khách đã xác thực.",
            "Điều kiện tiếp cận thực tế tại hiện trường cho nhu cầu di chuyển đặc biệt.",
        ],
    )

    return RecommendationSnapshot(
        generated_at=datetime.now(UTC),
        dataset_manifest_sha256=knowledge.manifest_sha256,
        candidates=candidates,
        discovery_only_highlights=discovery_highlights,
        filtered_out_reasons=filtered_out[:MAX_FILTER_REASONS],
        empty_state_message_vi=empty_msg,
        suggested_relaxations=relaxations,
        facts_separation=facts,
    )
