"""Owner-scoped Personal Account APIs for ADORA V2-03."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.models.atelier import AtelierMessage, AtelierSession
from app.domain.models.identity import User
from app.domain.models.order_journey import ServiceOrderJourney
from app.domain.models.service_order import ServiceOrder
from app.domain.models.service_payment import (
    ServiceBankTransfer,
    ServicePaymentAttempt,
    ServicePaymentEvent,
)
from app.infrastructure.database import get_session
from app.modules.account.schemas import (
    AccountConversationItem,
    AccountConversationsPage,
    AccountDocumentItem,
    AccountDocumentsPage,
    AccountJourneyItem,
    AccountJourneysPage,
    AccountOrderItem,
    AccountOrdersPage,
    AccountOverviewCounts,
    AccountOverviewResponse,
    AccountProfileView,
    ActiveSessionsResponse,
    ActiveSessionView,
    DeleteJourneyResult,
    RenameJourneyRequest,
    RevokeOtherSessionsResponse,
    TravelPreferences,
    UpdateAccountProfileRequest,
)
from app.modules.concierge.schemas import CONCIERGE_CONTRACT
from app.modules.demo_planning.journeys import CONTRACT as SAVED_JOURNEY_CONTRACT
from app.modules.demo_planning.local_safety import local_customer_target
from app.modules.identity.dependencies import CurrentPrincipal, get_verified_principal
from app.modules.identity.repository import IdentityRepository
from app.modules.identity.security import create_access_token
from app.modules.service_commerce.order_state import payment_state, transfers_by_order

router = APIRouter(
    prefix="/account",
    tags=["account"],
    dependencies=[Depends(local_customer_target)],
)

SessionDep = Annotated[AsyncSession, Depends(get_session)]
PrincipalDep = Annotated[CurrentPrincipal, Depends(get_verified_principal)]
CurrentSessionHashHeader = Annotated[str | None, Header(alias="X-Adora-Current-Session-Hash")]

CLUSTER_LABELS_VI: dict[str, str] = {
    "hanoi": "Hà Nội",
    "dalat": "Đà Lạt",
    "danang-hoian": "Đà Nẵng – Hội An",
}

ORDER_DISCLAIMER_VI = (
    "Đơn mô phỏng, KHÔNG THU TIỀN THẬT. "
    "Không phải xác nhận đặt phòng, vé máy bay hay dịch vụ nhà cung cấp."
)
DOCUMENT_DISCLAIMER_VI = (
    "Tài liệu của đơn mô phỏng, không thu tiền thật. "
    "Không có giá trị thanh toán và không dùng để đi lại."
)
VIETQR_DISCLAIMER_VI = {
    "sepay_commercial": (
        "Phí dịch vụ ADORA thanh toán qua VietQR. Không phải hóa đơn thuế, vé hay xác nhận đặt chỗ."
    ),
    "sepay_demo": (
        "Đơn chuyển khoản thử nghiệm bằng tiền thật. "
        "Không phải hóa đơn thuế, vé hay xác nhận đặt chỗ."
    ),
}


def _safe_travel_preferences(raw: dict[str, Any] | None) -> TravelPreferences:
    if not isinstance(raw, dict) or not raw:
        return TravelPreferences()
    try:
        return TravelPreferences.model_validate(raw)
    except Exception:
        return TravelPreferences()


def _build_profile_view(user: User) -> AccountProfileView:
    preferred_lang: Literal["vi", "en"] = "en" if user.preferred_language == "en" else "vi"
    return AccountProfileView(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        status=user.status,
        roles=sorted(role.role for role in user.roles),
        email_verified=user.email_verified_at is not None,
        email_verified_at=user.email_verified_at,
        preferred_language=preferred_lang,
        travel_preferences=_safe_travel_preferences(user.travel_preferences),
        ai_consent_default=bool(user.ai_consent_default),
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _as_dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: object) -> list[Any]:
    return value if isinstance(value, list) else []


def _destination_label_for_saved(doc: dict[str, Any]) -> tuple[str, str | None, int | None, int]:
    req = _as_dict(doc.get("request"))
    cluster_val = req.get("cluster")
    cluster = cluster_val if isinstance(cluster_val, str) else None
    days_val = req.get("days")
    days = int(days_val) if isinstance(days_val, int) else None
    proposal = _as_dict(doc.get("proposal"))
    stops = _as_list(proposal.get("stops"))
    label = CLUSTER_LABELS_VI.get(cluster or "", cluster or "Việt Nam")
    return label, cluster, days, len(stops)


def _destination_label_for_draft(doc: dict[str, Any]) -> tuple[str, str | None, int | None, int]:
    canvas = _as_dict(doc.get("canvas"))
    prefs = _as_dict(canvas.get("preferences"))
    cluster_val = prefs.get("destination_cluster")
    cluster = cluster_val if isinstance(cluster_val, str) else None
    dest_val = prefs.get("destination_name")
    dest_name = dest_val if isinstance(dest_val, str) else None
    days_val = prefs.get("days")
    days = int(days_val) if isinstance(days_val, int) else None
    comp = _as_dict(canvas.get("composition"))
    stop_count = 0
    for day in _as_list(comp.get("days")):
        if isinstance(day, dict):
            stop_count += len(_as_list(day.get("visits")))
    label = dest_name or CLUSTER_LABELS_VI.get(cluster or "", "Đang khám phá")
    return label, cluster, days, stop_count


def _parse_optional_dt(value: object) -> datetime | None:
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


async def _load_owner_journey_items(
    session: AsyncSession,
    user_id: UUID,
    *,
    now: datetime,
) -> list[AccountJourneyItem]:
    rows = (
        await session.scalars(
            select(AtelierSession)
            .where(
                AtelierSession.user_id == user_id,
                AtelierSession.preferences["contract"].astext.in_(
                    [SAVED_JOURNEY_CONTRACT, CONCIERGE_CONTRACT]
                ),
            )
            .order_by(AtelierSession.updated_at.desc(), AtelierSession.id)
            .limit(120)
        )
    ).all()

    orders = (
        await session.scalars(
            select(ServiceOrder)
            .where(ServiceOrder.user_id == user_id)
            .order_by(ServiceOrder.created_at.desc(), ServiceOrder.id)
        )
    ).all()
    orders_by_journey: dict[UUID, list[ServiceOrder]] = {}
    for order in orders:
        orders_by_journey.setdefault(order.journey_id, []).append(order)

    saved_ids = {
        str(row.id)
        for row in rows
        if isinstance(row.preferences, dict)
        and row.preferences.get("contract") == SAVED_JOURNEY_CONTRACT
    }
    items: list[AccountJourneyItem] = []
    for row in rows:
        doc = row.preferences if isinstance(row.preferences, dict) else {}
        contract = doc.get("contract")
        if contract == CONCIERGE_CONTRACT:
            if row.expires_at <= now:
                continue
            if doc.get("saved_journey_id") in saved_ids:
                continue  # already listed as the journey it was saved as
            label, cluster, days, stop_count = _destination_label_for_draft(doc)
            if stop_count == 0 and cluster is None and label == "Đang khám phá":
                # Keep empty untouched chats in Conversations rather than cluttering Journeys.
                continue
            title = str(doc.get("title") or "Bản nháp hành trình ADORA")
            items.append(
                AccountJourneyItem(
                    id=row.id,
                    kind="draft",
                    title=title,
                    destination_label=label,
                    cluster=cluster,
                    days=days,
                    stop_count=stop_count,
                    revision=int(doc.get("revision") or 0),
                    mode=str(doc.get("mode") or "fallback"),
                    archived=False,
                    archived_at=None,
                    has_orders=False,
                    order_count=0,
                    can_open_workspace=True,
                    can_checkout=False,
                    created_at=row.created_at,
                    updated_at=row.updated_at,
                    retention_until=row.expires_at,
                )
            )
        elif contract == SAVED_JOURNEY_CONTRACT:
            label, cluster, days, stop_count = _destination_label_for_saved(doc)
            archived_at = _parse_optional_dt(doc.get("archived_at"))
            linked = orders_by_journey.get(row.id, [])
            latest = linked[0] if linked else None
            items.append(
                AccountJourneyItem(
                    id=row.id,
                    kind="saved",
                    title=str(doc.get("title") or "Hành trình đã lưu"),
                    destination_label=label,
                    cluster=cluster,
                    days=days,
                    stop_count=stop_count,
                    revision=int(doc.get("revision") or 1),
                    mode=str(doc.get("mode") or "deterministic-preview"),
                    archived=archived_at is not None,
                    archived_at=archived_at,
                    has_orders=bool(linked),
                    order_count=len(linked),
                    latest_order_id=latest.id if latest else None,
                    latest_order_status=latest.status if latest else None,
                    can_open_workspace=False,
                    can_checkout=archived_at is None,
                    created_at=row.created_at,
                    updated_at=row.updated_at,
                    retention_until=row.expires_at,
                )
            )
    return items


async def _load_owner_conversations(
    session: AsyncSession,
    user_id: UUID,
    *,
    now: datetime,
) -> list[AccountConversationItem]:
    rows = (
        await session.scalars(
            select(AtelierSession)
            .where(
                AtelierSession.user_id == user_id,
                AtelierSession.preferences["contract"].astext == CONCIERGE_CONTRACT,
                AtelierSession.expires_at > now,
            )
            .order_by(AtelierSession.updated_at.desc(), AtelierSession.id)
            .limit(100)
        )
    ).all()

    if not rows:
        return []

    ids = [row.id for row in rows]
    counts_rows = (
        await session.execute(
            select(AtelierMessage.session_id, func.count(AtelierMessage.id))
            .where(AtelierMessage.session_id.in_(ids))
            .group_by(AtelierMessage.session_id)
        )
    ).all()
    counts_map = {sid: int(cnt) for sid, cnt in counts_rows}

    items: list[AccountConversationItem] = []
    for row in rows:
        doc = _as_dict(row.preferences)
        canvas = _as_dict(doc.get("canvas"))
        prefs = _as_dict(canvas.get("preferences"))
        comp = canvas.get("composition") if isinstance(canvas.get("composition"), dict) else None
        dest_val = prefs.get("destination_name")
        cluster_val = prefs.get("destination_cluster")
        days_val = prefs.get("days")
        mode: Literal["live-ai", "fallback"] = (
            "live-ai" if doc.get("mode") == "live-ai" else "fallback"
        )
        items.append(
            AccountConversationItem(
                id=row.id,
                title=str(doc.get("title") or "Hành trình mới cùng ADORA"),
                revision=int(doc.get("revision") or 0),
                destination_name=dest_val if isinstance(dest_val, str) else None,
                cluster=cluster_val if isinstance(cluster_val, str) else None,
                days=int(days_val) if isinstance(days_val, int) else None,
                message_count=counts_map.get(row.id, 0),
                has_itinerary=comp is not None,
                mode=mode,
                created_at=row.created_at,
                updated_at=row.updated_at,
                expires_at=row.expires_at,
            )
        )
    return items


async def _load_owner_orders_and_documents(
    session: AsyncSession,
    user_id: UUID,
) -> tuple[list[AccountOrderItem], list[AccountDocumentItem]]:
    orders = (
        await session.scalars(
            select(ServiceOrder)
            .where(ServiceOrder.user_id == user_id)
            .order_by(ServiceOrder.created_at.desc(), ServiceOrder.id)
            .limit(100)
        )
    ).all()
    if not orders:
        return [], []

    order_ids = [o.id for o in orders]
    journey_ids = list({o.journey_id for o in orders})

    journeys_rows = (
        await session.scalars(select(AtelierSession).where(AtelierSession.id.in_(journey_ids)))
    ).all()
    journey_map = {j.id: j for j in journeys_rows}

    snapshots_rows = (
        await session.scalars(
            select(ServiceOrderJourney).where(ServiceOrderJourney.order_id.in_(order_ids))
        )
    ).all()
    snapshot_map = {s.order_id: s for s in snapshots_rows}

    attempts_rows = (
        await session.scalars(
            select(ServicePaymentAttempt)
            .where(ServicePaymentAttempt.order_id.in_(order_ids))
            .order_by(ServicePaymentAttempt.created_at.desc(), ServicePaymentAttempt.id)
        )
    ).all()
    attempts_by_order: dict[UUID, list[ServicePaymentAttempt]] = {}
    for attempt in attempts_rows:
        attempts_by_order.setdefault(attempt.order_id, []).append(attempt)

    events_rows = (
        await session.scalars(
            select(ServicePaymentEvent).where(ServicePaymentEvent.order_id.in_(order_ids))
        )
    ).all()
    event_by_attempt = {ev.attempt_id: ev for ev in events_rows}
    confirmed_transfers = (
        await session.execute(
            select(
                ServiceBankTransfer.order_id,
                ServiceBankTransfer.amount_vnd,
                ServiceBankTransfer.bank_timestamp,
                ServiceBankTransfer.receipt_sha256,
            ).where(
                ServiceBankTransfer.order_id.in_(order_ids),
                ServiceBankTransfer.disposition == "confirmed",
            )
        )
    ).all()
    bank_by_order = {transfer.order_id: transfer for transfer in confirmed_transfers}

    bank_evidence = await transfers_by_order(session, orders)

    order_items: list[AccountOrderItem] = []
    documents: list[AccountDocumentItem] = []

    for order in orders:
        snap = snapshot_map.get(order.id)
        journey_row = journey_map.get(order.journey_id)
        j_doc = (
            journey_row.preferences
            if journey_row and isinstance(journey_row.preferences, dict)
            else {}
        )
        s_doc = snap.snapshot if snap and isinstance(snap.snapshot, dict) else {}

        journey_title = str(
            s_doc.get("title") or j_doc.get("title") or f"Hành trình #{str(order.journey_id)[:8]}"
        )
        req_doc = (
            s_doc.get("request") if isinstance(s_doc.get("request"), dict) else j_doc.get("request")
        )
        cluster = req_doc.get("cluster") if isinstance(req_doc, dict) else None
        destination_label = CLUSTER_LABELS_VI.get(str(cluster or ""), "Việt Nam")

        svc_name = str((order.service_snapshot or {}).get("name") or "Dịch vụ lập kế hoạch ADORA")
        attempts = attempts_by_order.get(order.id, [])
        latest_attempt = attempts[0] if attempts else None
        succeeded_attempt = next((a for a in attempts if a.status == "succeeded_demo"), None)

        bank = bank_by_order.get(order.id)
        real = order.payment_mode != "simulated"
        has_pack = order.status in {"paid", "paid_demo"} and snap is not None
        receipt_available = succeeded_attempt is not None or bank is not None
        disclaimer = VIETQR_DISCLAIMER_VI.get(order.payment_mode, ORDER_DISCLAIMER_VI)

        order_items.append(
            AccountOrderItem(
                id=order.id,
                journey_id=order.journey_id,
                journey_title=journey_title,
                destination_label=destination_label,
                journey_revision=order.journey_revision,
                service_sku=order.service_sku,
                service_name=svc_name,
                amount_vnd=int(order.amount_vnd),
                currency=order.currency,
                status=order.status,
                has_travel_pack=has_pack,
                payment_mode=cast(
                    Literal["simulated", "sepay_demo", "sepay_commercial"], order.payment_mode
                ),
                charge_amount=order.charge_amount,
                received_amount=order.received_amount,
                payment_state=payment_state(order, bank_evidence[order.id]),
                payment_expires_at=order.payment_expires_at,
                transferred_amount=bank_evidence[order.id].transferred_vnd,
                refunded_amount=bank_evidence[order.id].refunded_vnd,
                latest_attempt_id=latest_attempt.id if latest_attempt else None,
                latest_attempt_status=latest_attempt.status if latest_attempt else None,
                receipt_available=receipt_available,
                created_at=order.created_at,
                updated_at=order.updated_at,
                disclaimer=disclaimer,
            )
        )

        if has_pack and snap is not None:
            documents.append(
                AccountDocumentItem(
                    document_type="travel_dossier",
                    order_id=order.id,
                    attempt_id=succeeded_attempt.id if succeeded_attempt else None,
                    journey_id=order.journey_id,
                    journey_title=journey_title,
                    destination_label=destination_label,
                    service_name=svc_name,
                    amount_vnd=bank.amount_vnd if bank else int(order.amount_vnd),
                    issued_at=snap.created_at,
                    pdf_cached=snap.pdf_bytes is not None,
                    sha256_prefix=(snap.pdf_sha256 or snap.snapshot_sha256)[:12],
                    disclaimer=disclaimer if real else DOCUMENT_DISCLAIMER_VI,
                )
            )
        if succeeded_attempt is not None:
            ev = event_by_attempt.get(succeeded_attempt.id)
            documents.append(
                AccountDocumentItem(
                    document_type="demo_receipt",
                    order_id=order.id,
                    attempt_id=succeeded_attempt.id,
                    journey_id=order.journey_id,
                    journey_title=journey_title,
                    destination_label=destination_label,
                    service_name=svc_name,
                    amount_vnd=int(succeeded_attempt.amount_vnd),
                    issued_at=succeeded_attempt.completed_at or succeeded_attempt.created_at,
                    pdf_cached=True,
                    sha256_prefix=ev.fingerprint[:12] if ev else None,
                    disclaimer=DOCUMENT_DISCLAIMER_VI,
                )
            )
        if bank is not None:
            documents.append(
                AccountDocumentItem(
                    document_type="sepay_receipt",
                    order_id=order.id,
                    journey_id=order.journey_id,
                    journey_title=journey_title,
                    destination_label=destination_label,
                    service_name=svc_name,
                    amount_vnd=bank.amount_vnd,
                    issued_at=bank.bank_timestamp,
                    pdf_cached=bank.receipt_sha256 is not None,
                    sha256_prefix=bank.receipt_sha256[:12] if bank.receipt_sha256 else None,
                    disclaimer=disclaimer,
                )
            )

    documents.sort(key=lambda item: item.issued_at, reverse=True)
    return order_items, documents


@router.get("/overview", response_model=AccountOverviewResponse)
async def get_account_overview(
    principal: PrincipalDep,
    session: SessionDep,
) -> AccountOverviewResponse:
    now = datetime.now(UTC)
    async with session.begin():
        user = await IdentityRepository(session).get_user_by_id(principal.user.id)
        if user is None:
            raise HTTPException(status_code=404, detail="Account unavailable")
        journeys = await _load_owner_journey_items(session, user.id, now=now)
        conversations = await _load_owner_conversations(session, user.id, now=now)
        orders, documents = await _load_owner_orders_and_documents(session, user.id)

    active_journeys = [j for j in journeys if not j.archived]
    saved_count = sum(1 for j in active_journeys if j.kind == "saved")
    draft_count = sum(1 for j in active_journeys if j.kind == "draft")
    paid_orders = sum(1 for o in orders if o.status in {"paid_demo", "paid"})

    return AccountOverviewResponse(
        profile=_build_profile_view(user),
        counts=AccountOverviewCounts(
            saved_journeys=saved_count,
            active_drafts=draft_count,
            conversations=len(conversations),
            orders=len(orders),
            paid_orders=paid_orders,
            documents=len(documents),
        ),
        featured_journey=active_journeys[0] if active_journeys else None,
        recent_journeys=active_journeys[:4],
        recent_conversations=conversations[:4],
        recent_orders=orders[:4],
        recent_documents=documents[:4],
    )


@router.get("/profile", response_model=AccountProfileView)
async def get_account_profile(
    principal: PrincipalDep,
    session: SessionDep,
) -> AccountProfileView:
    async with session.begin():
        user = await IdentityRepository(session).get_user_by_id(principal.user.id)
        if user is None:
            raise HTTPException(status_code=404, detail="Account unavailable")
    return _build_profile_view(user)


@router.patch("/profile", response_model=AccountProfileView)
async def update_account_profile(
    payload: UpdateAccountProfileRequest,
    principal: PrincipalDep,
    session: SessionDep,
) -> AccountProfileView:
    now = datetime.now(UTC)
    async with session.begin():
        repo = IdentityRepository(session)
        user = await repo.get_user_by_id_for_update(principal.user.id)
        if user is None:
            raise HTTPException(status_code=404, detail="Account unavailable")
        changed_fields: list[str] = []
        if payload.display_name is not None and payload.display_name != user.display_name:
            user.display_name = payload.display_name
            changed_fields.append("display_name")
        if (
            payload.preferred_language is not None
            and payload.preferred_language != user.preferred_language
        ):
            user.preferred_language = payload.preferred_language
            changed_fields.append("preferred_language")
        if payload.clear_travel_preferences:
            user.travel_preferences = {}
            changed_fields.append("travel_preferences_cleared")
        elif payload.travel_preferences is not None:
            user.travel_preferences = payload.travel_preferences.model_dump(mode="json")
            changed_fields.append("travel_preferences")
        if payload.ai_consent_default is not None and payload.ai_consent_default != bool(
            user.ai_consent_default
        ):
            user.ai_consent_default = payload.ai_consent_default
            changed_fields.append("ai_consent_default")
        if changed_fields:
            user.updated_at = now
            repo.add_audit_event(
                "account.profile_updated",
                actor_user_id=user.id,
                entity_type="user",
                entity_id=user.id,
                metadata={"fields": changed_fields},
            )
        profile_view = _build_profile_view(user)
    return profile_view


@router.get("/sessions", response_model=ActiveSessionsResponse)
async def list_account_sessions(
    principal: PrincipalDep,
    session: SessionDep,
    current_session_hash: CurrentSessionHashHeader = None,
) -> ActiveSessionsResponse:
    now = datetime.now(UTC)
    async with session.begin():
        rows = await IdentityRepository(session).list_active_sessions(principal.user.id, now)

    views = [
        ActiveSessionView(
            id=row.id,
            client_label=row.client_label or "Phiên đăng nhập ADORA",
            created_at=row.created_at,
            last_used_at=row.last_used_at,
            expires_at=row.expires_at,
            is_current=bool(current_session_hash and row.token_hash == current_session_hash),
        )
        for row in rows
    ]
    return ActiveSessionsResponse(sessions=views, total_active=len(views))


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_account_session(
    session_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> None:
    now = datetime.now(UTC)
    async with session.begin():
        repo = IdentityRepository(session)
        row = await repo.get_owned_refresh_session_for_update(session_id, principal.user.id)
        if row is None:
            raise HTTPException(status_code=404, detail="Session unavailable")
        if row.revoked_at is None:
            row.revoked_at = now
            repo.add_audit_event(
                "identity.session_revoked",
                actor_user_id=principal.user.id,
                entity_type="refresh_session",
                entity_id=row.id,
            )


@router.post("/sessions/revoke-others", response_model=RevokeOtherSessionsResponse)
async def revoke_other_sessions(
    principal: PrincipalDep,
    session: SessionDep,
    current_session_hash: CurrentSessionHashHeader = None,
) -> RevokeOtherSessionsResponse:
    settings = get_settings()
    now = datetime.now(UTC)
    async with session.begin():
        repo = IdentityRepository(session)
        user = await repo.get_user_by_id_for_update(principal.user.id)
        if user is None:
            raise HTTPException(status_code=404, detail="Account unavailable")
        revoked_count = await repo.revoke_other_active_sessions(
            user.id,
            current_session_hash,
            now,
        )
        # Immediately invalidate all previously issued access tokens across other sessions,
        # and issue a fresh access token strictly newer than tokens_valid_after for the caller.
        user.tokens_valid_after = now
        user.updated_at = now
        repo.add_audit_event(
            "identity.other_sessions_revoked",
            actor_user_id=user.id,
            entity_type="user",
            entity_id=user.id,
            metadata={"revoked_sessions": revoked_count},
        )
    fresh_issued_at = now + timedelta(microseconds=1000)
    fresh_access = create_access_token(principal.user.id, settings, fresh_issued_at)
    return RevokeOtherSessionsResponse(
        revoked_count=revoked_count,
        access_token=fresh_access,
        expires_in=settings.access_token_minutes * 60,
        message=(
            f"Đã thu hồi {revoked_count} phiên khác và đăng xuất các phiên đó ngay."
            if revoked_count > 0
            else "Đã làm mới mốc bảo mật token. Không có phiên thiết bị nào khác đang hoạt động."
        ),
    )


@router.get("/journeys", response_model=AccountJourneysPage)
async def list_account_journeys(
    principal: PrincipalDep,
    session: SessionDep,
    q: str | None = Query(default=None, max_length=120),
    kind: Literal["all", "saved", "draft", "ordered", "archived"] = Query(default="all"),
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> AccountJourneysPage:
    now = datetime.now(UTC)
    async with session.begin():
        items = await _load_owner_journey_items(session, principal.user.id, now=now)

    if kind == "archived":
        items = [item for item in items if item.archived]
    else:
        items = [item for item in items if not item.archived]
        if kind == "saved":
            items = [item for item in items if item.kind == "saved"]
        elif kind == "draft":
            items = [item for item in items if item.kind == "draft"]
        elif kind == "ordered":
            items = [item for item in items if item.has_orders]

    if q and q.strip():
        needle = q.strip().lower()
        items = [
            item
            for item in items
            if needle in item.title.lower() or needle in item.destination_label.lower()
        ]

    total = len(items)
    return AccountJourneysPage(
        items=items[offset : offset + limit],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch("/journeys/{journey_id}", response_model=AccountJourneyItem)
async def rename_account_journey(
    journey_id: UUID,
    payload: RenameJourneyRequest,
    principal: PrincipalDep,
    session: SessionDep,
) -> AccountJourneyItem:
    now = datetime.now(UTC)
    async with session.begin():
        row = await session.scalar(
            select(AtelierSession)
            .where(
                AtelierSession.id == journey_id,
                AtelierSession.user_id == principal.user.id,
                AtelierSession.preferences["contract"].astext.in_(
                    [SAVED_JOURNEY_CONTRACT, CONCIERGE_CONTRACT]
                ),
            )
            .with_for_update()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Journey unavailable")

        doc = dict(row.preferences)
        doc["title"] = payload.title
        if doc.get("contract") == CONCIERGE_CONTRACT:
            doc["custom_title"] = True
        doc["revision"] = int(doc.get("revision") or 0) + 1
        row.preferences = doc
        row.updated_at = now
        IdentityRepository(session).add_audit_event(
            "account.journey_renamed",
            actor_user_id=principal.user.id,
            entity_type="atelier_session",
            entity_id=row.id,
        )
        await session.flush()
        items = await _load_owner_journey_items(session, principal.user.id, now=now)

    updated = next((item for item in items if item.id == journey_id), None)
    if updated is None:
        raise HTTPException(status_code=404, detail="Journey unavailable")
    return updated


@router.delete("/journeys/{journey_id}", response_model=DeleteJourneyResult)
async def delete_or_archive_account_journey(
    journey_id: UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> DeleteJourneyResult:
    now = datetime.now(UTC)
    async with session.begin():
        row = await session.scalar(
            select(AtelierSession)
            .where(
                AtelierSession.id == journey_id,
                AtelierSession.user_id == principal.user.id,
                AtelierSession.preferences["contract"].astext == SAVED_JOURNEY_CONTRACT,
            )
            .with_for_update()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Saved journey unavailable")

        linked_order = await session.scalar(
            select(ServiceOrder.id).where(ServiceOrder.journey_id == row.id).limit(1)
        )
        linked_snapshot = await session.scalar(
            select(ServiceOrderJourney.order_id)
            .where(ServiceOrderJourney.journey_id == row.id)
            .limit(1)
        )
        repo = IdentityRepository(session)
        if linked_order is not None or linked_snapshot is not None:
            doc = dict(row.preferences)
            doc["archived_at"] = now.isoformat()
            row.preferences = doc
            row.updated_at = now
            repo.add_audit_event(
                "account.journey_archived",
                actor_user_id=principal.user.id,
                entity_type="atelier_session",
                entity_id=row.id,
                metadata={"reason": "referenced_by_order_snapshot"},
            )
            return DeleteJourneyResult(
                journey_id=row.id,
                action="archived",
                message=(
                    "Hành trình này đã gắn với đơn hàng và hồ sơ hành trình nên được "
                    "chuyển sang Lưu trữ thay vì xóa hẳn."
                ),
            )

        await session.execute(delete(AtelierSession).where(AtelierSession.id == row.id))
        repo.add_audit_event(
            "account.journey_deleted",
            actor_user_id=principal.user.id,
            entity_type="atelier_session",
            entity_id=journey_id,
        )
        return DeleteJourneyResult(
            journey_id=journey_id,
            action="deleted",
            message="Đã xóa hành trình khỏi bộ sưu tập cá nhân.",
        )


@router.get("/conversations", response_model=AccountConversationsPage)
async def list_account_conversations(
    principal: PrincipalDep,
    session: SessionDep,
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> AccountConversationsPage:
    now = datetime.now(UTC)
    async with session.begin():
        items = await _load_owner_conversations(session, principal.user.id, now=now)

    if q and q.strip():
        needle = q.strip().lower()
        items = [
            item
            for item in items
            if needle in item.title.lower()
            or (item.destination_name and needle in item.destination_name.lower())
        ]

    total = len(items)
    return AccountConversationsPage(
        items=items[offset : offset + limit],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/orders", response_model=AccountOrdersPage)
async def list_account_orders(
    principal: PrincipalDep,
    session: SessionDep,
    order_status: Literal[
        "all", "pending_payment", "expired", "paid_demo", "paid", "manual_review", "cancelled"
    ] = Query(default="all", alias="status"),
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> AccountOrdersPage:
    async with session.begin():
        orders, _ = await _load_owner_orders_and_documents(session, principal.user.id)

    if order_status != "all":
        # An expired order is still `pending_payment` in the ledger; the two filters never overlap.
        orders = [
            o
            for o in orders
            if (o.payment_state == "expired") == (order_status == "expired")
            and (order_status == "expired" or o.status == order_status)
        ]

    total = len(orders)
    return AccountOrdersPage(
        items=orders[offset : offset + limit],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/documents", response_model=AccountDocumentsPage)
async def list_account_documents(
    principal: PrincipalDep,
    session: SessionDep,
    doc_type: Literal["all", "travel_dossier", "demo_receipt", "sepay_receipt"] = Query(
        default="all", alias="type"
    ),
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> AccountDocumentsPage:
    async with session.begin():
        _, documents = await _load_owner_orders_and_documents(session, principal.user.id)

    if doc_type != "all":
        documents = [d for d in documents if d.document_type == doc_type]

    total = len(documents)
    return AccountDocumentsPage(
        items=documents[offset : offset + limit],
        total=total,
        limit=limit,
        offset=offset,
    )
