"""FastAPI routes for ADORA V2.1-03 Survey-Driven Intelligent Travel Discovery."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.models.atelier import AtelierSession
from app.domain.models.discovery_survey import DiscoverySurvey
from app.infrastructure.database import get_session
from app.modules.admin.runtime_catalog import load_published_runtime_overlay
from app.modules.concierge.editorial_catalog import PILOT_CLUSTER_METADATA, get_cached_knowledge
from app.modules.concierge.router import optional_principal
from app.modules.concierge.schemas import CONCIERGE_CONTRACT
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.local_safety import local_customer_target
from app.modules.demo_planning.regions import (
    DISCOVERY_ONLY,
    ORIGINAL,
    cluster_of_destination,
)
from app.modules.discovery_survey.composer import (
    DEST_ID_TO_CLUSTER,
    compose_confirmed_itinerary,
    list_eligible_activities_for_destination,
    validate_confirmed_selection,
)
from app.modules.discovery_survey.matching import compute_recommendations, normalize_survey_intent
from app.modules.discovery_survey.schemas import (
    ActivityListResponse,
    AiInterpretedProfile,
    AttachSurveyRequest,
    CompleteSurveyRequest,
    ComposeJourneyResponse,
    CompositionConflictReport,
    ConfirmAndComposeRequest,
    CreateSurveyRequest,
    DestinationPreferences,
    DiscoverySurveyView,
    EmotionalAnswers,
    RecommendationSnapshot,
    SelectActivitiesRequest,
    SelectDestinationRequest,
    SurveyStage,
    SurveyStatus,
    SurveyTaxonomyResponse,
    TravelProfile,
    UpdateSurveyStagesRequest,
)
from app.modules.discovery_survey.taxonomy import audit_taxonomy
from app.modules.identity.dependencies import CurrentPrincipal, get_verified_principal
from app.modules.service_commerce.selection_contract import CommercialSelectionContract

ANONYMOUS_SURVEY_RETENTION_DAYS = 7
AUTHENTICATED_SURVEY_RETENTION_DAYS = 30

router = APIRouter(
    prefix="/discovery-surveys",
    tags=["discovery-surveys"],
    dependencies=[Depends(local_customer_target)],
)

SessionDep = Annotated[AsyncSession, Depends(get_session)]
KnowledgeDep = Annotated[Knowledge, Depends(get_cached_knowledge)]
OptionalPrincipalDep = Annotated[CurrentPrincipal | None, Depends(optional_principal)]
RequiredPrincipalDep = Annotated[CurrentPrincipal, Depends(get_verified_principal)]
SurveyGuestHeader = Annotated[str | None, Header(alias="X-Adora-Survey-Guest")]


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def _load_owned_survey(
    session: AsyncSession,
    survey_id: UUID,
    principal: CurrentPrincipal | None,
    guest_token: str | None,
    *,
    for_update: bool = False,
) -> DiscoverySurvey:
    stmt = select(DiscoverySurvey).where(DiscoverySurvey.id == survey_id)
    if for_update:
        stmt = stmt.with_for_update()
    row = await session.scalar(stmt)
    if row is None or row.expires_at <= datetime.now(UTC):
        raise HTTPException(status_code=404, detail="Discovery survey not found")

    if row.user_id is not None:
        if principal is None or principal.user.id != row.user_id:
            raise HTTPException(status_code=404, detail="Discovery survey not found")
        return row

    if not guest_token or not row.guest_token_hash:
        raise HTTPException(status_code=404, detail="Discovery survey not found")
    if _hash_token(guest_token) != row.guest_token_hash:
        raise HTTPException(status_code=404, detail="Discovery survey not found")
    return row


def _to_view(row: DiscoverySurvey, *, issued_guest_token: str | None = None) -> DiscoverySurveyView:
    emotional = EmotionalAnswers.model_validate(row.emotional_answers or {})
    prefs = DestinationPreferences.model_validate(row.destination_preferences or {})
    profile = TravelProfile.model_validate(row.travel_profile or {})
    interpreted = (
        AiInterpretedProfile.model_validate(row.ai_interpreted_profile)
        if row.ai_interpreted_profile
        else None
    )
    recs = (
        RecommendationSnapshot.model_validate(row.recommendation_snapshot)
        if row.recommendation_snapshot
        else None
    )
    commercial = (
        CommercialSelectionContract.model_validate(row.commercial_selection)
        if row.commercial_selection
        else None
    )
    return DiscoverySurveyView(
        id=row.id,
        status=cast(SurveyStatus, row.status),
        stage=cast(SurveyStage, row.stage),
        owner_kind="authenticated" if row.user_id is not None else "anonymous",
        guest_token=issued_guest_token,
        emotional_answers=emotional,
        destination_preferences=prefs,
        travel_profile=profile,
        ai_interpreted_profile=interpreted,
        recommendation_snapshot=recs,
        selected_destination_id=row.selected_destination_id,
        # The column only admits the first three regions, so the destination ID decides.
        selected_destination_cluster=cluster_of_destination(row.selected_destination_id)
        or row.selected_destination_cluster,
        selected_activity_ids=list(row.selected_activity_ids or []),
        confirmed_selections_at=row.confirmed_selections_at,
        composed_conversation_id=row.composed_conversation_id,
        saved_journey_id=row.saved_journey_id,
        commercial_selection=commercial,
        created_at=row.created_at,
        updated_at=row.updated_at,
        expires_at=row.expires_at,
    )


@router.get("/taxonomy", response_model=SurveyTaxonomyResponse)
async def get_survey_taxonomy(knowledge: KnowledgeDep) -> SurveyTaxonomyResponse:
    """Return live-audited destination categories, counts, and honest dataset limitations."""
    return audit_taxonomy(knowledge)


@router.post("", response_model=DiscoverySurveyView, status_code=status.HTTP_201_CREATED)
async def create_discovery_survey(
    body: CreateSurveyRequest,
    session: SessionDep,
    principal: OptionalPrincipalDep = None,
) -> DiscoverySurveyView:
    """Start a fresh three-stage Discovery Survey draft (anonymous or authenticated)."""
    del body
    now = datetime.now(UTC)
    issued_token: str | None = None
    guest_hash: str | None = None
    if principal is None:
        issued_token = secrets.token_urlsafe(32)
        guest_hash = _hash_token(issued_token)
        expires_at = now + timedelta(days=ANONYMOUS_SURVEY_RETENTION_DAYS)
    else:
        expires_at = now + timedelta(days=AUTHENTICATED_SURVEY_RETENTION_DAYS)

    async with session.begin():
        row = DiscoverySurvey(
            user_id=principal.user.id if principal else None,
            guest_token_hash=guest_hash,
            status="in_progress",
            stage="emotional",
            emotional_answers=EmotionalAnswers().model_dump(mode="json"),
            destination_preferences=DestinationPreferences().model_dump(mode="json"),
            travel_profile=TravelProfile().model_dump(mode="json"),
            ai_interpreted_profile={},
            recommendation_snapshot={},
            selected_activity_ids=[],
            commercial_selection={},
            created_at=now,
            updated_at=now,
            expires_at=expires_at,
        )
        session.add(row)
        await session.flush()

    return _to_view(row, issued_guest_token=issued_token)


@router.get("/{survey_id}", response_model=DiscoverySurveyView)
async def get_discovery_survey(
    survey_id: UUID,
    session: SessionDep,
    principal: OptionalPrincipalDep = None,
    guest_token: SurveyGuestHeader = None,
) -> DiscoverySurveyView:
    async with session.begin():
        row = await _load_owned_survey(session, survey_id, principal, guest_token)
    return _to_view(row)


@router.patch("/{survey_id}/stages", response_model=DiscoverySurveyView)
async def update_survey_stages(
    survey_id: UUID,
    body: UpdateSurveyStagesRequest,
    session: SessionDep,
    principal: OptionalPrincipalDep = None,
    guest_token: SurveyGuestHeader = None,
) -> DiscoverySurveyView:
    """Persist Stage A / B / C survey answers during navigation. Never generates an itinerary."""
    now = datetime.now(UTC)
    async with session.begin():
        row = await _load_owned_survey(session, survey_id, principal, guest_token, for_update=True)
        if body.emotional_answers is not None:
            row.emotional_answers = body.emotional_answers.model_dump(mode="json")
        if body.destination_preferences is not None:
            row.destination_preferences = body.destination_preferences.model_dump(mode="json")
        if body.travel_profile is not None:
            row.travel_profile = body.travel_profile.model_dump(mode="json")
        if body.stage in {"emotional", "preferences", "profile"}:
            row.stage = body.stage
        row.updated_at = now
        await session.flush()
    return _to_view(row)


@router.post("/{survey_id}/complete", response_model=DiscoverySurveyView)
async def complete_discovery_survey(
    survey_id: UUID,
    body: CompleteSurveyRequest,
    session: SessionDep,
    knowledge: KnowledgeDep,
    principal: OptionalPrincipalDep = None,
    guest_token: SurveyGuestHeader = None,
) -> DiscoverySurveyView:
    """Explicit survey completion: normalize intent & compute database-backed recommendations."""
    settings = get_settings()
    now = datetime.now(UTC)
    actor_key = (
        f"user:{principal.user.id}"
        if principal is not None
        else f"guest:{_hash_token(guest_token or 'anon')[:16]}"
    )

    async with session.begin():
        row = await _load_owned_survey(session, survey_id, principal, guest_token, for_update=True)
        if body.emotional_answers is not None:
            row.emotional_answers = body.emotional_answers.model_dump(mode="json")
        if body.destination_preferences is not None:
            row.destination_preferences = body.destination_preferences.model_dump(mode="json")
        if body.travel_profile is not None:
            row.travel_profile = body.travel_profile.model_dump(mode="json")

        emotional = EmotionalAnswers.model_validate(row.emotional_answers or {})
        prefs = DestinationPreferences.model_validate(row.destination_preferences or {})
        profile = TravelProfile.model_validate(row.travel_profile or {})

        overlay = await load_published_runtime_overlay(session)
        interpreted = await normalize_survey_intent(
            session,
            settings,
            emotional=emotional,
            prefs=prefs,
            profile=profile,
            actor_key=actor_key,
            ai_consent=body.ai_consent,
            kill_switch_active=bool(overlay and overlay.ai_force_fallback_only),
        )
        recs = await compute_recommendations(
            session,
            knowledge,
            emotional=emotional,
            prefs=prefs,
            profile=profile,
            interpreted=interpreted,
        )

        row.ai_interpreted_profile = interpreted.model_dump(mode="json")
        row.recommendation_snapshot = recs.model_dump(mode="json")
        row.status = "completed"
        row.stage = "recommendations"
        # Reset stale confirmation whenever user re-completes modified survey preferences
        row.confirmed_selections_at = None
        row.updated_at = now
        await session.flush()

    return _to_view(row)


@router.post("/{survey_id}/select-destination", response_model=DiscoverySurveyView)
async def select_survey_destination(
    survey_id: UUID,
    body: SelectDestinationRequest,
    session: SessionDep,
    principal: OptionalPrincipalDep = None,
    guest_token: SurveyGuestHeader = None,
) -> DiscoverySurveyView:
    """Persist the customer's chosen destination (supports itinerary-ready or discovery-only)."""
    now = datetime.now(UTC)
    async with session.begin():
        row = await _load_owned_survey(session, survey_id, principal, guest_token, for_update=True)
        if not row.recommendation_snapshot:
            raise HTTPException(
                status_code=409,
                detail="Vui lòng hoàn tất khảo sát trước khi chọn điểm đến.",
            )
        cluster = DEST_ID_TO_CLUSTER.get(body.destination_id, DISCOVERY_ONLY)
        if cluster == DISCOVERY_ONLY:
            # Verify destination_id exists in recommendation snapshot's discovery highlights
            snap = RecommendationSnapshot.model_validate(row.recommendation_snapshot)
            valid_ids = {c.destination_id for c in snap.discovery_only_highlights}
            if body.destination_id not in valid_ids and not body.destination_id.startswith(
                "geonames:"
            ):
                raise HTTPException(
                    status_code=422, detail="Mã điểm đến không nằm trong danh mục của ADORA."
                )

        if row.selected_destination_id != body.destination_id:
            row.selected_activity_ids = []
            row.confirmed_selections_at = None
        row.selected_destination_id = body.destination_id
        row.selected_destination_cluster = (
            cluster if cluster in (*ORIGINAL, DISCOVERY_ONLY) else None
        )
        row.status = "destination_selected"
        row.stage = "activities"
        row.updated_at = now
        await session.flush()
    return _to_view(row)


@router.get("/{survey_id}/activities", response_model=ActivityListResponse)
async def get_destination_activities(
    survey_id: UUID,
    session: SessionDep,
    knowledge: KnowledgeDep,
    principal: OptionalPrincipalDep = None,
    guest_token: SurveyGuestHeader = None,
) -> ActivityListResponse:
    """List verified database activities for the customer's selected destination."""
    async with session.begin():
        row = await _load_owned_survey(session, survey_id, principal, guest_token)
        if not row.selected_destination_id:
            raise HTTPException(
                status_code=409, detail="Chưa chọn điểm đến để tải danh sách hoạt động."
            )
        prefs = DestinationPreferences.model_validate(row.destination_preferences or {})
        profile = TravelProfile.model_validate(row.travel_profile or {})
        return await list_eligible_activities_for_destination(
            session,
            knowledge,
            survey_id=row.id,
            destination_id=row.selected_destination_id,
            profile=profile,
            preferred_categories=prefs.category_codes,
            selected_activity_ids=list(row.selected_activity_ids or []),
        )


@router.put("/{survey_id}/select-activities", response_model=DiscoverySurveyView)
async def select_survey_activities(
    survey_id: UUID,
    body: SelectActivitiesRequest,
    session: SessionDep,
    knowledge: KnowledgeDep,
    principal: OptionalPrincipalDep = None,
    guest_token: SurveyGuestHeader = None,
) -> DiscoverySurveyView:
    """Persist multi-selected stable database entity IDs for the chosen destination."""
    now = datetime.now(UTC)
    async with session.begin():
        row = await _load_owned_survey(session, survey_id, principal, guest_token, for_update=True)
        if not row.selected_destination_id:
            raise HTTPException(
                status_code=409, detail="Vui lòng chọn điểm đến trước khi chọn hoạt động."
            )
        cluster = DEST_ID_TO_CLUSTER.get(row.selected_destination_id)
        if cluster is None:
            raise HTTPException(
                status_code=422,
                detail="Điểm đến chỉ ở mức khám phá địa lý và chưa có danh sách hoạt động để chọn.",
            )
        deduped: list[str] = []
        for aid in body.activity_ids:
            if aid in deduped:
                continue
            place = knowledge.places.get(aid)
            if place is None or place.cluster != cluster:
                raise HTTPException(
                    status_code=422,
                    detail=f"Hoạt động không hợp lệ cho điểm đến đã chọn: {aid}",
                )
            deduped.append(aid)

        if row.status == "composed":
            if deduped == row.selected_activity_ids:
                return _to_view(row)
            row.status = "destination_selected"
            row.stage = "activities"

        row.selected_activity_ids = deduped
        row.confirmed_selections_at = None
        row.updated_at = now
        await session.flush()
    return _to_view(row)


@router.post("/{survey_id}/validate-selection", response_model=CompositionConflictReport)
async def validate_survey_selection(
    survey_id: UUID,
    session: SessionDep,
    knowledge: KnowledgeDep,
    principal: OptionalPrincipalDep = None,
    guest_token: SurveyGuestHeader = None,
) -> CompositionConflictReport:
    """Non-destructive duration/feasibility check before explicit customer confirmation."""
    async with session.begin():
        row = await _load_owned_survey(session, survey_id, principal, guest_token)
        profile = TravelProfile.model_validate(row.travel_profile or {})
        _cluster, _places, report = validate_confirmed_selection(
            knowledge,
            destination_id=row.selected_destination_id,
            selected_activity_ids=list(row.selected_activity_ids or []),
            profile=profile,
        )
    return report


@router.post("/{survey_id}/confirm-and-compose", response_model=ComposeJourneyResponse)
async def confirm_and_compose_journey(
    survey_id: UUID,
    body: ConfirmAndComposeRequest,
    session: SessionDep,
    knowledge: KnowledgeDep,
    principal: OptionalPrincipalDep = None,
    guest_token: SurveyGuestHeader = None,
) -> ComposeJourneyResponse:
    """Compose a grounded itinerary ONLY after explicit customer confirmation of selections."""
    now = datetime.now(UTC)
    async with session.begin():
        row = await _load_owned_survey(session, survey_id, principal, guest_token, for_update=True)
        if not row.recommendation_snapshot:
            raise HTTPException(
                status_code=409,
                detail="Không thể ghép lịch trình trước khi hoàn tất khảo sát.",
            )
        profile = TravelProfile.model_validate(row.travel_profile or {})
        interpreted = (
            AiInterpretedProfile.model_validate(row.ai_interpreted_profile)
            if row.ai_interpreted_profile
            else None
        )
        cluster, confirmed_places, report = validate_confirmed_selection(
            knowledge,
            destination_id=row.selected_destination_id,
            selected_activity_ids=list(row.selected_activity_ids or []),
            profile=profile,
            override_days=body.override_days,
            override_pace=body.override_pace,
            preferred_transport_mode=body.preferred_transport_mode,
        )
        if report.has_conflict:
            raise HTTPException(
                status_code=409,
                detail=report.model_dump(mode="json"),
            )

        ref_result, canvas, commercial_sel = compose_confirmed_itinerary(
            knowledge,
            cluster=cluster,
            confirmed_places=confirmed_places,
            profile=profile,
            normalized_intents=(interpreted.normalized_intents if interpreted else ["discovery"]),
            preferred_transport_mode=body.preferred_transport_mode,
            mobility=body.mobility,
            override_days=body.override_days,
            override_pace=body.override_pace,
        )

        # Create or update linked AtelierSession so existing Journey Workspace,
        # Contextual AI Concierge (with confirmation guard!), Save Journey, and Checkout work!
        meta = PILOT_CLUSTER_METADATA[cluster]
        conv_title = f"Hành trình {meta['name']} {ref_result.request.days} ngày"
        conv_guest_token: str | None = None
        conv_guest_hash: str | None = None
        if principal is None:
            # Reuse survey's exact guest token hash for anonymous continuity? No, AtelierSession has
            # UNIQUE(guest_token_hash), so issue a clean linked token returned via survey response!
            conv_guest_token = secrets.token_urlsafe(32)
            conv_guest_hash = _hash_token(conv_guest_token)
            conv_expires = now + timedelta(days=ANONYMOUS_SURVEY_RETENTION_DAYS)
        else:
            conv_expires = now + timedelta(days=AUTHENTICATED_SURVEY_RETENTION_DAYS)

        canvas.confirmed_selections_locked = True
        canvas.source_survey_id = str(row.id)
        canvas.commercial_selection = commercial_sel.model_dump(mode="json")

        conv_prefs: dict[str, Any] = {
            "contract": CONCIERGE_CONTRACT,
            "title": conv_title,
            "custom_title": False,
            "revision": 1,
            "ai_consent_granted": bool(body.ai_consent),
            "mode": "fallback",
            "provider_status": "survey-confirmed-composition",
            "provider_calls_used": 0,
            "canvas": canvas.model_dump(mode="json"),
            "message_meta": {},
            "source_survey_id": str(row.id),
            "confirmed_selections_locked": True,
            "commercial_selection": commercial_sel.model_dump(mode="json"),
            "pending_proposals": [],
        }

        conv_row = AtelierSession(
            user_id=principal.user.id if principal else None,
            guest_token_hash=conv_guest_hash,
            phase="refinement",
            preferences=conv_prefs,
            created_at=now,
            updated_at=now,
            expires_at=conv_expires,
        )
        session.add(conv_row)
        await session.flush()

        row.confirmed_selections_at = now
        row.composed_conversation_id = conv_row.id
        row.commercial_selection = commercial_sel.model_dump(mode="json")
        row.status = "composed"
        row.stage = "composed"
        row.updated_at = now
        if body.override_days is not None:
            profile.days = body.override_days
            profile.duration_kind = "multi_day" if body.override_days >= 2 else "one_day"
        if body.override_pace is not None:
            profile.pace = body.override_pace
        row.travel_profile = profile.model_dump(mode="json")
        await session.flush()

        # Pass back the linked conversation's guest_token inside composition response metadata
        # (via survey.guest_token if anonymous, handled cleanly by Next.js BFF HttpOnly cookie!)
        comp_payload: dict[str, Any] = {
            "reference_result": ref_result.model_dump(mode="json"),
            "canvas": canvas.model_dump(mode="json"),
            "conversation_guest_token": conv_guest_token,
        }
        view = _to_view(row)

    return ComposeJourneyResponse(
        survey=view,
        conversation_id=conv_row.id,
        composition=comp_payload,
        commercial_selection=commercial_sel,
        conflict_report=report,
    )


@router.post("/{survey_id}/attach", response_model=DiscoverySurveyView)
async def attach_anonymous_survey(
    survey_id: UUID,
    body: AttachSurveyRequest,
    session: SessionDep,
    principal: RequiredPrincipalDep,
    guest_token: SurveyGuestHeader = None,
) -> DiscoverySurveyView:
    """Attach an anonymous Discovery Survey (and its linked composed conversation) to the user."""
    del body
    now = datetime.now(UTC)
    async with session.begin():
        row = await session.scalar(
            select(DiscoverySurvey).where(DiscoverySurvey.id == survey_id).with_for_update()
        )
        if row is not None and row.expires_at > now and row.user_id == principal.user.id:
            return _to_view(row)  # already claimed: repeating the call changes nothing
        if not guest_token:
            raise HTTPException(status_code=403, detail="Anonymous survey proof required")
        if row is None or row.expires_at <= now or row.user_id is not None:
            raise HTTPException(status_code=404, detail="Discovery survey not found")
        if not row.guest_token_hash or _hash_token(guest_token) != row.guest_token_hash:
            raise HTTPException(status_code=404, detail="Discovery survey not found")

        row.user_id = principal.user.id
        row.guest_token_hash = None
        row.expires_at = now + timedelta(days=AUTHENTICATED_SURVEY_RETENTION_DAYS)
        row.updated_at = now

        # Also attach linked composed AtelierSession cleanly if still anonymous
        if row.composed_conversation_id is not None:
            conv = await session.scalar(
                select(AtelierSession)
                .where(AtelierSession.id == row.composed_conversation_id)
                .with_for_update()
            )
            if conv is not None and conv.user_id is None:
                conv.user_id = principal.user.id
                conv.guest_token_hash = None
                conv.expires_at = now + timedelta(days=AUTHENTICATED_SURVEY_RETENTION_DAYS)
                conv.updated_at = now

        await session.flush()
    return _to_view(row)
