"""FastAPI routes for the ADORA V2-01 Conversational AI Concierge."""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domain.models.admin_ops import AdminAiTelemetry
from app.domain.models.atelier import AtelierMessage, AtelierSession
from app.domain.models.discovery_survey import DiscoverySurvey
from app.domain.models.service_order import ServiceOrder
from app.infrastructure.database import AsyncSessionFactory, get_session
from app.infrastructure.rate_limit import (
    AuthRateLimiter,
    RateLimitExceeded,
    RateLimitUnavailable,
)
from app.modules.admin.runtime_catalog import (
    PublishedRuntimeOverlay,
    load_published_runtime_overlay,
)
from app.modules.concierge.editorial_catalog import (
    build_editorial_catalog,
    get_cached_knowledge,
    get_destination_detail,
)
from app.modules.concierge.operational_budget import (
    combined_ai_runtime_summary,
    resolve_effective_ai_authorization,
    resolve_sync_live_ai_authorization,
)
from app.modules.concierge.orchestrator import ConciergeOrchestrator, TurnOutcome
from app.modules.concierge.privacy import (
    CONCIERGE_ALLOWED_TRANSFER_FIELDS,
    PROPOSED_MAX_CALLS_CEILING,
    evaluate_live_authorization,
)
from app.modules.concierge.provider import ProviderInvocationRecord
from app.modules.concierge.schemas import (
    CONCIERGE_CONTRACT,
    AttachConversationRequest,
    ConciergeConversationSummary,
    ConciergeConversationView,
    ConciergeMessageView,
    ConciergeStatusResponse,
    CreateConversationRequest,
    DestinationCard,
    JourneyCanvasState,
    PendingItineraryProposal,
    RenameConversationRequest,
    SaveFromConversationRequest,
    SaveFromConversationResponse,
    SendMessageRequest,
    ToolExecutionRecord,
    UpdateConsentRequest,
    WorkspaceAlternativesResponse,
    WorkspaceMutationRequest,
)
from app.modules.concierge.workspace import (
    WorkspaceValidationError,
    apply_workspace_mutation,
    list_eligible_alternatives,
)
from app.modules.demo_planning.journeys import CONTRACT as SAVED_JOURNEY_CONTRACT
from app.modules.demo_planning.journeys import snapshot_document
from app.modules.demo_planning.knowledge import Knowledge
from app.modules.demo_planning.local_safety import local_customer_target
from app.modules.demo_planning.smart import discovery as smart_discovery
from app.modules.identity.dependencies import (
    CurrentPrincipal,
    bearer_scheme,
    get_current_principal,
    get_verified_principal,
)

ANONYMOUS_RETENTION_DAYS = 7
AUTHENTICATED_RETENTION_DAYS = 30
RETENTION_NOTICE_VI = (
    "Hội thoại ẩn danh tự động hết hạn sau 7 ngày; hội thoại gắn tài khoản lưu tối đa 30 "
    "ngày và bạn có thể xóa bất cứ lúc nào. "
    "Không nhập mật khẩu, số thẻ thanh toán hay thông tin định danh cá nhân."
)

router = APIRouter(
    prefix="/concierge",
    tags=["concierge"],
    dependencies=[Depends(local_customer_target)],
)


def _hash_guest_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


async def optional_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CurrentPrincipal | None:
    if credentials is None:
        return None
    principal = await get_current_principal(credentials, session)
    # Until the email is verified the visitor keeps the guest experience, never the account's data.
    return principal if principal.user.email_verified_at is not None else None


def _rate_limit_key(
    request: Request,
    principal: CurrentPrincipal | None,
    guest_token: str | None,
) -> str:
    if principal is not None:
        return f"concierge:user:{principal.user.id}"
    if guest_token:
        return f"concierge:guest:{_hash_guest_token(guest_token)[:16]}"
    client_host = request.client.host if request.client else "unknown"
    return f"concierge:ip:{client_host}"


def get_concierge_rate_limiter() -> AuthRateLimiter:
    return AuthRateLimiter(get_settings())


async def _enforce_rate_limit(
    request: Request,
    limiter: AuthRateLimiter,
    settings: Settings,
    principal: CurrentPrincipal | None,
    guest_token: str | None,
) -> None:
    key = _rate_limit_key(request, principal, guest_token)
    try:
        await limiter.consume("concierge", key, settings.concierge_rate_limit)
    except RateLimitUnavailable:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Rate limiter unavailable",
        ) from None
    except RateLimitExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many concierge requests; please retry shortly",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None


def _initial_preferences_doc(ai_consent: bool) -> dict[str, Any]:
    return {
        "contract": CONCIERGE_CONTRACT,
        "title": "Hành trình mới cùng ADORA",
        "revision": 0,
        "ai_consent_granted": ai_consent,
        "mode": "fallback",
        "provider_status": "awaiting-message",
        "provider_calls_used": 0,
        "canvas": JourneyCanvasState().model_dump(mode="json"),
        "message_meta": {},
    }


def _build_conversation_view(
    row: AtelierSession,
    messages: list[AtelierMessage],
    settings: Settings,
    *,
    guest_token: str | None = None,
    live_ai_authorized: bool | None = None,
    runtime_model: str | None = None,
    kill_switch_active: bool = False,
    bounded_max_calls_cap: int | None = None,
) -> ConciergeConversationView:
    doc = row.preferences
    if live_ai_authorized is None or runtime_model is None:
        sync_auth, _sync_reason, sync_model = resolve_sync_live_ai_authorization(
            settings,
            kill_switch_active=kill_switch_active,
            bounded_max_calls_cap=bounded_max_calls_cap,
        )
        effective_live_auth = sync_auth if live_ai_authorized is None else live_ai_authorized
        effective_model = sync_model if runtime_model is None else runtime_model
    else:
        effective_live_auth = live_ai_authorized
        effective_model = runtime_model
    canvas = JourneyCanvasState.model_validate(doc.get("canvas") or {})
    meta_map: dict[str, Any] = doc.get("message_meta") or {}

    msg_views: list[ConciergeMessageView] = []
    for msg in sorted(messages, key=lambda m: m.seq_no):
        m_meta = meta_map.get(str(msg.seq_no), {})
        msg_views.append(
            ConciergeMessageView(
                id=msg.id,
                seq_no=msg.seq_no,
                role=cast(Literal["user", "assistant", "system"], msg.role),
                content=msg.content,
                provenance=cast(
                    Literal["user_input", "deterministic", "model_suggestion", "fallback"],
                    msg.provenance,
                ),
                created_at=msg.created_at,
                mode=m_meta.get("mode"),
                provider_status=m_meta.get("provider_status"),
                tools_used=[
                    ToolExecutionRecord.model_validate(t) for t in m_meta.get("tools_used", [])
                ],
                destination_cards=[
                    DestinationCard.model_validate(c) for c in m_meta.get("destination_cards", [])
                ],
                quick_suggestions=[str(s) for s in m_meta.get("quick_suggestions", [])],
                redaction_notices=[str(r) for r in m_meta.get("redaction_notices", [])],
                correlation_id=m_meta.get("correlation_id"),
                published_catalog_revision=m_meta.get("published_catalog_revision"),
                journey_revision=m_meta.get("journey_revision"),
            )
        )

    owner_scope: Literal["anonymous", "authenticated"] = (
        "authenticated" if row.user_id is not None else "anonymous"
    )
    return ConciergeConversationView(
        id=row.id,
        title=str(doc.get("title") or "Hành trình mới cùng ADORA"),
        revision=int(doc.get("revision") or 0),
        owner_scope=owner_scope,
        ai_consent_granted=bool(doc.get("ai_consent_granted", False)),
        created_at=row.created_at,
        updated_at=row.updated_at,
        expires_at=row.expires_at,
        mode="live-ai" if doc.get("mode") == "live-ai" else "fallback",
        provider_status=str(doc.get("provider_status") or "ready"),
        runtime_model=effective_model or "unconfigured",
        live_ai_authorized=effective_live_auth,
        streaming_supported=True,
        messages=msg_views,
        canvas=canvas,
        provider_calls_used=int(doc.get("provider_calls_used") or 0),
        retention_notice=RETENTION_NOTICE_VI,
        guest_token=guest_token,
    )


async def _build_conversation_view_for_session(
    session: AsyncSession,
    row: AtelierSession,
    messages: list[AtelierMessage],
    settings: Settings,
    *,
    guest_token: str | None = None,
    overlay: PublishedRuntimeOverlay | None = None,
) -> ConciergeConversationView:
    effective_overlay = (
        overlay if overlay is not None else await load_published_runtime_overlay(session)
    )
    live_auth, _reason, model_name = await resolve_effective_ai_authorization(
        session,
        settings,
        kill_switch_active=effective_overlay.ai_force_fallback_only,
        bounded_max_calls_cap=effective_overlay.ai_max_calls_cap,
    )
    return _build_conversation_view(
        row,
        messages,
        settings,
        guest_token=guest_token,
        live_ai_authorized=live_auth,
        runtime_model=model_name,
        kill_switch_active=effective_overlay.ai_force_fallback_only,
        bounded_max_calls_cap=effective_overlay.ai_max_calls_cap,
    )


async def _load_owned_conversation(
    session: AsyncSession,
    conversation_id: UUID,
    principal: CurrentPrincipal | None,
    guest_token: str | None,
    *,
    for_update: bool = False,
) -> AtelierSession:
    now = datetime.now(UTC)
    stmt = select(AtelierSession).where(
        AtelierSession.id == conversation_id,
        AtelierSession.preferences["contract"].astext == CONCIERGE_CONTRACT,
        AtelierSession.expires_at > now,
    )
    if principal is not None:
        # Authenticated user may access their own conversation, OR an anonymous conversation
        # if they also present the matching guest token (for seamless pre-attach continuity).
        if guest_token:
            digest = _hash_guest_token(guest_token)
            stmt = stmt.where(
                (AtelierSession.user_id == principal.user.id)
                | (AtelierSession.user_id.is_(None) & (AtelierSession.guest_token_hash == digest))
            )
        else:
            stmt = stmt.where(AtelierSession.user_id == principal.user.id)
    elif guest_token:
        digest = _hash_guest_token(guest_token)
        stmt = stmt.where(
            AtelierSession.user_id.is_(None),
            AtelierSession.guest_token_hash == digest,
        )
    else:
        raise HTTPException(status_code=404, detail="Conversation unavailable")

    if for_update:
        stmt = stmt.with_for_update()

    row = await session.scalar(stmt)
    if row is None:
        raise HTTPException(status_code=404, detail="Conversation unavailable")
    return row


async def _load_messages(session: AsyncSession, conversation_id: UUID) -> list[AtelierMessage]:
    rows = (
        await session.scalars(
            select(AtelierMessage)
            .where(AtelierMessage.session_id == conversation_id)
            .order_by(AtelierMessage.seq_no.asc())
        )
    ).all()
    return list(rows)


def _derive_title(canvas: JourneyCanvasState, current_title: str) -> str:
    if canvas.preferences.destination_name:
        days = canvas.preferences.days
        return (
            f"{canvas.preferences.destination_name} · {days} ngày"
            if days
            else f"Hành trình {canvas.preferences.destination_name}"
        )
    if canvas.preferences.requested_unsupported_destination:
        return f"Khám phá {canvas.preferences.requested_unsupported_destination}"
    return current_title


def _itinerary_terms(canvas: JourneyCanvasState) -> tuple[object, ...] | None:
    """Everything about the composed trip, apart from its stops, that a customer confirmed."""
    composed = canvas.composition
    if composed is None or composed.composition is None:
        return None
    request = composed.composition.request
    return (
        len(composed.days),
        canvas.preferences.duration_kind == "half_day",
        canvas.preferences.budget,
        request.origin,
        request.start_date,
        request.travelers,
        request.pace,
        request.mobility,
    )


def _apply_turn_to_session(
    row: AtelierSession,
    existing_messages: list[AtelierMessage],
    user_content: str,
    request_key: str,
    outcome: TurnOutcome,
) -> tuple[AtelierMessage, AtelierMessage]:
    now = datetime.now(UTC)
    next_seq = (existing_messages[-1].seq_no + 1) if existing_messages else 1
    user_msg = AtelierMessage(
        session_id=row.id,
        seq_no=next_seq,
        role="user",
        content=user_content[:10000],
        provenance="user_input",
        request_key=request_key,
    )
    assistant_msg = AtelierMessage(
        session_id=row.id,
        seq_no=next_seq + 1,
        role="assistant",
        content=outcome.assistant_text[:10000],
        provenance=outcome.provenance,
        request_key=f"{request_key}:assistant",
    )
    doc = dict(row.preferences)
    prior_canvas_dict = doc.get("canvas") or {}
    locked_confirmed = bool(
        doc.get("confirmed_selections_locked")
        or prior_canvas_dict.get("confirmed_selections_locked")
    )
    final_canvas = outcome.canvas
    assistant_content = outcome.assistant_text[:10000]

    if locked_confirmed and prior_canvas_dict.get("composition"):
        prior_canvas = JourneyCanvasState.model_validate(prior_canvas_dict)
        prior_stops = [
            (d.day, v.place.id)
            for d in (prior_canvas.composition.days if prior_canvas.composition else [])
            for v in d.visits
        ]
        new_stops = [
            (d.day, v.place.id)
            for d in (outcome.canvas.composition.days if outcome.canvas.composition else [])
            for v in d.visits
        ]
        prior_transport_id = (
            prior_canvas.selected_transport.id if prior_canvas.selected_transport else None
        )
        new_transport_id = (
            outcome.canvas.selected_transport.id if outcome.canvas.selected_transport else None
        )
        composition_changed = (
            prior_stops != new_stops
            or _itinerary_terms(prior_canvas) != _itinerary_terms(outcome.canvas)
            or prior_transport_id != new_transport_id
        )
        if composition_changed:
            from app.modules.concierge.minimal_change import (
                build_proposal_before_after_diff,
                describe_changes,
            )

            diff = build_proposal_before_after_diff(prior_canvas, outcome.canvas)
            changes_vi = describe_changes(prior_canvas, outcome.canvas)
            base_confirmed_rev = int(doc.get("confirmed_journey_revision") or 0)
            proposal = PendingItineraryProposal(
                id=f"prop_{secrets.token_hex(6)}",
                summary_vi="Đề xuất điều chỉnh lịch trình từ trợ lý ADORA (chờ bạn xác nhận)",
                proposed_changes_vi=changes_vi,
                proposed_canvas=outcome.canvas.model_dump(mode="json"),
                status="pending",
                base_journey_revision=base_confirmed_rev,
                before_after_diff=diff,
                created_at=now,
            )
            # Keep the customer's confirmed canvas untouched until explicit confirmation!
            prior_canvas.confirmed_selections_locked = True
            prior_canvas.pending_proposals = [
                p for p in prior_canvas.pending_proposals if p.status == "pending"
            ][-4:] + [proposal]
            final_canvas = prior_canvas
            diff_preview = "; ".join(changes_vi[:3])
            assistant_content = (
                f"{assistant_content}\n\n"
                f"Đề xuất chưa tự động thay đổi lịch trình đã chốt ({diff_preview}). "
                'Bạn có thể xem so sánh trước/sau và chọn "Áp dụng thay đổi" hoặc '
                '"Giữ lịch trình hiện tại" ngay trên bảng hành trình.'
            )[:10000]
            assistant_msg.content = assistant_content
        else:
            final_canvas.confirmed_selections_locked = True
            final_canvas.source_survey_id = prior_canvas.source_survey_id or doc.get(
                "source_survey_id"
            )
            final_canvas.commercial_selection = prior_canvas.commercial_selection or doc.get(
                "commercial_selection"
            )
            final_canvas.pending_proposals = prior_canvas.pending_proposals

    meta_map = dict(doc.get("message_meta") or {})
    meta_map[str(next_seq)] = {"redaction_notices": outcome.redaction_notices}
    meta_map[str(next_seq + 1)] = {
        "mode": outcome.mode,
        "provider_status": outcome.provider_status,
        "tools_used": [t.model_dump(mode="json") for t in outcome.tools_used],
        "destination_cards": [c.model_dump(mode="json") for c in outcome.destination_cards],
        "quick_suggestions": outcome.quick_suggestions,
        "redaction_notices": outcome.redaction_notices,
        "correlation_id": outcome.correlation_id,
        "published_catalog_revision": outcome.published_catalog_revision,
        "journey_revision": outcome.journey_revision,
    }
    doc["revision"] = int(doc.get("revision") or 0) + 1
    doc["mode"] = outcome.mode
    doc["provider_status"] = outcome.provider_status
    doc["provider_calls_used"] = (
        int(doc.get("provider_calls_used") or 0) + outcome.provider_calls_increment
    )
    doc["canvas"] = final_canvas.model_dump(mode="json")
    if not doc.get("custom_title"):
        doc["title"] = _derive_title(
            final_canvas, str(doc.get("title") or "Hành trình mới cùng ADORA")
        )
    doc["message_meta"] = meta_map
    row.preferences = doc
    row.phase = "refinement" if final_canvas.composition is not None else "discovery"
    row.updated_at = now
    return user_msg, assistant_msg


def _add_provider_invocation_telemetry(
    session: AsyncSession,
    invocations: list[ProviderInvocationRecord],
    persisted_keys: set[tuple[str, int | None]],
) -> int:
    """Persist one deduplicated AdminAiTelemetry row per provider invocation (zero PII)."""
    added = 0
    for inv in invocations:
        dedup_key = (inv.correlation_id, inv.reservation_no)
        if dedup_key in persisted_keys:
            continue
        persisted_keys.add(dedup_key)
        res_tag = str(inv.reservation_no) if inv.reservation_no is not None else "mock"
        err_tag = f";err={inv.error_code}" if inv.error_code else ""
        session.add(
            AdminAiTelemetry(
                event_kind=f"provider_invocation:{inv.outcome}",
                mode="live-ai",
                provider_status=f"live-gemini:{inv.outcome}:{inv.usage_basis}",
                model_name=inv.model_name or "unconfigured",
                latency_ms=max(0, int(inv.latency_ms)),
                input_tokens=max(0, int(inv.input_tokens)),
                output_tokens=max(0, int(inv.output_tokens)),
                estimated_cost_microusd=max(0, int(inv.estimated_cost_microusd)),
                fallback_reason=f"corr={inv.correlation_id};res={res_tag}{err_tag}",
            )
        )
        added += 1
    return added


def _add_turn_summary_telemetry(
    session: AsyncSession,
    *,
    outcome: TurnOutcome,
    settings: Settings,
    elapsed_ms: int,
    invocations_recorded: int,
) -> None:
    """Record turn-level lifecycle telemetry without double-counting provider invocation tokens."""
    turn_event_kind = "turn:completed" if outcome.mode == "live-ai" else "turn:fallback"
    # When per-invocation rows already carry token/cost totals, keep turn-summary tokens at 0
    # so aggregate queries never double-count; direct turns without invocation rows retain totals.
    tokens_in = 0 if invocations_recorded > 0 else max(0, int(outcome.input_tokens))
    tokens_out = 0 if invocations_recorded > 0 else max(0, int(outcome.output_tokens))
    cost_micro = 0 if invocations_recorded > 0 else max(0, int(outcome.estimated_cost_microusd))
    corr_note = f"corr={outcome.correlation_id}" if outcome.correlation_id else None
    fb_reason = (
        f"{outcome.provider_status};{corr_note}"
        if outcome.mode == "fallback" and corr_note
        else (outcome.provider_status if outcome.mode == "fallback" else corr_note)
    )
    session.add(
        AdminAiTelemetry(
            event_kind=turn_event_kind,
            mode=outcome.mode,
            provider_status=outcome.provider_status,
            model_name=(outcome.runtime_model or settings.gemini_planner_model or "unconfigured"),
            latency_ms=max(0, int(elapsed_ms)),
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            estimated_cost_microusd=cost_micro,
            fallback_reason=fb_reason,
        )
    )


SessionDep = Annotated[AsyncSession, Depends(get_session)]
KnowledgeDep = Annotated[Knowledge, Depends(get_cached_knowledge)]
OptionalPrincipalDep = Annotated[CurrentPrincipal | None, Depends(optional_principal)]
PrincipalDep = Annotated[CurrentPrincipal, Depends(get_verified_principal)]
LimiterDep = Annotated[AuthRateLimiter, Depends(get_concierge_rate_limiter)]
GuestHeader = Annotated[str | None, Header(alias="X-Adora-Concierge-Guest")]


@router.get("/status", response_model=ConciergeStatusResponse)
async def get_concierge_status(
    session: SessionDep,
    knowledge: KnowledgeDep,
) -> ConciergeStatusResponse:
    settings = get_settings()
    auth = evaluate_live_authorization(settings)
    overlay = await load_published_runtime_overlay(session)
    catalog = smart_discovery(knowledge)
    calls_remaining = (
        max(0, auth.max_calls - auth.calls_used) if auth.max_calls is not None else None
    )
    expires_at = (
        datetime.fromtimestamp(auth.expires_unix, tz=UTC) if auth.expires_unix is not None else None
    )
    kill_active = overlay.ai_force_fallback_only
    op_summary = await combined_ai_runtime_summary(
        session,
        settings,
        kill_switch_active=kill_active,
        bounded_max_calls_cap=overlay.ai_max_calls_cap,
    )
    return ConciergeStatusResponse(
        runtime_model=str(op_summary["runtime_model"] or "unconfigured"),
        fast_model=settings.gemini_fast_model or "unconfigured",
        live_ai_authorized=bool(op_summary["active_authorized"]),
        authorization_reason=str(op_summary["active_reason"]),
        streaming_supported=True,
        proposed_max_calls_ceiling=PROPOSED_MAX_CALLS_CEILING,
        approved_max_calls=auth.max_calls,
        calls_used=auth.calls_used,
        calls_remaining=calls_remaining,
        cumulative_input_tokens_used=auth.cumulative_input_tokens_used,
        max_cumulative_input_tokens=auth.max_cumulative_input_tokens,
        cumulative_output_tokens_used=auth.cumulative_output_tokens_used,
        max_cumulative_output_tokens=auth.max_cumulative_output_tokens,
        estimated_cost_usd=auth.estimated_cost_usd,
        max_cost_usd=auth.max_cost_usd,
        authorization_expires_at=expires_at,
        consent_required=True,
        permitted_transfer_fields=list(CONCIERGE_ALLOWED_TRANSFER_FIELDS),
        retention_policy_anonymous_days=ANONYMOUS_RETENTION_DAYS,
        retention_policy_authenticated_days=AUTHENTICATED_RETENTION_DAYS,
        planning_clusters=["hanoi", "dalat", "danang-hoian"],
        discovery_entry_count=int(catalog["verified_source_identity_entries"]),
        operational_profile=op_summary,
    )


@router.post("/conversations", response_model=ConciergeConversationView, status_code=201)
async def create_conversation(
    body: CreateConversationRequest,
    request: Request,
    session: SessionDep,
    knowledge: KnowledgeDep,
    principal: OptionalPrincipalDep,
    limiter: LimiterDep,
    guest_token: GuestHeader = None,
) -> ConciergeConversationView:
    settings = get_settings()
    await _enforce_rate_limit(request, limiter, settings, principal, guest_token)
    now = datetime.now(UTC)
    issued_guest_token: str | None = None
    guest_digest: str | None = None
    if principal is None:
        issued_guest_token = secrets.token_urlsafe(32)
        guest_digest = _hash_guest_token(issued_guest_token)

    async with session.begin():
        row = AtelierSession(
            user_id=principal.user.id if principal is not None else None,
            guest_token_hash=guest_digest,
            phase="invitation",
            preferences=_initial_preferences_doc(body.ai_consent),
            updated_at=now,
            expires_at=now
            + timedelta(
                days=AUTHENTICATED_RETENTION_DAYS
                if principal is not None
                else ANONYMOUS_RETENTION_DAYS
            ),
        )
        session.add(row)
        await session.flush()

        messages: list[AtelierMessage] = []
        overlay: PublishedRuntimeOverlay | None = None
        if body.initial_message and body.initial_message.strip():
            overlay = await load_published_runtime_overlay(session)
            t0 = time.perf_counter()
            orchestrator = ConciergeOrchestrator(settings, knowledge, overlay=overlay)
            persisted_inv_keys: set[tuple[str, int | None]] = set()
            outcome: TurnOutcome | None = None
            async for ev in orchestrator.run_turn_stream(
                conversation_id=str(row.id),
                turn_seq=1,
                user_text=body.initial_message.strip(),
                history=[],
                canvas=JourneyCanvasState(),
                ai_consent_granted=body.ai_consent,
                journey_revision=0,
            ):
                if ev.event == "done":
                    outcome = ev.data["outcome"]
            inv_added = _add_provider_invocation_telemetry(
                session, orchestrator.recorded_invocations, persisted_inv_keys
            )
            if outcome is not None:
                req_key = body.client_request_key or f"init-{secrets.token_hex(8)}"
                u_msg, a_msg = _apply_turn_to_session(
                    row, [], body.initial_message.strip(), req_key, outcome
                )
                session.add_all([u_msg, a_msg])
                _add_turn_summary_telemetry(
                    session,
                    outcome=outcome,
                    settings=settings,
                    elapsed_ms=max(0, int((time.perf_counter() - t0) * 1000)),
                    invocations_recorded=inv_added,
                )
                await session.flush()
                messages = [u_msg, a_msg]
        view = await _build_conversation_view_for_session(
            session,
            row,
            messages,
            settings,
            guest_token=issued_guest_token,
            overlay=overlay,
        )

    return view


@router.get("/conversations", response_model=list[ConciergeConversationSummary])
async def list_conversations(
    session: SessionDep,
    principal: OptionalPrincipalDep,
    guest_token: GuestHeader = None,
) -> list[ConciergeConversationSummary]:
    now = datetime.now(UTC)
    stmt = select(AtelierSession).where(
        AtelierSession.preferences["contract"].astext == CONCIERGE_CONTRACT,
        AtelierSession.expires_at > now,
    )
    if principal is not None:
        stmt = stmt.where(AtelierSession.user_id == principal.user.id)
    elif guest_token:
        stmt = stmt.where(
            AtelierSession.user_id.is_(None),
            AtelierSession.guest_token_hash == _hash_guest_token(guest_token),
        )
    else:
        return []

    stmt = stmt.order_by(AtelierSession.updated_at.desc(), AtelierSession.id).limit(30)
    async with session.begin():
        rows = (await session.scalars(stmt)).all()

    summaries: list[ConciergeConversationSummary] = []
    for row in rows:
        doc = row.preferences
        prefs = (doc.get("canvas") or {}).get("preferences") or {}
        summaries.append(
            ConciergeConversationSummary(
                id=row.id,
                title=str(doc.get("title") or "Hành trình mới cùng ADORA"),
                revision=int(doc.get("revision") or 0),
                owner_scope="authenticated" if row.user_id is not None else "anonymous",
                destination_name=prefs.get("destination_name"),
                days=prefs.get("days"),
                saved_journey_id=doc.get("saved_journey_id"),
                updated_at=row.updated_at,
                expires_at=row.expires_at,
            )
        )
    return summaries


@router.get("/conversations/{conversation_id}", response_model=ConciergeConversationView)
async def get_conversation(
    conversation_id: UUID,
    session: SessionDep,
    principal: OptionalPrincipalDep,
    guest_token: GuestHeader = None,
) -> ConciergeConversationView:
    async with session.begin():
        row = await _load_owned_conversation(session, conversation_id, principal, guest_token)
        messages = await _load_messages(session, row.id)
        view = await _build_conversation_view_for_session(session, row, messages, get_settings())
    return view


@router.post("/conversations/{conversation_id}/consent", response_model=ConciergeConversationView)
async def update_consent(
    conversation_id: UUID,
    body: UpdateConsentRequest,
    session: SessionDep,
    principal: OptionalPrincipalDep,
    guest_token: GuestHeader = None,
) -> ConciergeConversationView:
    async with session.begin():
        row = await _load_owned_conversation(
            session, conversation_id, principal, guest_token, for_update=True
        )
        doc = dict(row.preferences)
        doc["ai_consent_granted"] = body.ai_consent
        doc["revision"] = int(doc.get("revision") or 0) + 1
        row.preferences = doc
        row.updated_at = datetime.now(UTC)
        messages = await _load_messages(session, row.id)
        view = await _build_conversation_view_for_session(session, row, messages, get_settings())
    return view


@router.post("/conversations/{conversation_id}/messages", response_model=ConciergeConversationView)
async def send_message(
    conversation_id: UUID,
    body: SendMessageRequest,
    request: Request,
    session: SessionDep,
    knowledge: KnowledgeDep,
    principal: OptionalPrincipalDep,
    limiter: LimiterDep,
    guest_token: GuestHeader = None,
) -> ConciergeConversationView:
    settings = get_settings()
    await _enforce_rate_limit(request, limiter, settings, principal, guest_token)

    async with session.begin():
        row = await _load_owned_conversation(
            session, conversation_id, principal, guest_token, for_update=True
        )
        messages = await _load_messages(session, row.id)

        # Idempotent duplicate submission check
        if any(m.request_key == body.client_request_key for m in messages):
            return await _build_conversation_view_for_session(session, row, messages, settings)

        doc = dict(row.preferences)
        current_revision = int(doc.get("revision") or 0)
        if body.expected_revision is not None and body.expected_revision != current_revision:
            raise HTTPException(
                status_code=409,
                detail="Cuộc trò chuyện vừa được cập nhật ở nơi khác. Hãy tải lại rồi gửi tiếp.",
            )

        if body.ai_consent is not None:
            doc["ai_consent_granted"] = body.ai_consent
            row.preferences = doc

        canvas = JourneyCanvasState.model_validate(doc.get("canvas") or {})
        history = [{"role": m.role, "content": m.content} for m in messages]
        overlay = await load_published_runtime_overlay(session)
        t0 = time.perf_counter()
        orchestrator = ConciergeOrchestrator(settings, knowledge, overlay=overlay)

        turn_seq_no = (messages[-1].seq_no + 1) if messages else 1
        persisted_inv_keys: set[tuple[str, int | None]] = set()
        outcome: TurnOutcome | None = None
        async for ev in orchestrator.run_turn_stream(
            conversation_id=str(row.id),
            turn_seq=turn_seq_no,
            user_text=body.content,
            history=history,
            canvas=canvas,
            ai_consent_granted=bool(doc.get("ai_consent_granted", False)),
            journey_revision=current_revision,
        ):
            if ev.event == "done":
                outcome = ev.data["outcome"]

        inv_added = _add_provider_invocation_telemetry(
            session, orchestrator.recorded_invocations, persisted_inv_keys
        )
        if outcome is None:
            raise HTTPException(status_code=503, detail="Concierge turn failed to complete")

        u_msg, a_msg = _apply_turn_to_session(
            row, messages, body.content, body.client_request_key, outcome
        )
        session.add_all([u_msg, a_msg])
        _add_turn_summary_telemetry(
            session,
            outcome=outcome,
            settings=settings,
            elapsed_ms=max(0, int((time.perf_counter() - t0) * 1000)),
            invocations_recorded=inv_added,
        )
        await session.flush()
        messages.extend([u_msg, a_msg])
        view = await _build_conversation_view_for_session(
            session, row, messages, settings, overlay=overlay
        )

    return view


@router.post("/conversations/{conversation_id}/messages/stream")
async def stream_message(
    conversation_id: UUID,
    body: SendMessageRequest,
    request: Request,
    session: SessionDep,
    knowledge: KnowledgeDep,
    principal: OptionalPrincipalDep,
    limiter: LimiterDep,
    guest_token: GuestHeader = None,
) -> StreamingResponse:
    """Server-Sent Events endpoint for live Gemini streaming + honest non-simulated fallback."""
    settings = get_settings()
    await _enforce_rate_limit(request, limiter, settings, principal, guest_token)

    # Validate ownership, duplicate key, and revision before opening SSE stream
    async with session.begin():
        row = await _load_owned_conversation(session, conversation_id, principal, guest_token)
        messages = await _load_messages(session, row.id)
        doc = dict(row.preferences)
        current_revision = int(doc.get("revision") or 0)
        is_duplicate = any(m.request_key == body.client_request_key for m in messages)
        if (
            not is_duplicate
            and body.expected_revision is not None
            and body.expected_revision != current_revision
        ):
            raise HTTPException(
                status_code=409,
                detail="Cuộc trò chuyện vừa được cập nhật ở nơi khác. Hãy tải lại rồi gửi tiếp.",
            )
        consent_flag = (
            body.ai_consent
            if body.ai_consent is not None
            else bool(doc.get("ai_consent_granted", False))
        )
        canvas_snapshot = JourneyCanvasState.model_validate(doc.get("canvas") or {})
        history_snapshot = [{"role": m.role, "content": m.content} for m in messages]
        next_turn_seq = (messages[-1].seq_no + 1) if messages else 1
        overlay_snapshot = await load_published_runtime_overlay(session)
        duplicate_view = (
            await _build_conversation_view_for_session(
                session, row, messages, settings, overlay=overlay_snapshot
            )
            if is_duplicate
            else None
        )

    def sse(event: str, payload: dict[str, Any]) -> str:
        return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

    async def event_generator() -> AsyncIterator[str]:
        if duplicate_view is not None:
            yield sse("done", {"conversation": duplicate_view.model_dump(mode="json")})
            return

        t0 = time.perf_counter()
        orchestrator = ConciergeOrchestrator(settings, knowledge, overlay=overlay_snapshot)
        persisted_inv_keys: set[tuple[str, int | None]] = set()
        turn_persisted = False
        cancelled_or_disconnected = False
        outcome: TurnOutcome | None = None
        try:
            async for ev in orchestrator.run_turn_stream(
                conversation_id=str(conversation_id),
                turn_seq=next_turn_seq,
                user_text=body.content,
                history=history_snapshot,
                canvas=canvas_snapshot,
                ai_consent_granted=consent_flag,
                journey_revision=current_revision,
            ):
                if await request.is_disconnected():
                    cancelled_or_disconnected = True
                    return
                if ev.event == "done":
                    outcome = ev.data["outcome"]
                else:
                    yield sse(ev.event, ev.data)

            if outcome is None:
                yield sse(
                    "error",
                    {"code": "turn_incomplete", "message": "Không hoàn tất lượt trò chuyện."},
                )
                return

            # Persist atomically under row lock; reject if concurrent turn raced ahead
            async with session.begin():
                locked = await _load_owned_conversation(
                    session, conversation_id, principal, guest_token, for_update=True
                )
                fresh_messages = await _load_messages(session, locked.id)
                inv_added = _add_provider_invocation_telemetry(
                    session, orchestrator.recorded_invocations, persisted_inv_keys
                )
                if any(m.request_key == body.client_request_key for m in fresh_messages):
                    final_view = await _build_conversation_view_for_session(
                        session, locked, fresh_messages, settings, overlay=overlay_snapshot
                    )
                    turn_persisted = True
                else:
                    locked_doc = dict(locked.preferences)
                    if int(locked_doc.get("revision") or 0) != current_revision:
                        yield sse(
                            "error",
                            {
                                "code": "revision_conflict",
                                "message": (
                                    "Cuộc trò chuyện đã được cập nhật ở yêu cầu khác; "
                                    "vui lòng thử lại."
                                ),
                            },
                        )
                        return
                    locked_doc["ai_consent_granted"] = consent_flag
                    locked.preferences = locked_doc
                    u_msg, a_msg = _apply_turn_to_session(
                        locked, fresh_messages, body.content, body.client_request_key, outcome
                    )
                    session.add_all([u_msg, a_msg])
                    _add_turn_summary_telemetry(
                        session,
                        outcome=outcome,
                        settings=settings,
                        elapsed_ms=max(0, int((time.perf_counter() - t0) * 1000)),
                        invocations_recorded=inv_added,
                    )
                    await session.flush()
                    fresh_messages.extend([u_msg, a_msg])
                    final_view = await _build_conversation_view_for_session(
                        session, locked, fresh_messages, settings, overlay=overlay_snapshot
                    )
                    turn_persisted = True

            yield sse("done", {"conversation": final_view.model_dump(mode="json")})
        except BaseException as exc:
            if isinstance(exc, Exception):
                yield sse(
                    "error",
                    {
                        "code": "stream_interrupted",
                        "message": "Kết nối bị gián đoạn. Vui lòng thử gửi lại.",
                    },
                )
            else:
                cancelled_or_disconnected = True
                raise
        finally:
            # Always persist incurred provider invocations & cancellation/interruption telemetry
            # even when a client disconnects or cancels mid-stream.
            pending_invs = [
                inv
                for inv in orchestrator.recorded_invocations
                if (inv.correlation_id, inv.reservation_no) not in persisted_inv_keys
            ]
            should_record_cancelled = cancelled_or_disconnected and not turn_persisted
            if pending_invs or should_record_cancelled:
                elapsed_ms = max(0, int((time.perf_counter() - t0) * 1000))
                turn_corr = f"{conversation_id}:t{next_turn_seq}"

                async def _flush_to(target_session: AsyncSession) -> None:
                    async with target_session.begin():
                        _add_provider_invocation_telemetry(
                            target_session, pending_invs, persisted_inv_keys
                        )
                        if should_record_cancelled:
                            target_session.add(
                                AdminAiTelemetry(
                                    event_kind="turn:cancelled",
                                    mode="live-ai" if pending_invs else "fallback",
                                    provider_status="stream-cancelled-or-disconnected",
                                    model_name=(
                                        pending_invs[-1].model_name
                                        if pending_invs
                                        else (settings.gemini_planner_model or "unconfigured")
                                    ),
                                    latency_ms=elapsed_ms,
                                    input_tokens=0,
                                    output_tokens=0,
                                    estimated_cost_microusd=0,
                                    fallback_reason=f"corr={turn_corr};cancelled_mid_stream",
                                )
                            )

                try:
                    await _flush_to(session)
                except Exception:
                    try:
                        async with AsyncSessionFactory() as fallback_session:
                            await _flush_to(fallback_session)
                    except Exception:
                        pass

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
        },
    )


async def _claim_for_account(
    session: AsyncSession, row: AtelierSession, user_id: UUID, now: datetime
) -> None:
    """Move a guest conversation, and the survey it was composed from, into the account.

    Callers have already proved ownership of `row` with the account or with its guest token. The
    survey link is written by the server, and a survey that has an owner is never reassigned.
    """
    if row.user_id is None:
        row.user_id = user_id
        row.guest_token_hash = None
        row.updated_at = now
        row.expires_at = now + timedelta(days=AUTHENTICATED_RETENTION_DAYS)
    if row.user_id != user_id:
        return
    survey = await session.scalar(
        select(DiscoverySurvey)
        .where(
            DiscoverySurvey.composed_conversation_id == row.id, DiscoverySurvey.user_id.is_(None)
        )
        .with_for_update()
    )
    if survey is not None:
        survey.user_id = user_id
        survey.guest_token_hash = None
        survey.expires_at = now + timedelta(days=AUTHENTICATED_RETENTION_DAYS)
        survey.updated_at = now
        await session.flush()


async def _sync_source_survey(
    session: AsyncSession, row: AtelierSession, canvas: JourneyCanvasState, now: datetime
) -> None:
    """Mirror a confirmed change onto the linked survey; existing orders stay as they are."""
    if canvas.source_survey_id is None or canvas.commercial_selection is None:
        return
    survey = await session.scalar(
        select(DiscoverySurvey)
        .where(DiscoverySurvey.composed_conversation_id == row.id)
        .with_for_update()
    )
    if survey is None or str(survey.id) != canvas.source_survey_id:
        return
    survey.commercial_selection = canvas.commercial_selection
    if canvas.composition is not None:
        survey.selected_activity_ids = [
            visit.place.id for day in canvas.composition.days for visit in day.visits
        ]
    survey.updated_at = now


@router.post("/conversations/{conversation_id}/attach", response_model=ConciergeConversationView)
async def attach_conversation(
    conversation_id: UUID,
    body: AttachConversationRequest,
    session: SessionDep,
    principal: PrincipalDep,
    guest_token: GuestHeader = None,
) -> ConciergeConversationView:
    """Explicitly attach an anonymous conversation to the authenticated account.

    Requires BOTH authenticated JWT principal AND matching X-Adora-Concierge-Guest token
    to prevent anonymous draft theft and session fixation. Repeating the call on a conversation
    the account already owns changes nothing.
    """
    del body
    now = datetime.now(UTC)

    async with session.begin():
        row = await session.scalar(
            select(AtelierSession)
            .where(
                AtelierSession.id == conversation_id,
                AtelierSession.preferences["contract"].astext == CONCIERGE_CONTRACT,
                AtelierSession.expires_at > now,
            )
            .with_for_update()
        )
        newly_attached = row is None or row.user_id != principal.user.id
        if newly_attached:
            if not guest_token:
                raise HTTPException(
                    status_code=403,
                    detail="Trình duyệt này không còn giữ bản nháp đó nên chưa gắn được.",
                )
            if (
                row is None
                or row.user_id is not None
                or row.guest_token_hash != _hash_guest_token(guest_token)
            ):
                raise HTTPException(status_code=404, detail="Anonymous conversation unavailable")
        assert row is not None
        await _claim_for_account(session, row, principal.user.id, now)
        if newly_attached:
            doc = dict(row.preferences)
            doc["revision"] = int(doc.get("revision") or 0) + 1
            row.preferences = doc
        messages = await _load_messages(session, row.id)
        view = await _build_conversation_view_for_session(session, row, messages, get_settings())

    return view


@router.post(
    "/conversations/{conversation_id}/save-journey",
    response_model=SaveFromConversationResponse,
    status_code=201,
)
async def save_journey_from_conversation(
    conversation_id: UUID,
    body: SaveFromConversationRequest,
    session: SessionDep,
    knowledge: KnowledgeDep,
    principal: PrincipalDep,
    guest_token: GuestHeader = None,
) -> SaveFromConversationResponse:
    """Explicit user-confirmed handoff into the existing Saved Journey store
    (demo02-reference-journey-v1).

    The draft keeps a link to what it was saved as, so saving twice never creates a second copy.
    """
    now = datetime.now(UTC)
    async with session.begin():
        row = await _load_owned_conversation(
            session, conversation_id, principal, guest_token, for_update=True
        )
        await _claim_for_account(session, row, principal.user.id, now)
        canvas = JourneyCanvasState.model_validate(row.preferences.get("canvas") or {})
        result = canvas.composition
        if (
            result is None
            or result.status == "unsupported"
            or not any(d.visits for d in result.days)
        ):
            raise HTTPException(
                status_code=422,
                detail="Lịch trình chưa có điểm tham quan nào nên chưa thể lưu.",
            )
        if canvas.confirmed_selections_locked and canvas.source_survey_id:
            survey_id = await session.scalar(
                select(DiscoverySurvey.id).where(
                    DiscoverySurvey.composed_conversation_id == row.id,
                    DiscoverySurvey.user_id == principal.user.id,
                    DiscoverySurvey.status == "composed",
                )
            )
            if str(survey_id) != canvas.source_survey_id:
                raise HTTPException(
                    409,
                    "Bạn đã đổi lựa chọn trong khảo sát sau khi tạo lịch trình này. "
                    "Hãy xác nhận lại khảo sát rồi lưu.",
                )

        doc = dict(row.preferences)
        saved_row = await _linked_saved_journey(session, doc, principal.user.id)
        if saved_row is not None:
            previous = saved_row.preferences
            candidate = snapshot_document(
                result, body.title, int(previous.get("revision") or 1), knowledge
            )
            candidate["source_conversation_id"] = str(row.id)
            if candidate != previous:
                saved_row.preferences = {
                    **candidate,
                    "revision": int(previous.get("revision") or 1) + 1,
                }
                saved_row.updated_at = now
        else:
            saved_row = AtelierSession(
                user_id=principal.user.id,
                phase="reveal",
                preferences={
                    **snapshot_document(result, body.title, 1, knowledge),
                    "source_conversation_id": str(row.id),
                },
                updated_at=now,
                expires_at=now + timedelta(days=365),
            )
            session.add(saved_row)
            await session.flush()
            doc["saved_journey_id"] = str(saved_row.id)
            row.preferences = doc
        await session.flush()

    return SaveFromConversationResponse(
        journey_id=saved_row.id,
        title=body.title,
        revision=int(saved_row.preferences["revision"]),
        cluster=result.request.cluster,
        days=result.request.days,
        mode=result.mode,
        created_at=saved_row.created_at,
    )


async def _linked_saved_journey(
    session: AsyncSession, doc: dict[str, Any], user_id: UUID
) -> AtelierSession | None:
    """The journey this draft was saved as, unless an order already depends on that version."""
    try:
        journey_id = UUID(str(doc.get("saved_journey_id")))
    except ValueError:
        return None
    saved = await session.scalar(
        select(AtelierSession)
        .where(
            AtelierSession.id == journey_id,
            AtelierSession.user_id == user_id,
            AtelierSession.preferences["contract"].astext == SAVED_JOURNEY_CONTRACT,
        )
        .with_for_update()
    )
    if saved is None or await session.scalar(
        select(ServiceOrder.id).where(ServiceOrder.journey_id == saved.id).limit(1)
    ):
        return None
    return saved


@router.get("/destinations")
async def list_editorial_destinations(
    session: SessionDep,
    knowledge: KnowledgeDep,
) -> dict[str, Any]:
    """Return the 170-entry / 34-province catalog merged with the active published CMS release."""
    overlay = await load_published_runtime_overlay(session)
    return build_editorial_catalog(knowledge, overlay=overlay)


@router.get("/destinations/{slug}")
async def read_editorial_destination(
    slug: str,
    session: SessionDep,
    knowledge: KnowledgeDep,
) -> dict[str, Any]:
    """Return editorial destination detail merged with published CMS overlays & approved media."""
    overlay = await load_published_runtime_overlay(session)
    detail = get_destination_detail(knowledge, slug, overlay=overlay)
    if detail is None:
        raise HTTPException(status_code=404, detail="Destination unavailable")
    return detail


@router.get("/media/{asset_id}")
async def read_published_media_asset(
    asset_id: UUID,
    session: SessionDep,
    variant: Literal["thumbnail", "card", "hero"] = Query(default="card"),
    v: int | None = Query(default=None, ge=1),
) -> Response:
    """Serve ONLY published, customer_presentation-approved optimized media variants."""
    del v
    from app.modules.media.service import fetch_governed_media_bytes

    raw, mime_type, _sha, headers = await fetch_governed_media_bytes(
        session,
        asset_id=asset_id,
        variant_kind=variant,
        admin_preview=False,
    )
    return Response(content=raw, media_type=mime_type, headers=headers)


@router.get(
    "/conversations/{conversation_id}/alternatives",
    response_model=WorkspaceAlternativesResponse,
)
async def get_workspace_alternatives(
    conversation_id: UUID,
    session: SessionDep,
    knowledge: KnowledgeDep,
    principal: OptionalPrincipalDep = None,
    guest_token: GuestHeader = None,
) -> WorkspaceAlternativesResponse:
    async with session.begin():
        row = await _load_owned_conversation(session, conversation_id, principal, guest_token)
        canvas = JourneyCanvasState.model_validate(row.preferences.get("canvas") or {})
        revision = int(row.preferences.get("revision") or 0)
    return WorkspaceAlternativesResponse(
        conversation_id=row.id,
        cluster=canvas.preferences.destination_cluster,
        revision=revision,
        alternatives=list_eligible_alternatives(canvas, knowledge),
    )


@router.post(
    "/conversations/{conversation_id}/workspace",
    response_model=ConciergeConversationView,
)
async def mutate_journey_workspace(
    conversation_id: UUID,
    body: WorkspaceMutationRequest,
    session: SessionDep,
    knowledge: KnowledgeDep,
    principal: OptionalPrincipalDep = None,
    guest_token: GuestHeader = None,
) -> ConciergeConversationView:
    """Validate and apply an interactive Workspace edit with optimistic concurrency."""
    async with session.begin():
        row = await _load_owned_conversation(
            session, conversation_id, principal, guest_token, for_update=True
        )
        doc = dict(row.preferences)
        current_revision = int(doc.get("revision") or 0)
        if body.expected_revision != current_revision:
            raise HTTPException(
                status_code=409,
                detail="Hành trình vừa được cập nhật ở nơi khác. Hãy tải bản mới nhất rồi chỉnh.",
            )
        canvas = JourneyCanvasState.model_validate(doc.get("canvas") or {})
        overlay = await load_published_runtime_overlay(session)
        try:
            updated_canvas, edit_summary = await apply_workspace_mutation(
                canvas, body, knowledge, overlay=overlay
            )
        except WorkspaceValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.message) from None

        now = datetime.now(UTC)
        doc["revision"] = current_revision + 1
        doc["confirmed_journey_revision"] = int(doc.get("confirmed_journey_revision") or 0) + 1
        doc["canvas"] = updated_canvas.model_dump(mode="json")
        if not doc.get("custom_title"):
            doc["title"] = _derive_title(
                updated_canvas, str(doc.get("title") or "Hành trình mới cùng ADORA")
            )
        doc["last_workspace_edit"] = edit_summary
        if updated_canvas.commercial_selection is not None and doc.get("commercial_selection"):
            doc["commercial_selection"] = updated_canvas.commercial_selection
        row.preferences = doc
        await _sync_source_survey(session, row, updated_canvas, now)
        row.phase = "refinement" if updated_canvas.composition is not None else row.phase
        row.updated_at = now
        messages = await _load_messages(session, row.id)
        view = await _build_conversation_view_for_session(
            session, row, messages, get_settings(), overlay=overlay
        )

    return view


@router.patch("/conversations/{conversation_id}", response_model=ConciergeConversationView)
async def rename_conversation(
    conversation_id: UUID,
    body: RenameConversationRequest,
    session: SessionDep,
    principal: OptionalPrincipalDep,
    guest_token: GuestHeader = None,
) -> ConciergeConversationView:
    now = datetime.now(UTC)
    async with session.begin():
        row = await _load_owned_conversation(
            session, conversation_id, principal, guest_token, for_update=True
        )
        doc = dict(row.preferences)
        doc["title"] = body.title
        doc["custom_title"] = True
        doc["revision"] = int(doc.get("revision") or 0) + 1
        row.preferences = doc
        row.updated_at = now
        messages = await _load_messages(session, row.id)
        view = await _build_conversation_view_for_session(session, row, messages, get_settings())
    return view


@router.post(
    "/conversations/{conversation_id}/proposals/{proposal_id}/confirm",
    response_model=ConciergeConversationView,
)
async def confirm_pending_itinerary_proposal(
    conversation_id: UUID,
    proposal_id: str,
    session: SessionDep,
    principal: OptionalPrincipalDep = None,
    guest_token: GuestHeader = None,
) -> ConciergeConversationView:
    """Explicitly apply a Concierge-proposed itinerary modification after customer approval."""
    now = datetime.now(UTC)
    async with session.begin():
        row = await _load_owned_conversation(
            session, conversation_id, principal, guest_token, for_update=True
        )
        doc = dict(row.preferences)
        canvas = JourneyCanvasState.model_validate(doc.get("canvas") or {})
        target = next((p for p in canvas.pending_proposals if p.id == proposal_id), None)
        if target is None:
            raise HTTPException(
                status_code=404, detail="Không tìm thấy đề xuất chỉnh sửa lịch trình."
            )
        if target.status != "pending":
            raise HTTPException(
                status_code=409,
                detail=(
                    "Đề xuất này đã được xác nhận hoặc hủy trước đó "
                    "và không thể áp dụng lặp lại."
                ),
            )
        current_confirmed_rev = int(doc.get("confirmed_journey_revision") or 0)
        if target.base_journey_revision != current_confirmed_rev:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Lịch trình hiện tại đã thay đổi sau khi đề xuất này được tạo. "
                    "Vui lòng tạo đề xuất mới trên phiên bản lịch trình mới nhất."
                ),
            )

        applied_canvas = JourneyCanvasState.model_validate(target.proposed_canvas)
        applied_canvas.confirmed_selections_locked = True
        applied_canvas.source_survey_id = canvas.source_survey_id or doc.get("source_survey_id")
        if applied_canvas.commercial_selection is None:
            applied_canvas.commercial_selection = canvas.commercial_selection or doc.get(
                "commercial_selection"
            )
        updated_proposals = []
        for p in canvas.pending_proposals:
            if p.id == proposal_id:
                updated_proposals.append(
                    p.model_copy(update={"status": "confirmed", "confirmed_at": now})
                )
            elif p.status == "pending":
                updated_proposals.append(
                    p.model_copy(update={"status": "dismissed", "dismissed_at": now})
                )
            else:
                updated_proposals.append(p)
        applied_canvas.pending_proposals = updated_proposals

        doc["revision"] = int(doc.get("revision") or 0) + 1
        doc["confirmed_journey_revision"] = current_confirmed_rev + 1
        doc["canvas"] = applied_canvas.model_dump(mode="json")
        if applied_canvas.commercial_selection is not None:
            doc["commercial_selection"] = applied_canvas.commercial_selection
        row.preferences = doc
        row.updated_at = now

        await _sync_source_survey(session, row, applied_canvas, now)

        messages = await _load_messages(session, row.id)
        view = await _build_conversation_view_for_session(session, row, messages, get_settings())
    return view


@router.post(
    "/conversations/{conversation_id}/proposals/{proposal_id}/dismiss",
    response_model=ConciergeConversationView,
)
async def dismiss_pending_itinerary_proposal(
    conversation_id: UUID,
    proposal_id: str,
    session: SessionDep,
    principal: OptionalPrincipalDep = None,
    guest_token: GuestHeader = None,
) -> ConciergeConversationView:
    """Dismiss a Concierge-proposed itinerary modification while keeping confirmed selections."""
    now = datetime.now(UTC)
    async with session.begin():
        row = await _load_owned_conversation(
            session, conversation_id, principal, guest_token, for_update=True
        )
        doc = dict(row.preferences)
        canvas = JourneyCanvasState.model_validate(doc.get("canvas") or {})
        target = next((p for p in canvas.pending_proposals if p.id == proposal_id), None)
        if target is None:
            raise HTTPException(
                status_code=404, detail="Không tìm thấy đề xuất chỉnh sửa lịch trình."
            )
        if target.status != "pending":
            raise HTTPException(
                status_code=409,
                detail="Đề xuất này đã được xử lý trước đó.",
            )
        updated_proposals = [
            p.model_copy(update={"status": "dismissed", "dismissed_at": now})
            if p.id == proposal_id
            else p
            for p in canvas.pending_proposals
        ]
        canvas.pending_proposals = updated_proposals
        doc["revision"] = int(doc.get("revision") or 0) + 1
        doc["canvas"] = canvas.model_dump(mode="json")
        row.preferences = doc
        row.updated_at = now
        messages = await _load_messages(session, row.id)
        view = await _build_conversation_view_for_session(session, row, messages, get_settings())
    return view


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: UUID,
    session: SessionDep,
    principal: OptionalPrincipalDep,
    guest_token: GuestHeader = None,
) -> None:
    async with session.begin():
        row = await _load_owned_conversation(
            session, conversation_id, principal, guest_token, for_update=True
        )
        await session.execute(delete(AtelierMessage).where(AtelierMessage.session_id == row.id))
        await session.execute(delete(AtelierSession).where(AtelierSession.id == row.id))
