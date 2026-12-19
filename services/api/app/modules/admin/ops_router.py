"""ADORA Operations Studio API: Overview, Customers, Staff, AI Ops, Commerce, Audit & Settings."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import and_, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.models.admin_ops import (
    AdminAiConfig,
    AdminAiTelemetry,
    AdminRole,
    AdminServiceCatalogVersion,
    AdminSystemSetting,
    CmsEditorialEntry,
    CmsMediaAsset,
    CmsSourceGovernance,
    StaffRoleAssignment,
)
from app.domain.models.atelier import AtelierSession
from app.domain.models.governance import AuditLog
from app.domain.models.identity import RefreshSession, User, UserRole
from app.domain.models.order_journey import ServiceOrderJourney
from app.domain.models.service_order import ServiceOrder
from app.domain.models.service_payment import (
    ServiceBankTransfer,
    ServicePaymentAttempt,
    ServicePaymentEvent,
)
from app.infrastructure.database import get_session
from app.modules.admin.dependencies import (
    AdminPrincipal,
    get_current_admin,
    record_admin_audit,
    require_admin_permission,
    resolve_user_admin_roles_and_permissions,
)
from app.modules.admin.permissions import (
    ALL_ADMIN_PERMISSION_SET,
    ALL_ADMIN_PERMISSIONS,
    CUSTOMER_SUSPENSION_AUTHORIZED_ROLES,
    RESERVED_SUPER_ADMIN_PERMISSIONS,
    ROLE_EXCLUDED_PERMISSIONS,
    effective_role_permissions,
    redact_audit_metadata,
    validate_safe_editorial_text,
)
from app.modules.admin.runtime_catalog import (
    invalidate_runtime_overlay_cache,
    load_published_runtime_overlay,
)
from app.modules.concierge.operational_budget import combined_ai_runtime_summary
from app.modules.concierge.privacy import evaluate_live_authorization
from app.modules.concierge.schemas import CONCIERGE_CONTRACT
from app.modules.demo_planning.journeys import CONTRACT as SAVED_CONTRACT
from app.modules.identity.security import hash_password
from app.modules.service_commerce.order_state import (
    payment_state,
    transfer_resolutions,
    transfers_by_order,
)

router = APIRouter(prefix="/admin", tags=["admin-operations"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
CANONICAL_DEMO_SKU = "ADORA-PLANNING-DEMO"
CANONICAL_DEMO_AMOUNT_VND = 100_000


class StrictAdminModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# 1. Operations Overview
# ---------------------------------------------------------------------------


@router.get("/overview")
async def get_operations_overview(
    admin: Annotated[AdminPrincipal, Depends(get_current_admin)],
    session: SessionDep,
) -> dict[str, Any]:
    """Role-aware executive overview backed strictly by live PostgreSQL aggregates."""
    now = datetime.now(UTC)
    perms = admin.permissions
    settings = get_settings()

    async with session.begin():
        overlay = await load_published_runtime_overlay(session)

        customer_total = 0
        customer_active = 0
        customer_suspended = 0
        if "customers.read" in perms:
            staff_ids_sq = select(UserRole.user_id).where(UserRole.role == "admin")
            customer_total = int(
                await session.scalar(
                    select(func.count(User.id)).where(User.id.notin_(staff_ids_sq))
                )
                or 0
            )
            customer_active = int(
                await session.scalar(
                    select(func.count(User.id)).where(
                        User.id.notin_(staff_ids_sq), User.status == "active"
                    )
                )
                or 0
            )
            customer_suspended = int(
                await session.scalar(
                    select(func.count(User.id)).where(
                        User.id.notin_(staff_ids_sq), User.status == "suspended"
                    )
                )
                or 0
            )

        staff_active = 0
        if "staff.read" in perms:
            staff_active = int(
                await session.scalar(
                    select(func.count(func.distinct(StaffRoleAssignment.user_id))).where(
                        StaffRoleAssignment.revoked_at.is_(None)
                    )
                )
                or 0
            )

        cms_pending_review = 0
        cms_approved_ready = 0
        cms_drafts = 0
        media_pending = 0
        sources_restricted = 0
        if "knowledge.read" in perms:
            cms_drafts = int(
                await session.scalar(
                    select(func.count(CmsEditorialEntry.id)).where(
                        CmsEditorialEntry.status == "draft"
                    )
                )
                or 0
            )
            cms_pending_review = int(
                await session.scalar(
                    select(func.count(CmsEditorialEntry.id)).where(
                        CmsEditorialEntry.status == "in_review"
                    )
                )
                or 0
            )
            cms_approved_ready = int(
                await session.scalar(
                    select(func.count(CmsEditorialEntry.id)).where(
                        CmsEditorialEntry.status == "approved"
                    )
                )
                or 0
            )
            media_pending = int(
                await session.scalar(
                    select(func.count(CmsMediaAsset.id)).where(
                        CmsMediaAsset.status.in_(("draft", "in_review", "approved"))
                    )
                )
                or 0
            )
            sources_restricted = int(
                await session.scalar(
                    select(func.count(CmsSourceGovernance.id)).where(
                        CmsSourceGovernance.verification_status.in_(("restricted", "under_review"))
                    )
                )
                or 0
            )

        orders_total = 0
        orders_paid_demo = 0
        orders_paid_vietqr = 0
        orders_pending = 0
        orders_cancelled = 0
        demo_revenue_vnd = 0
        commerce_real: dict[str, int] | None = None
        if "orders.read" in perms:
            orders_total = int(await session.scalar(select(func.count(ServiceOrder.id))) or 0)
            orders_paid_vietqr = int(
                await session.scalar(
                    select(func.count(ServiceOrder.id)).where(ServiceOrder.status == "paid")
                )
                or 0
            )
            orders_paid_demo = int(
                await session.scalar(
                    select(func.count(ServiceOrder.id)).where(ServiceOrder.status == "paid_demo")
                )
                or 0
            )
            orders_pending = int(
                await session.scalar(
                    select(func.count(ServiceOrder.id)).where(
                        ServiceOrder.status == "pending_payment"
                    )
                )
                or 0
            )
            orders_cancelled = int(
                await session.scalar(
                    select(func.count(ServiceOrder.id)).where(ServiceOrder.status == "cancelled")
                )
                or 0
            )
            demo_revenue_vnd = int(
                await session.scalar(
                    select(func.coalesce(func.sum(ServiceOrder.amount_vnd), 0)).where(
                        ServiceOrder.status == "paid_demo"
                    )
                )
                or 0
            )

            real_orders = (
                await session.scalars(
                    select(ServiceOrder).where(ServiceOrder.payment_mode != "simulated")
                )
            ).all()
            evidence = await transfers_by_order(session, real_orders)
            states = Counter(payment_state(o, evidence[o.id], now=now) for o in real_orders)
            commerce_real = {
                "orders_total": len(real_orders),
                "orders_paid": sum(1 for o in real_orders if o.status == "paid"),
                "orders_waiting": states["pending"],
                "orders_expired": states["expired"],
                "orders_in_review": states["manual_review"],
                "received_vnd": sum(
                    o.received_amount or 0 for o in real_orders if o.status == "paid"
                ),
                "refunded_vnd": sum(item.refunded_vnd for item in evidence.values()),
            }

        transfers_needing_review = 0
        transfers_needing_review_vnd = 0
        if "payments.read" in perms:
            open_transfers = (
                await session.scalars(
                    select(ServiceBankTransfer).where(
                        ServiceBankTransfer.disposition != "confirmed"
                    )
                )
            ).all()
            resolved = await transfer_resolutions(session, [t.provider_id for t in open_transfers])
            pending_review = [t for t in open_transfers if t.provider_id not in resolved]
            transfers_needing_review = len(pending_review)
            transfers_needing_review_vnd = sum(t.amount_vnd for t in pending_review)

        saved_journeys = 0
        active_conversations = 0
        if "journeys.read" in perms:
            saved_journeys = int(
                await session.scalar(
                    select(func.count(AtelierSession.id)).where(
                        AtelierSession.preferences["contract"].astext == SAVED_CONTRACT,
                        AtelierSession.expires_at > now,
                    )
                )
                or 0
            )
            active_conversations = int(
                await session.scalar(
                    select(func.count(AtelierSession.id)).where(
                        AtelierSession.preferences["contract"].astext == CONCIERGE_CONTRACT,
                        AtelierSession.expires_at > now,
                    )
                )
                or 0
            )

        documents_generated = 0
        if "documents.read" in perms:
            documents_generated = int(
                await session.scalar(
                    select(func.count(ServiceOrderJourney.order_id)).where(
                        ServiceOrderJourney.pdf_bytes.is_not(None)
                    )
                )
                or 0
            )

        ai_events_count = 0
        ai_fallback_count = 0
        if "ai.read" in perms:
            ai_events_count = int(
                await session.scalar(select(func.count(AdminAiTelemetry.id))) or 0
            )
            ai_fallback_count = int(
                await session.scalar(
                    select(func.count(AdminAiTelemetry.id)).where(
                        AdminAiTelemetry.mode == "fallback"
                    )
                )
                or 0
            )

        recent_audit: list[dict[str, Any]] = []
        if "audit.read" in perms:
            audit_rows = (
                await session.scalars(
                    select(AuditLog).order_by(AuditLog.occurred_at.desc()).limit(8)
                )
            ).all()
            recent_audit = [
                {
                    "id": str(r.id),
                    "action": r.action,
                    "entity_type": r.entity_type,
                    "entity_id": str(r.entity_id) if r.entity_id else None,
                    "actor_user_id": str(r.actor_user_id) if r.actor_user_id else None,
                    "created_at": r.occurred_at.isoformat(),
                    "outcome": (r.event_metadata or {}).get("outcome", "recorded"),
                }
                for r in audit_rows
            ]

    auth = evaluate_live_authorization(settings)
    warnings: list[dict[str, str]] = []
    if overlay.ai_force_fallback_only:
        warnings.append(
            {
                "severity": "info",
                "code": "ai_kill_switch_active",
                "message": (
                    "AI runtime kill-switch is active; "
                    "Concierge operates strictly in grounded local fallback."
                ),
            }
        )
    if transfers_needing_review > 0:
        warnings.append(
            {
                "severity": "attention",
                "code": "bank_transfers_need_review",
                "message": (
                    f"{transfers_needing_review} bank transfer(s) totalling "
                    f"{transfers_needing_review_vnd} VND need a staff decision."
                ),
            }
        )
    if cms_pending_review > 0:
        warnings.append(
            {
                "severity": "attention",
                "code": "cms_review_queue",
                "message": (
                    f"{cms_pending_review} Travel Knowledge revision(s) "
                    "awaiting distinct-reviewer approval."
                ),
            }
        )
    if cms_approved_ready > 0:
        warnings.append(
            {
                "severity": "attention",
                "code": "cms_publish_ready",
                "message": (
                    f"{cms_approved_ready} approved Travel Knowledge revision(s) "
                    "ready to publish to live customer runtime."
                ),
            }
        )

    return {
        "generated_at": now.isoformat(),
        "actor": {
            "id": str(admin.user.id),
            "email": admin.user.email,
            "display_name": admin.user.display_name,
            "roles": list(admin.admin_roles),
            "permission_count": len(admin.permissions),
        },
        "runtime": {
            "cms_publication_version": overlay.publication_version,
            "cms_publication_sha256": overlay.publication_sha256,
            "cms_overlaid_entries": len(overlay.entries_by_source_id)
            + len(overlay.clusters_by_key),
            "ai_force_fallback_only": overlay.ai_force_fallback_only,
            "ai_live_authorized": False if overlay.ai_force_fallback_only else auth.authorized,
            "ai_authorization_reason": (
                "admin_runtime_kill_switch_active"
                if overlay.ai_force_fallback_only
                else auth.reason
            ),
            "email_mode": settings.email_delivery_profile,
            "commerce_mode": settings.commerce_mode,
        },
        "metrics": {
            "customers": {
                "total": customer_total,
                "active": customer_active,
                "suspended": customer_suspended,
            },
            "staff": {"active_assigned": staff_active},
            "knowledge": {
                "drafts": cms_drafts,
                "in_review": cms_pending_review,
                "approved_ready": cms_approved_ready,
                "media_pending": media_pending,
                "sources_requiring_attention": sources_restricted,
            },
            "journeys": {
                "saved_journeys": saved_journeys,
                "active_conversations": active_conversations,
            },
            "commerce_simulated": {
                "label": "Simulated Demo Totals (VND) — not real payment revenue",
                "orders_total": orders_total,
                "orders_paid_demo": orders_paid_demo,
                "orders_pending": orders_pending,
                "orders_cancelled": orders_cancelled,
                "orders_paid_vietqr": orders_paid_vietqr,
                "simulated_paid_total_vnd": demo_revenue_vnd,
                "travel_dossiers_generated": documents_generated,
            },
            "commerce_real": (
                commerce_real
                | {
                    "transfers_in_review": transfers_needing_review,
                    "transfers_in_review_vnd": transfers_needing_review_vnd,
                }
                if commerce_real is not None
                else None
            ),
            "ai_telemetry": {
                "recorded_turns": ai_events_count,
                "fallback_turns": ai_fallback_count,
                "historical_calls_used": auth.calls_used,
                "historical_estimated_cost_usd": auth.estimated_cost_usd,
            },
        },
        "warnings": warnings,
        "recent_audit": recent_audit,
    }


# ---------------------------------------------------------------------------
# 2. Customer Management & Session Revocation
# ---------------------------------------------------------------------------


class CustomerStatusRequest(StrictAdminModel):
    status: Literal["active", "suspended"]
    reason: str = Field(min_length=4, max_length=300)


class ReasonOnlyRequest(StrictAdminModel):
    reason: str = Field(min_length=4, max_length=300)


@router.get("/customers")
async def list_customers(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("customers.read"))],
    session: SessionDep,
    q: str | None = Query(default=None, max_length=120),
    account_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    now = datetime.now(UTC)
    async with session.begin():
        staff_ids_sq = select(UserRole.user_id).where(UserRole.role == "admin")
        stmt = select(User).where(User.id.notin_(staff_ids_sq))
        if account_status in {"active", "suspended", "deleted"}:
            stmt = stmt.where(User.status == account_status)
        if q and q.strip():
            term = f"%{q.strip().lower()}%"
            stmt = stmt.where(
                func.lower(User.email).like(term) | func.lower(User.display_name).like(term)
            )
        rows = (await session.scalars(stmt.order_by(User.created_at.desc()).limit(limit))).all()

        items: list[dict[str, Any]] = []
        for u in rows:
            active_sessions = int(
                await session.scalar(
                    select(func.count(RefreshSession.id)).where(
                        RefreshSession.user_id == u.id,
                        RefreshSession.session_scope == "customer",
                        RefreshSession.revoked_at.is_(None),
                        RefreshSession.expires_at > now,
                    )
                )
                or 0
            )
            saved_count = int(
                await session.scalar(
                    select(func.count(AtelierSession.id)).where(
                        AtelierSession.user_id == u.id,
                        AtelierSession.preferences["contract"].astext == SAVED_CONTRACT,
                    )
                )
                or 0
            )
            orders_count = int(
                await session.scalar(
                    select(func.count(ServiceOrder.id)).where(ServiceOrder.user_id == u.id)
                )
                or 0
            )
            items.append(
                {
                    "id": str(u.id),
                    "email": u.email,
                    "display_name": u.display_name,
                    "status": u.status,
                    "email_verified": u.email_verified_at is not None,
                    "email_verified_at": u.email_verified_at.isoformat()
                    if u.email_verified_at
                    else None,
                    "created_at": u.created_at.isoformat(),
                    "tokens_valid_after": u.tokens_valid_after.isoformat()
                    if u.tokens_valid_after
                    else None,
                    "active_sessions": active_sessions,
                    "saved_journeys_count": saved_count,
                    "orders_count": orders_count,
                }
            )
    return {"items": items, "total": len(items)}


@router.get("/customers/{customer_id}")
async def get_customer_detail(
    customer_id: UUID,
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("customers.read"))],
    session: SessionDep,
) -> dict[str, Any]:
    """Return customer account metadata, sessions, journeys & orders (no private transcripts)."""
    now = datetime.now(UTC)
    async with session.begin():
        user = await session.get(User, customer_id)
        if user is None:
            raise HTTPException(status_code=404, detail="Customer account not found")
        is_staff = await session.scalar(
            select(UserRole.role).where(UserRole.user_id == customer_id, UserRole.role == "admin")
        )
        if is_staff is not None:
            raise HTTPException(
                status_code=404,
                detail="Account belongs to staff directory; manage via /admin/staff",
            )

        sessions = (
            await session.scalars(
                select(RefreshSession)
                .where(
                    RefreshSession.user_id == customer_id,
                    RefreshSession.session_scope == "customer",
                )
                .order_by(RefreshSession.created_at.desc())
                .limit(20)
            )
        ).all()

        saved_rows = (
            await session.scalars(
                select(AtelierSession)
                .where(
                    AtelierSession.user_id == customer_id,
                    AtelierSession.preferences["contract"].astext == SAVED_CONTRACT,
                )
                .order_by(AtelierSession.updated_at.desc())
                .limit(25)
            )
        ).all()

        conv_count = int(
            await session.scalar(
                select(func.count(AtelierSession.id)).where(
                    AtelierSession.user_id == customer_id,
                    AtelierSession.preferences["contract"].astext == CONCIERGE_CONTRACT,
                    AtelierSession.expires_at > now,
                )
            )
            or 0
        )

        orders = (
            await session.scalars(
                select(ServiceOrder)
                .where(ServiceOrder.user_id == customer_id)
                .order_by(ServiceOrder.created_at.desc())
                .limit(25)
            )
        ).all()

        audits = (
            await session.scalars(
                select(AuditLog)
                .where(AuditLog.entity_id == customer_id)
                .order_by(AuditLog.occurred_at.desc())
                .limit(15)
            )
        ).all()

    return {
        "customer": {
            "id": str(user.id),
            "email": user.email,
            "display_name": user.display_name,
            "status": user.status,
            "email_verified": user.email_verified_at is not None,
            "email_verified_at": user.email_verified_at.isoformat()
            if user.email_verified_at
            else None,
            "created_at": user.created_at.isoformat(),
            "updated_at": user.updated_at.isoformat(),
            "tokens_valid_after": user.tokens_valid_after.isoformat()
            if user.tokens_valid_after
            else None,
            "active_conversations_count": conv_count,
            "transcript_privacy_notice": (
                "Private customer Concierge message transcripts are excluded "
                "from admin support views."
            ),
        },
        "sessions": [
            {
                "id": str(s.id),
                "device_label": s.client_label,
                "created_at": s.created_at.isoformat(),
                "expires_at": s.expires_at.isoformat(),
                "revoked_at": s.revoked_at.isoformat() if s.revoked_at else None,
                "active": s.revoked_at is None and s.expires_at > now,
            }
            for s in sessions
        ],
        "saved_journeys": [
            {
                "id": str(j.id),
                "title": str((j.preferences or {}).get("title") or "Saved Journey"),
                "revision": int((j.preferences or {}).get("revision") or 1),
                "cluster": ((j.preferences or {}).get("proposal") or {})
                .get("request", {})
                .get("cluster"),
                "days": ((j.preferences or {}).get("proposal") or {})
                .get("request", {})
                .get("days"),
                "updated_at": j.updated_at.isoformat(),
            }
            for j in saved_rows
        ],
        "orders": [
            {
                "id": str(o.id),
                "service_sku": o.service_sku,
                "amount_vnd": int(o.amount_vnd),
                "currency": o.currency,
                "status": o.status,
                "created_at": o.created_at.isoformat(),
            }
            for o in orders
        ],
        "audit_history": [
            {
                "id": str(a.id),
                "action": a.action,
                "created_at": a.occurred_at.isoformat(),
                "metadata": redact_audit_metadata(a.event_metadata),
            }
            for a in audits
        ],
    }


@router.post("/customers/{customer_id}/status")
async def update_customer_status(
    customer_id: UUID,
    body: CustomerStatusRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("customers.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    """Suspend or reactivate a customer account. Restricted to Super Admin & Operations Manager."""
    if not (set(admin.admin_roles) & CUSTOMER_SUSPENSION_AUTHORIZED_ROLES):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Customer suspension/reactivation requires super_admin or operations_manager",
        )
    now = datetime.now(UTC)
    reason = validate_safe_editorial_text(body.reason, "reason")

    async with session.begin():
        user = await session.scalar(select(User).where(User.id == customer_id).with_for_update())
        if user is None:
            raise HTTPException(status_code=404, detail="Customer account not found")
        is_staff = await session.scalar(
            select(UserRole.role).where(UserRole.user_id == customer_id, UserRole.role == "admin")
        )
        if is_staff is not None:
            raise HTTPException(
                status_code=403,
                detail="Cannot modify staff accounts through customer endpoint",
            )
        if user.status == "deleted":
            raise HTTPException(
                status_code=409, detail="Deleted customer account cannot be modified"
            )

        previous_status = user.status
        revoked_count = 0
        user.status = body.status
        user.updated_at = now
        if body.status == "suspended":
            user.tokens_valid_after = now
            res = await session.execute(
                update(RefreshSession)
                .where(
                    RefreshSession.user_id == customer_id,
                    RefreshSession.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            revoked_count = int(getattr(res, "rowcount", 0) or 0)

        record_admin_audit(
            session,
            admin,
            action=f"admin.customer.{body.status}",
            entity_type="customer_account",
            entity_id=customer_id,
            reason=reason,
            before={"status": previous_status},
            after={"status": body.status, "revoked_sessions": revoked_count},
        )

    return {
        "customer_id": str(customer_id),
        "previous_status": previous_status,
        "status": body.status,
        "revoked_sessions": revoked_count,
        "updated_at": now.isoformat(),
    }


@router.post("/customers/{customer_id}/revoke-sessions")
async def revoke_customer_sessions(
    customer_id: UUID,
    body: ReasonOnlyRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("sessions.revoke"))],
    session: SessionDep,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    reason = validate_safe_editorial_text(body.reason, "reason")
    async with session.begin():
        user = await session.scalar(select(User).where(User.id == customer_id).with_for_update())
        if user is None:
            raise HTTPException(status_code=404, detail="Customer account not found")
        is_staff = await session.scalar(
            select(UserRole.role).where(UserRole.user_id == customer_id, UserRole.role == "admin")
        )
        if is_staff is not None:
            raise HTTPException(
                status_code=403, detail="Use /admin/staff for staff session revocation"
            )

        user.tokens_valid_after = now
        user.updated_at = now
        res = await session.execute(
            update(RefreshSession)
            .where(
                RefreshSession.user_id == customer_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        revoked_count = int(getattr(res, "rowcount", 0) or 0)
        record_admin_audit(
            session,
            admin,
            action="admin.customer.sessions_revoked",
            entity_type="customer_account",
            entity_id=customer_id,
            reason=reason,
            after={"revoked_sessions": revoked_count},
        )
    return {
        "customer_id": str(customer_id),
        "revoked_sessions": revoked_count,
        "tokens_valid_after": now.isoformat(),
    }


# ---------------------------------------------------------------------------
# 3. Staff Accounts & Role-Based Access Control (RBAC)
# ---------------------------------------------------------------------------


class CreateStaffRequest(StrictAdminModel):
    email: EmailStr
    display_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=12, max_length=128)
    role_codes: list[str] = Field(min_length=1, max_length=4)
    reason: str = Field(min_length=4, max_length=300)

    @field_validator("display_name", "reason")
    @classmethod
    def _safe_text(cls, v: str) -> str:
        return validate_safe_editorial_text(v, "staff_field")


class UpdateStaffRolesRequest(StrictAdminModel):
    role_codes: list[str] = Field(min_length=1, max_length=4)
    reason: str = Field(min_length=4, max_length=300)

    @field_validator("reason")
    @classmethod
    def _safe_reason(cls, v: str) -> str:
        return validate_safe_editorial_text(v, "reason")


class UpdateStaffStatusRequest(StrictAdminModel):
    status: Literal["active", "suspended"]
    reason: str = Field(min_length=4, max_length=300)

    @field_validator("reason")
    @classmethod
    def _safe_reason(cls, v: str) -> str:
        return validate_safe_editorial_text(v, "reason")


class UpdateRolePermissionsRequest(StrictAdminModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, min_length=4, max_length=300)
    permissions: list[str] = Field(min_length=1, max_length=30)
    reason: str = Field(min_length=4, max_length=300)


async def _count_other_active_super_admins(session: AsyncSession, exclude_user_id: UUID) -> int:
    # Serialize concurrent Super Admin demotion/suspension checks to prevent zero-admin lockout.
    await session.scalar(
        select(AdminRole.code).where(AdminRole.code == "super_admin").with_for_update()
    )
    return int(
        await session.scalar(
            select(func.count(func.distinct(StaffRoleAssignment.user_id)))
            .join(User, User.id == StaffRoleAssignment.user_id)
            .where(
                StaffRoleAssignment.role_code == "super_admin",
                StaffRoleAssignment.revoked_at.is_(None),
                User.status == "active",
                User.id != exclude_user_id,
            )
        )
        or 0
    )


@router.get("/staff")
async def list_staff(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("staff.read"))],
    session: SessionDep,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    async with session.begin():
        staff_users = (
            await session.scalars(
                select(User)
                .join(UserRole, UserRole.user_id == User.id)
                .where(UserRole.role == "admin")
                .order_by(User.created_at.asc())
            )
        ).all()

        items: list[dict[str, Any]] = []
        for u in staff_users:
            roles, perms = await resolve_user_admin_roles_and_permissions(session, u.id)
            active_sessions = int(
                await session.scalar(
                    select(func.count(RefreshSession.id)).where(
                        RefreshSession.user_id == u.id,
                        RefreshSession.session_scope == "admin",
                        RefreshSession.revoked_at.is_(None),
                        RefreshSession.expires_at > now,
                    )
                )
                or 0
            )
            items.append(
                {
                    "id": str(u.id),
                    "email": u.email,
                    "display_name": u.display_name,
                    "status": u.status,
                    "roles": list(roles),
                    "permissions": sorted(perms),
                    "active_admin_sessions": active_sessions,
                    "created_at": u.created_at.isoformat(),
                    "tokens_valid_after": u.tokens_valid_after.isoformat()
                    if u.tokens_valid_after
                    else None,
                }
            )
    return {"items": items, "total": len(items)}


@router.post("/staff", status_code=status.HTTP_201_CREATED)
async def create_staff_account(
    body: CreateStaffRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("staff.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    normalized_email = str(body.email).strip().lower()
    requested_roles = sorted(set(body.role_codes))
    now = datetime.now(UTC)

    async with session.begin():
        existing = await session.scalar(
            select(User).where(func.lower(User.email) == normalized_email)
        )
        if existing is not None:
            raise HTTPException(status_code=409, detail="Email is already registered")

        valid_roles = set(
            (
                await session.scalars(
                    select(AdminRole.code).where(AdminRole.code.in_(requested_roles))
                )
            ).all()
        )
        if valid_roles != set(requested_roles):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="One or more requested admin role codes do not exist",
            )

        staff_user = User(
            email=normalized_email,
            password_hash=hash_password(body.password),
            display_name=body.display_name,
            status="active",
            email_verified_at=now,
        )
        session.add(staff_user)
        await session.flush()

        session.add(UserRole(user_id=staff_user.id, role="admin"))
        for code in requested_roles:
            session.add(
                StaffRoleAssignment(
                    user_id=staff_user.id,
                    role_code=code,
                    assigned_by=admin.user.id,
                    reason=body.reason,
                )
            )
        record_admin_audit(
            session,
            admin,
            action="admin.staff.created",
            entity_type="staff_account",
            entity_id=staff_user.id,
            reason=body.reason,
            after={"email": normalized_email, "roles": requested_roles, "status": "active"},
        )
        roles, perms = await resolve_user_admin_roles_and_permissions(session, staff_user.id)

    return {
        "id": str(staff_user.id),
        "email": staff_user.email,
        "display_name": staff_user.display_name,
        "status": staff_user.status,
        "roles": list(roles),
        "permissions": sorted(perms),
    }


@router.patch("/staff/{staff_id}/roles")
async def update_staff_roles(
    staff_id: UUID,
    body: UpdateStaffRolesRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("staff.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    requested_roles = sorted(set(body.role_codes))
    now = datetime.now(UTC)

    async with session.begin():
        # Acquire transaction-scoped advisory lock BEFORE row-locking any user row to prevent
        # cross-user FK ShareLock deadlocks during concurrent Super Admin demotion/suspension.
        await session.execute(text("SELECT pg_advisory_xact_lock(72041002)"))
        target = await session.scalar(select(User).where(User.id == staff_id).with_for_update())
        if target is None:
            raise HTTPException(status_code=404, detail="Staff account not found")
        has_admin_base = await session.scalar(
            select(UserRole.role).where(UserRole.user_id == staff_id, UserRole.role == "admin")
        )
        if has_admin_base is None:
            raise HTTPException(status_code=404, detail="Target user is not a staff account")

        valid_roles = set(
            (
                await session.scalars(
                    select(AdminRole.code).where(AdminRole.code.in_(requested_roles))
                )
            ).all()
        )
        if valid_roles != set(requested_roles):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="One or more requested role codes do not exist",
            )

        current_roles, _ = await resolve_user_admin_roles_and_permissions(session, staff_id)

        # Prevent self-escalation and prevent locking out the last active super_admin
        if (
            staff_id == admin.user.id
            and "super_admin" in requested_roles
            and "super_admin" not in current_roles
        ):
            raise HTTPException(
                status_code=403, detail="Self-escalation to super_admin is forbidden"
            )
        if "super_admin" in current_roles and "super_admin" not in requested_roles:
            others = await _count_other_active_super_admins(session, staff_id)
            if others < 1:
                raise HTTPException(
                    status_code=409,
                    detail="Cannot remove super_admin from the last active Super Admin",
                )

        # Revoke removed roles and assign added roles
        to_revoke = set(current_roles) - set(requested_roles)
        to_add = set(requested_roles) - set(current_roles)
        if to_revoke:
            await session.execute(
                update(StaffRoleAssignment)
                .where(
                    StaffRoleAssignment.user_id == staff_id,
                    StaffRoleAssignment.role_code.in_(list(to_revoke)),
                    StaffRoleAssignment.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
        for code in sorted(to_add):
            session.add(
                StaffRoleAssignment(
                    user_id=staff_id,
                    role_code=code,
                    assigned_by=admin.user.id,
                    reason=body.reason,
                )
            )

        # Force immediate live re-evaluation on existing tokens if any role was removed
        if to_revoke:
            target.tokens_valid_after = now
            target.updated_at = now

        new_roles, new_perms = await resolve_user_admin_roles_and_permissions(session, staff_id)
        record_admin_audit(
            session,
            admin,
            action="admin.staff.roles_updated",
            entity_type="staff_account",
            entity_id=staff_id,
            reason=body.reason,
            before={"roles": list(current_roles)},
            after={"roles": list(new_roles)},
        )

    return {
        "staff_id": str(staff_id),
        "roles": list(new_roles),
        "permissions": sorted(new_perms),
        "updated_at": now.isoformat(),
    }


@router.post("/staff/{staff_id}/status")
async def update_staff_status(
    staff_id: UUID,
    body: UpdateStaffStatusRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("staff.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    async with session.begin():
        # Acquire transaction-scoped advisory lock BEFORE row-locking any user row to prevent
        # cross-user FK ShareLock deadlocks during concurrent Super Admin demotion/suspension.
        await session.execute(text("SELECT pg_advisory_xact_lock(72041002)"))
        target = await session.scalar(select(User).where(User.id == staff_id).with_for_update())
        if target is None:
            raise HTTPException(status_code=404, detail="Staff account not found")
        current_roles, _ = await resolve_user_admin_roles_and_permissions(session, staff_id)
        if body.status == "suspended" and "super_admin" in current_roles:
            others = await _count_other_active_super_admins(session, staff_id)
            if others < 1:
                raise HTTPException(
                    status_code=409,
                    detail="Cannot suspend the last active Super Admin",
                )
        prev = target.status
        target.status = body.status
        target.updated_at = now
        revoked = 0
        if body.status == "suspended":
            target.tokens_valid_after = now
            res = await session.execute(
                update(RefreshSession)
                .where(
                    RefreshSession.user_id == staff_id,
                    RefreshSession.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            revoked = int(getattr(res, "rowcount", 0) or 0)

        record_admin_audit(
            session,
            admin,
            action=f"admin.staff.{body.status}",
            entity_type="staff_account",
            entity_id=staff_id,
            reason=body.reason,
            before={"status": prev},
            after={"status": body.status, "revoked_sessions": revoked},
        )
    return {
        "staff_id": str(staff_id),
        "previous_status": prev,
        "status": body.status,
        "revoked_sessions": revoked,
    }


@router.post("/staff/{staff_id}/revoke-sessions")
async def revoke_staff_sessions(
    staff_id: UUID,
    body: ReasonOnlyRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("staff.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    reason = validate_safe_editorial_text(body.reason, "reason")
    async with session.begin():
        # Acquire transaction-scoped advisory lock BEFORE row-locking any user row to prevent
        # cross-user FK ShareLock deadlocks during concurrent Super Admin demotion/suspension.
        await session.execute(text("SELECT pg_advisory_xact_lock(72041002)"))
        target = await session.scalar(select(User).where(User.id == staff_id).with_for_update())
        if target is None:
            raise HTTPException(status_code=404, detail="Staff account not found")
        target.tokens_valid_after = now
        target.updated_at = now
        res = await session.execute(
            update(RefreshSession)
            .where(
                RefreshSession.user_id == staff_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        revoked = int(getattr(res, "rowcount", 0) or 0)
        record_admin_audit(
            session,
            admin,
            action="admin.staff.sessions_revoked",
            entity_type="staff_account",
            entity_id=staff_id,
            reason=reason,
            after={"revoked_sessions": revoked},
        )
    return {"staff_id": str(staff_id), "revoked_sessions": revoked}


@router.get("/roles")
async def list_roles(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("staff.read"))],
    session: SessionDep,
) -> dict[str, Any]:
    async with session.begin():
        rows = (await session.scalars(select(AdminRole).order_by(AdminRole.code.asc()))).all()
        count_rows = (
            await session.execute(
                select(StaffRoleAssignment.role_code, func.count(StaffRoleAssignment.id))
                .where(StaffRoleAssignment.revoked_at.is_(None))
                .group_by(StaffRoleAssignment.role_code)
            )
        ).all()
        counts: dict[str, int] = {str(code): int(cnt) for code, cnt in count_rows}
    return {
        "all_permissions": list(ALL_ADMIN_PERMISSIONS),
        "reserved_super_admin_permissions": sorted(RESERVED_SUPER_ADMIN_PERMISSIONS),
        "items": [
            {
                "code": r.code,
                "display_name": r.display_name,
                "description": r.description,
                "is_system": r.is_system,
                "permissions": effective_role_permissions(r.code, list(r.permissions or [])),
                "active_members": int(counts.get(r.code, 0)),
                "updated_at": r.updated_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.patch("/roles/{role_code}")
async def update_role_permissions(
    role_code: str,
    body: UpdateRolePermissionsRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("roles.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    if role_code == "super_admin":
        raise HTTPException(
            status_code=403,
            detail="Canonical super_admin role permissions are immutable to prevent lockout",
        )
    requested = sorted(set(body.permissions))
    invalid = [p for p in requested if p not in ALL_ADMIN_PERMISSION_SET]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unknown permissions: {', '.join(invalid)}",
        )
    forbidden = [p for p in requested if p in RESERVED_SUPER_ADMIN_PERMISSIONS]
    if forbidden:
        raise HTTPException(
            status_code=403,
            detail=f"Permissions reserved exclusively for super_admin: {', '.join(forbidden)}",
        )
    role_excluded = ROLE_EXCLUDED_PERMISSIONS.get(role_code, frozenset())
    disallowed_for_role = [p for p in requested if p in role_excluded]
    if disallowed_for_role:
        raise HTTPException(
            status_code=403,
            detail=(
                f"Permissions disallowed by least-privilege policy for '{role_code}': "
                f"{', '.join(disallowed_for_role)}"
            ),
        )

    now = datetime.now(UTC)
    reason = validate_safe_editorial_text(body.reason, "reason")
    async with session.begin():
        role = await session.get(AdminRole, role_code)
        if role is None:
            raise HTTPException(status_code=404, detail="Admin role not found")
        before = list(role.permissions or [])
        role.permissions = requested
        if body.display_name:
            role.display_name = validate_safe_editorial_text(body.display_name, "display_name")
        if body.description:
            role.description = validate_safe_editorial_text(body.description, "description")
        role.updated_at = now
        record_admin_audit(
            session,
            admin,
            action="admin.role.updated",
            entity_type="admin_role",
            reason=reason,
            before={"role_code": role_code, "permissions": before},
            after={"role_code": role_code, "permissions": requested},
        )
    return {
        "code": role.code,
        "display_name": role.display_name,
        "description": role.description,
        "permissions": requested,
        "updated_at": now.isoformat(),
    }


# ---------------------------------------------------------------------------
# 4. AI Operations & Safety Controls (Zero external spend authorized)
# ---------------------------------------------------------------------------


class CreateAiConfigRequest(StrictAdminModel):
    prompt_label: str = Field(min_length=3, max_length=120)
    system_prompt_notes: str = Field(min_length=10, max_length=1500)
    force_fallback_only: bool = True
    max_calls_cap: int = Field(default=40, ge=1, le=40)
    max_input_tokens_cap: int = Field(default=4000, ge=256, le=4000)
    max_output_tokens_cap: int = Field(default=1024, ge=128, le=1024)
    review_notes: str | None = Field(default=None, max_length=300)

    @field_validator("prompt_label", "system_prompt_notes")
    @classmethod
    def _safe(cls, v: str) -> str:
        return validate_safe_editorial_text(v, "ai_config")


class ActivateAiConfigRequest(StrictAdminModel):
    reason: str = Field(min_length=4, max_length=300)


@router.get("/ai/overview")
async def get_ai_operations_overview(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("ai.read"))],
    session: SessionDep,
) -> dict[str, Any]:
    settings = get_settings()
    auth = evaluate_live_authorization(settings)
    async with session.begin():
        overlay = await load_published_runtime_overlay(session)
        configs = (
            await session.scalars(
                select(AdminAiConfig).order_by(AdminAiConfig.version_no.desc()).limit(25)
            )
        ).all()
        telemetry = (
            await session.scalars(
                select(AdminAiTelemetry).order_by(AdminAiTelemetry.occurred_at.desc()).limit(60)
            )
        ).all()
        all_telemetry = (await session.scalars(select(AdminAiTelemetry))).all()
        op_profile = await combined_ai_runtime_summary(
            session, settings, kill_switch_active=overlay.ai_force_fallback_only
        )

    inv_rows = [t for t in all_telemetry if t.event_kind.startswith("provider_invocation:")]
    turn_rows = [t for t in all_telemetry if t.event_kind.startswith("turn:")]
    legacy_rows = [
        t
        for t in all_telemetry
        if not t.event_kind.startswith("provider_invocation:")
        and not t.event_kind.startswith("turn:")
    ]
    measured_inv = [t for t in inv_rows if ":measured" in t.provider_status]
    conservative_inv = [t for t in inv_rows if ":reserved_conservative" in t.provider_status]
    telemetry_aggregates = {
        "provider_invocations": {
            "scope": (
                "provider_invocation_records_including_continuations_cancellations_and_failures"
            ),
            "total_count": len(inv_rows),
            "completed_count": sum(
                1 for t in inv_rows if t.event_kind == "provider_invocation:completed"
            ),
            "continuation_count": sum(
                1 for t in inv_rows if t.event_kind == "provider_invocation:continuation"
            ),
            "cancelled_count": sum(
                1 for t in inv_rows if t.event_kind.startswith("provider_invocation:cancelled")
            ),
            "failed_count": sum(
                1 for t in inv_rows if t.event_kind.startswith("provider_invocation:failed")
            ),
            "measured_input_tokens": sum(int(t.input_tokens) for t in measured_inv),
            "measured_output_tokens": sum(int(t.output_tokens) for t in measured_inv),
            "conservative_reserved_input_tokens": sum(
                int(t.input_tokens) for t in conservative_inv
            ),
            "conservative_reserved_output_tokens": sum(
                int(t.output_tokens) for t in conservative_inv
            ),
            "total_input_tokens": sum(int(t.input_tokens) for t in inv_rows),
            "total_output_tokens": sum(int(t.output_tokens) for t in inv_rows),
            "total_estimated_cost_usd": round(
                sum(int(t.estimated_cost_microusd) for t in inv_rows) / 1_000_000.0, 6
            ),
        },
        "customer_turns": {
            "scope": "customer_conversation_turns_distinct_from_provider_invocation_budget",
            "completed_live_turns": sum(1 for t in turn_rows if t.event_kind == "turn:completed"),
            "cancelled_turns": sum(1 for t in turn_rows if t.event_kind == "turn:cancelled"),
            "fallback_turns": sum(1 for t in turn_rows if t.event_kind == "turn:fallback"),
            "legacy_turn_rows_preserved": len(legacy_rows),
            "legacy_turn_input_tokens": sum(int(t.input_tokens) for t in legacy_rows),
            "legacy_turn_output_tokens": sum(int(t.output_tokens) for t in legacy_rows),
        },
        "reconciliation_policy": (
            "The external authorization ledger is the authoritative budget-consumption record. "
            "Provider invocation telemetry tracks every provider call (including continuations, "
            "cancellations, and failures) with explicit measured vs. conservative-reserved basis. "
            "Customer turn rows measure conversation outcomes without duplicating provider "
            "tokens; historical legacy turn rows are preserved intact without rewriting."
        ),
    }

    return {
        "policy": {
            "external_ai_spend_authorized": bool(op_profile["active_authorized"]),
            "deployment_gemini_enabled": settings.gemini_enabled,
            "deployment_concierge_ai_enabled": settings.concierge_ai_enabled,
            "runtime_model": str(op_profile["runtime_model"]),
            "authorization_status": str(op_profile["active_reason"]),
            "kill_switch_active": overlay.ai_force_fallback_only,
            "effective_max_calls_cap": overlay.ai_max_calls_cap,
            "operational_profile": op_profile,
            "historical_ledger": {
                "calls_used": auth.calls_used,
                "max_calls": auth.max_calls,
                "remaining_calls": (
                    max(0, auth.max_calls - auth.calls_used) if auth.max_calls is not None else None
                ),
                "cumulative_input_tokens": auth.cumulative_input_tokens_used,
                "max_cumulative_input_tokens": auth.max_cumulative_input_tokens,
                "cumulative_output_tokens": auth.cumulative_output_tokens_used,
                "max_cumulative_output_tokens": auth.max_cumulative_output_tokens,
                "estimated_cost_usd": auth.estimated_cost_usd,
                "max_cost_usd": auth.max_cost_usd,
                "expires_unix": auth.expires_unix,
            },
            "governance_note": (
                "Admin AI controls can enforce stricter safety caps and fallback kill-switch only; "
                "external Gemini API spend cannot be enabled or raised from the Admin UI."
            ),
        },
        "telemetry_aggregates": telemetry_aggregates,
        "configs": [
            {
                "id": str(c.id),
                "version_no": c.version_no,
                "status": c.status,
                "prompt_label": c.prompt_label,
                "system_prompt_notes": c.system_prompt_notes,
                "force_fallback_only": c.force_fallback_only,
                "max_calls_cap": c.max_calls_cap,
                "max_input_tokens_cap": c.max_input_tokens_cap,
                "max_output_tokens_cap": c.max_output_tokens_cap,
                "review_notes": c.review_notes,
                "activated_at": c.activated_at.isoformat() if c.activated_at else None,
                "created_at": c.created_at.isoformat(),
            }
            for c in configs
        ],
        "telemetry": [
            {
                "id": str(t.id),
                "event_kind": t.event_kind,
                "mode": t.mode,
                "provider_status": t.provider_status,
                "model_name": t.model_name,
                "latency_ms": t.latency_ms,
                "input_tokens": t.input_tokens,
                "output_tokens": t.output_tokens,
                "estimated_cost_microusd": t.estimated_cost_microusd,
                "fallback_reason": t.fallback_reason,
                "occurred_at": t.occurred_at.isoformat(),
            }
            for t in telemetry
        ],
    }


@router.post("/ai/configs", status_code=status.HTTP_201_CREATED)
async def create_ai_config(
    body: CreateAiConfigRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("ai.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    async with session.begin():
        max_ver = int(
            await session.scalar(select(func.coalesce(func.max(AdminAiConfig.version_no), 0))) or 0
        )
        cfg = AdminAiConfig(
            version_no=max_ver + 1,
            status="draft",
            prompt_label=body.prompt_label,
            system_prompt_notes=body.system_prompt_notes,
            force_fallback_only=body.force_fallback_only,
            max_calls_cap=body.max_calls_cap,
            max_input_tokens_cap=body.max_input_tokens_cap,
            max_output_tokens_cap=body.max_output_tokens_cap,
            author_id=admin.user.id,
            review_notes=body.review_notes,
        )
        session.add(cfg)
        await session.flush()
        record_admin_audit(
            session,
            admin,
            action="admin.ai_config.created",
            entity_type="admin_ai_config",
            entity_id=cfg.id,
            after={
                "version_no": cfg.version_no,
                "force_fallback_only": cfg.force_fallback_only,
                "max_calls_cap": cfg.max_calls_cap,
            },
        )
    return {
        "id": str(cfg.id),
        "version_no": cfg.version_no,
        "status": cfg.status,
        "prompt_label": cfg.prompt_label,
        "force_fallback_only": cfg.force_fallback_only,
        "max_calls_cap": cfg.max_calls_cap,
    }


@router.post("/ai/configs/{config_id}/activate")
async def activate_ai_config(
    config_id: UUID,
    body: ActivateAiConfigRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("ai.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    reason = validate_safe_editorial_text(body.reason, "reason")
    async with session.begin():
        cfg = await session.scalar(
            select(AdminAiConfig).where(AdminAiConfig.id == config_id).with_for_update()
        )
        if cfg is None:
            raise HTTPException(status_code=404, detail="AI config version not found")
        await session.execute(
            update(AdminAiConfig)
            .where(AdminAiConfig.status == "active", AdminAiConfig.id != config_id)
            .values(status="archived", updated_at=now)
        )
        cfg.status = "active"
        cfg.activated_by = admin.user.id
        cfg.activated_at = now
        cfg.review_notes = reason
        cfg.updated_at = now
        record_admin_audit(
            session,
            admin,
            action="admin.ai_config.activated",
            entity_type="admin_ai_config",
            entity_id=cfg.id,
            reason=reason,
            after={
                "version_no": cfg.version_no,
                "force_fallback_only": cfg.force_fallback_only,
                "max_calls_cap": cfg.max_calls_cap,
            },
        )
    invalidate_runtime_overlay_cache()
    return {
        "id": str(cfg.id),
        "version_no": cfg.version_no,
        "status": cfg.status,
        "force_fallback_only": cfg.force_fallback_only,
        "activated_at": now.isoformat(),
    }


# ---------------------------------------------------------------------------
# 5. Journeys Inspector (Read-only operational metadata; NO private transcripts)
# ---------------------------------------------------------------------------


@router.get("/journeys")
async def list_saved_journeys_admin(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("journeys.read"))],
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    async with session.begin():
        rows = (
            await session.scalars(
                select(AtelierSession)
                .where(AtelierSession.preferences["contract"].astext == SAVED_CONTRACT)
                .order_by(AtelierSession.updated_at.desc())
                .limit(limit)
            )
        ).all()
        user_ids = {r.user_id for r in rows if r.user_id is not None}
        users_map: dict[UUID, User] = {}
        if user_ids:
            for u in (await session.scalars(select(User).where(User.id.in_(user_ids)))).all():
                users_map[u.id] = u

        journey_ids = [r.id for r in rows]
        orders_by_journey: dict[UUID, list[dict[str, Any]]] = {}
        if journey_ids:
            order_rows = (
                await session.scalars(
                    select(ServiceOrder).where(ServiceOrder.journey_id.in_(journey_ids))
                )
            ).all()
            for o in order_rows:
                orders_by_journey.setdefault(o.journey_id, []).append(
                    {"id": str(o.id), "status": o.status, "amount_vnd": int(o.amount_vnd)}
                )

    items = []
    for r in rows:
        prefs = r.preferences or {}
        proposal = prefs.get("proposal") or {}
        req = proposal.get("request") or {}
        owner = users_map.get(r.user_id) if r.user_id else None
        items.append(
            {
                "id": str(r.id),
                "title": str(prefs.get("title") or "Saved Journey"),
                "revision": int(prefs.get("revision") or 1),
                "owner_email": owner.email if owner else None,
                "owner_display_name": owner.display_name if owner else None,
                "cluster": req.get("cluster"),
                "origin": req.get("origin"),
                "days": req.get("days"),
                "travelers": req.get("travelers"),
                "manifest_sha256": proposal.get("manifest_sha256"),
                "linked_orders": orders_by_journey.get(r.id, []),
                "updated_at": r.updated_at.isoformat(),
                "expires_at": r.expires_at.isoformat(),
            }
        )
    return {"items": items, "total": len(items)}


# ---------------------------------------------------------------------------
# 6. Service Catalog Versions (Preserves canonical 100,000 VND demo service)
# ---------------------------------------------------------------------------


class CreateServiceVersionRequest(StrictAdminModel):
    sku: str = Field(min_length=3, max_length=60)
    name: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=10, max_length=1500)
    amount_vnd: int = Field(ge=1000, le=1_000_000_000)
    exclusions: str = Field(min_length=10, max_length=1000)
    available: bool = True

    @field_validator("name", "description", "exclusions")
    @classmethod
    def _safe(cls, v: str) -> str:
        return validate_safe_editorial_text(v, "service_catalog")


class ServiceTransitionRequest(StrictAdminModel):
    action: Literal["submit", "approve", "publish", "reject", "archive"]
    review_notes: str | None = Field(default=None, max_length=300)


@router.get("/services")
async def list_service_catalog_versions(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("services.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    async with session.begin():
        rows = (
            await session.scalars(
                select(AdminServiceCatalogVersion).order_by(
                    AdminServiceCatalogVersion.sku.asc(),
                    AdminServiceCatalogVersion.version_no.desc(),
                )
            )
        ).all()
    return {
        "canonical_active_service": {
            "sku": CANONICAL_DEMO_SKU,
            "amount_vnd": CANONICAL_DEMO_AMOUNT_VND,
            "currency": "VND",
            "mode": get_settings().commerce_mode,
            "protected_fee_note": (
                "100,000 VND is the authoritative base planning fee; commercial quotes add "
                "traveler and activity components. Fee changes need separate owner authorization."
            ),
        },
        "items": [
            {
                "id": str(r.id),
                "sku": r.sku,
                "version_no": r.version_no,
                "name": r.name,
                "description": r.description,
                "amount_vnd": int(r.amount_vnd),
                "currency": r.currency,
                "exclusions": r.exclusions,
                "available": r.available,
                "demo_only": r.demo_only,
                "status": r.status,
                "review_notes": r.review_notes,
                "updated_at": r.updated_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.post("/services", status_code=status.HTTP_201_CREATED)
async def create_service_catalog_version(
    body: CreateServiceVersionRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("services.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    sku = body.sku.strip().upper()
    if sku == CANONICAL_DEMO_SKU and body.amount_vnd != CANONICAL_DEMO_AMOUNT_VND:
        raise HTTPException(
            status_code=403,
            detail=(
                "Changing the canonical ADORA-PLANNING-DEMO fee (100,000 VND) requires "
                "explicit Product Owner authorization"
            ),
        )
    async with session.begin():
        max_ver = int(
            await session.scalar(
                select(func.coalesce(func.max(AdminServiceCatalogVersion.version_no), 0)).where(
                    AdminServiceCatalogVersion.sku == sku
                )
            )
            or 0
        )
        row = AdminServiceCatalogVersion(
            sku=sku,
            version_no=max_ver + 1,
            name=body.name,
            description=body.description,
            amount_vnd=body.amount_vnd,
            currency="VND",
            exclusions=body.exclusions,
            available=body.available,
            demo_only=True,
            status="draft",
            author_id=admin.user.id,
        )
        session.add(row)
        await session.flush()
        record_admin_audit(
            session,
            admin,
            action="admin.service_catalog.created",
            entity_type="service_catalog_version",
            entity_id=row.id,
            after={"sku": sku, "version_no": row.version_no, "amount_vnd": row.amount_vnd},
        )
    return {
        "id": str(row.id),
        "sku": row.sku,
        "version_no": row.version_no,
        "status": row.status,
        "amount_vnd": int(row.amount_vnd),
    }


@router.post("/services/{version_id}/transition")
async def transition_service_version(
    version_id: UUID,
    body: ServiceTransitionRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("services.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    allowed: dict[str, tuple[set[str], str]] = {
        "submit": ({"draft", "rejected"}, "in_review"),
        "approve": ({"in_review"}, "approved"),
        "publish": ({"approved"}, "published"),
        "reject": ({"in_review"}, "rejected"),
        "archive": ({"draft", "approved", "published", "rejected"}, "archived"),
    }
    req_from, next_status = allowed[body.action]
    async with session.begin():
        row = await session.scalar(
            select(AdminServiceCatalogVersion)
            .where(AdminServiceCatalogVersion.id == version_id)
            .with_for_update()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Service catalog version not found")
        if row.status not in req_from:
            raise HTTPException(
                status_code=409, detail=f"Cannot {body.action} from status '{row.status}'"
            )
        prev = row.status
        row.status = next_status
        row.reviewer_id = admin.user.id
        if body.review_notes:
            row.review_notes = validate_safe_editorial_text(body.review_notes, "review_notes")
        if next_status == "published":
            row.effective_from = now
        row.updated_at = now
        record_admin_audit(
            session,
            admin,
            action=f"admin.service_catalog.{body.action}",
            entity_type="service_catalog_version",
            entity_id=row.id,
            reason=body.review_notes,
            before={"status": prev},
            after={"status": next_status},
        )
    return {"id": str(row.id), "status": row.status, "updated_at": now.isoformat()}


# ---------------------------------------------------------------------------
# 7. Orders, Simulated Payments & Financial Reconciliation
# ---------------------------------------------------------------------------


class CancelOrderRequest(StrictAdminModel):
    reason: str = Field(min_length=4, max_length=300)


@router.get("/orders")
async def list_orders_admin(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("orders.read"))],
    session: SessionDep,
    order_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    async with session.begin():
        stmt = select(ServiceOrder)
        overdue = and_(
            ServiceOrder.status == "pending_payment",
            ServiceOrder.payment_mode != "simulated",
            ServiceOrder.payment_expires_at <= func.now(),
        )
        if order_status == "expired":
            stmt = stmt.where(overdue)
        elif order_status == "pending_payment":
            stmt = stmt.where(
                ServiceOrder.status == "pending_payment", func.coalesce(overdue, False).is_(False)
            )
        elif order_status in {"cancelled", "paid_demo", "paid", "manual_review"}:
            stmt = stmt.where(ServiceOrder.status == order_status)
        orders = (
            await session.scalars(stmt.order_by(ServiceOrder.created_at.desc()).limit(limit))
        ).all()
        user_ids = {o.user_id for o in orders}
        users_map = (
            {
                u.id: u
                for u in (await session.scalars(select(User).where(User.id.in_(user_ids)))).all()
            }
            if user_ids
            else {}
        )
        order_ids = [o.id for o in orders]
        docs_map: dict[UUID, ServiceOrderJourney] = {}
        if order_ids:
            for d in (
                await session.scalars(
                    select(ServiceOrderJourney).where(ServiceOrderJourney.order_id.in_(order_ids))
                )
            ).all():
                docs_map[d.order_id] = d
        evidence = await transfers_by_order(session, orders)

    return {
        "commerce_notice": ("Đơn dịch vụ ADORA và các đơn lịch sử."),
        "items": [
            {
                "id": str(o.id),
                "user_id": str(o.user_id),
                "customer_email": users_map[o.user_id].email if o.user_id in users_map else None,
                "journey_id": str(o.journey_id),
                "journey_revision": o.journey_revision,
                "service_sku": o.service_sku,
                "amount_vnd": int(o.amount_vnd),
                "payment_mode": o.payment_mode,
                "charge_amount": o.charge_amount,
                "received_amount": o.received_amount,
                "payment_state": payment_state(o, evidence[o.id]),
                "transferred_amount": evidence[o.id].transferred_vnd,
                "refunded_amount": evidence[o.id].refunded_vnd,
                "payment_expires_at": o.payment_expires_at.isoformat()
                if o.payment_expires_at
                else None,
                "payment_reference": o.payment_reference,
                "currency": o.currency,
                "status": o.status,
                "has_travel_dossier": bool(o.id in docs_map and docs_map[o.id].pdf_bytes),
                "dossier_sha256": docs_map[o.id].pdf_sha256 if o.id in docs_map else None,
                "created_at": o.created_at.isoformat(),
                "updated_at": o.updated_at.isoformat(),
            }
            for o in orders
        ],
    }


@router.post("/orders/{order_id}/cancel")
async def cancel_pending_order_admin(
    order_id: UUID,
    body: CancelOrderRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("orders.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    """Permitted lifecycle action ONLY: cancel a pending_payment order with mandatory reason."""
    now = datetime.now(UTC)
    reason = validate_safe_editorial_text(body.reason, "reason")
    async with session.begin():
        order = await session.scalar(
            select(ServiceOrder).where(ServiceOrder.id == order_id).with_for_update()
        )
        if order is None:
            raise HTTPException(status_code=404, detail="Service order not found")
        if order.status != "pending_payment" or order.payment_mode != "simulated":
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Order in status '{order.status}' is immutable and cannot be cancelled "
                    "or edited arbitrarily"
                ),
            )
        order.status = "cancelled"
        order.updated_at = now
        await session.execute(
            update(ServicePaymentAttempt)
            .where(
                ServicePaymentAttempt.order_id == order_id,
                ServicePaymentAttempt.status == "pending",
            )
            .values(status="cancelled", completed_at=now)
        )
        record_admin_audit(
            session,
            admin,
            action="admin.order.cancelled",
            entity_type="service_order",
            entity_id=order_id,
            reason=reason,
            before={"status": "pending_payment"},
            after={"status": "cancelled"},
        )
    return {"order_id": str(order_id), "status": "cancelled", "updated_at": now.isoformat()}


@router.get("/payments")
async def list_payments_and_reconciliation(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("payments.read"))],
    session: SessionDep,
    limit: int = Query(default=60, ge=1, le=200),
) -> dict[str, Any]:
    """Read-only simulated payment attempts, immutable payment events & reconciliation audit."""
    async with session.begin():
        attempts = (
            await session.scalars(
                select(ServicePaymentAttempt)
                .order_by(ServicePaymentAttempt.created_at.desc())
                .limit(limit)
            )
        ).all()
        events = (
            await session.scalars(
                select(ServicePaymentEvent)
                .order_by(ServicePaymentEvent.created_at.desc())
                .limit(limit)
            )
        ).all()
        orders = (
            await session.scalars(
                select(ServiceOrder).where(ServiceOrder.payment_mode == "simulated")
            )
        ).all()
        # Check every success, not only the latest page shown below.
        succeeded = (
            await session.scalars(
                select(ServicePaymentAttempt).where(
                    ServicePaymentAttempt.status == "succeeded_demo"
                )
            )
        ).all()

    orders_by_id = {o.id: o for o in orders}
    succeeded_attempts_by_order: dict[UUID, list[ServicePaymentAttempt]] = {}
    for a in succeeded:
        succeeded_attempts_by_order.setdefault(a.order_id, []).append(a)

    anomalies: list[dict[str, Any]] = []
    for o in orders:
        succ = succeeded_attempts_by_order.get(o.id, [])
        if o.status == "paid_demo" and len(succ) != 1:
            anomalies.append(
                {
                    "order_id": str(o.id),
                    "issue": "paid_order_missing_exact_succeeded_attempt",
                    "succeeded_attempts": len(succ),
                }
            )
        elif o.status == "paid_demo" and succ and int(succ[0].amount_vnd) != int(o.amount_vnd):
            anomalies.append(
                {
                    "order_id": str(o.id),
                    "issue": "amount_mismatch",
                    "order_amount_vnd": int(o.amount_vnd),
                    "attempt_amount_vnd": int(succ[0].amount_vnd),
                }
            )
        elif o.status != "paid_demo" and succ:
            anomalies.append(
                {
                    "order_id": str(o.id),
                    "issue": "non_paid_order_has_succeeded_attempt",
                    "order_status": o.status,
                }
            )

    return {
        "mode_notice": (
            "Isolated Demo Payment Simulation (isolated-demo-payment-v1) "
            "— read-only append-only ledger."
        ),
        "reconciliation": {
            "scope": "simulated_orders_only",
            "orders_checked": len(orders),
            "paid_demo_orders": sum(1 for o in orders if o.status == "paid_demo"),
            "succeeded_demo_attempts": len(succeeded),
            "anomalies_count": len(anomalies),
            "anomalies": anomalies,
            "balanced": len(anomalies) == 0,
        },
        "attempts": [
            {
                "id": str(a.id),
                "order_id": str(a.order_id),
                "order_status": orders_by_id[a.order_id].status
                if a.order_id in orders_by_id
                else None,
                "mode": a.mode,
                "amount_vnd": int(a.amount_vnd),
                "currency": a.currency,
                "outcome": a.outcome,
                "status": a.status,
                "created_at": a.created_at.isoformat(),
                "completed_at": a.completed_at.isoformat() if a.completed_at else None,
            }
            for a in attempts
        ],
        "events": [
            {
                "id": str(e.id),
                "attempt_id": str(e.attempt_id),
                "order_id": str(e.order_id),
                "status": e.status,
                "mode": e.mode,
                "fingerprint": e.fingerprint,
                "created_at": e.created_at.isoformat(),
            }
            for e in events
        ],
    }


# ---------------------------------------------------------------------------
# 8. Travel Dossier Documents (Immutable bytes, permission-gated download)
# ---------------------------------------------------------------------------


@router.get("/documents")
async def list_travel_dossiers(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("documents.read"))],
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    async with session.begin():
        rows = (
            await session.scalars(
                select(ServiceOrderJourney)
                .order_by(ServiceOrderJourney.created_at.desc())
                .limit(limit)
            )
        ).all()
        order_ids = [r.order_id for r in rows]
        orders_map = (
            {
                o.id: o
                for o in (
                    await session.scalars(
                        select(ServiceOrder).where(ServiceOrder.id.in_(order_ids))
                    )
                ).all()
            }
            if order_ids
            else {}
        )
        user_ids = {o.user_id for o in orders_map.values()}
        users_map = (
            {
                u.id: u
                for u in (await session.scalars(select(User).where(User.id.in_(user_ids)))).all()
            }
            if user_ids
            else {}
        )

    return {
        "immutability_notice": (
            "Paid Travel Dossier PDFs are cryptographically hashed and immutable; "
            "authorized downloads are individually audited."
        ),
        "items": [
            {
                "order_id": str(r.order_id),
                "journey_id": str(r.journey_id),
                "journey_revision": r.journey_revision,
                "customer_email": (
                    users_map[orders_map[r.order_id].user_id].email
                    if r.order_id in orders_map and orders_map[r.order_id].user_id in users_map
                    else None
                ),
                "order_status": orders_map[r.order_id].status if r.order_id in orders_map else None,
                "snapshot_sha256": r.snapshot_sha256,
                "pdf_sha256": r.pdf_sha256,
                "pdf_available": r.pdf_bytes is not None,
                "pdf_size_bytes": len(r.pdf_bytes) if r.pdf_bytes else 0,
                "renderer_version": r.renderer_version,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.get("/documents/{order_id}/travel-pack")
async def download_travel_dossier_admin(
    order_id: UUID,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("documents.download"))],
    session: SessionDep,
) -> Response:
    """Permission-gated, audited download of immutable Travel Dossier PDF bytes."""
    async with session.begin():
        doc = await session.get(ServiceOrderJourney, order_id)
        if doc is None or not doc.pdf_bytes:
            raise HTTPException(status_code=404, detail="Generated Travel Dossier not found")
        pdf_bytes = bytes(doc.pdf_bytes)
        pdf_sha = doc.pdf_sha256
        record_admin_audit(
            session,
            admin,
            action="admin.document.travel_pack_downloaded",
            entity_type="travel_dossier",
            entity_id=order_id,
            extra={"pdf_sha256": pdf_sha, "byte_size": len(pdf_bytes)},
        )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="adora-travel-dossier-{order_id}.pdf"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Adora-Document-SHA256": pdf_sha or "",
        },
    )


# ---------------------------------------------------------------------------
# 9. Audit Log Explorer (Strictly Read-Only & Redacted)
# ---------------------------------------------------------------------------


@router.get("/audit")
async def list_audit_logs(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("audit.read"))],
    session: SessionDep,
    action: Annotated[str | None, Query(max_length=120)] = None,
    entity_type: Annotated[str | None, Query(max_length=80)] = None,
    actor_user_id: Annotated[UUID | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=300)] = 100,
) -> dict[str, Any]:
    async with session.begin():
        stmt = select(AuditLog)
        if action:
            stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
        if entity_type:
            stmt = stmt.where(AuditLog.entity_type == entity_type.strip())
        if actor_user_id is not None:
            stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
        if q and q.strip():
            term = f"%{q.strip()}%"
            stmt = stmt.where(AuditLog.action.ilike(term) | AuditLog.entity_type.ilike(term))
        rows = (
            await session.scalars(stmt.order_by(AuditLog.occurred_at.desc()).limit(limit))
        ).all()
        actor_ids = {r.actor_user_id for r in rows if r.actor_user_id is not None}
        actors_map = (
            {
                u.id: u
                for u in (await session.scalars(select(User).where(User.id.in_(actor_ids)))).all()
            }
            if actor_ids
            else {}
        )

    return {
        "immutability_notice": (
            "Audit logs are append-only, redacted, and cannot be modified or deleted."
        ),
        "items": [
            {
                "id": str(r.id),
                "actor_user_id": str(r.actor_user_id) if r.actor_user_id else None,
                "actor_email": (
                    actors_map[r.actor_user_id].email
                    if r.actor_user_id and r.actor_user_id in actors_map
                    else None
                ),
                "action": r.action,
                "entity_type": r.entity_type,
                "entity_id": str(r.entity_id) if r.entity_id else None,
                "metadata": redact_audit_metadata(r.event_metadata),
                "created_at": r.occurred_at.isoformat(),
            }
            for r in rows
        ],
    }


# ---------------------------------------------------------------------------
# 10. System Settings (Allowlisted safe operational settings ONLY)
# ---------------------------------------------------------------------------


class UpdateSettingRequest(StrictAdminModel):
    value_json: dict[str, Any]
    reason: str = Field(min_length=4, max_length=300)


@router.get("/settings")
async def list_system_settings(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("settings.read"))],
    session: SessionDep,
) -> dict[str, Any]:
    settings = get_settings()
    # Deployment settings are read from the running configuration; the seeded rows predate it.
    running: dict[str, dict[str, Any]] = {
        "email.delivery_boundary": {"mode": settings.email_delivery_profile},
        "commerce.demo_boundary": {
            "demo_only": not settings.commercial_payment_enabled,
            "real_payment_gateway_enabled": settings.commercial_payment_enabled,
        },
    }
    async with session.begin():
        rows = (
            await session.scalars(
                select(AdminSystemSetting).order_by(
                    AdminSystemSetting.category.asc(), AdminSystemSetting.setting_key.asc()
                )
            )
        ).all()
    return {
        "items": [
            {
                "setting_key": r.setting_key,
                "category": r.category,
                "editable": r.category == "editable",
                "value_json": {**r.value_json, **running.get(r.setting_key, {})},
                "description": r.description,
                "updated_at": r.updated_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.patch("/settings/{setting_key}")
async def update_system_setting(
    setting_key: str,
    body: UpdateSettingRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("settings.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    """Allowlisted update ONLY for category == 'editable' settings; protected fail closed."""
    now = datetime.now(UTC)
    reason = validate_safe_editorial_text(body.reason, "reason")

    async with session.begin():
        row = await session.get(AdminSystemSetting, setting_key)
        if row is None:
            raise HTTPException(status_code=404, detail="Unknown system setting key")
        if row.category != "editable":
            raise HTTPException(
                status_code=403,
                detail=(
                    f"Setting '{setting_key}' is protected ({row.category}) "
                    "and cannot be modified via Admin UI"
                ),
            )
        # Validate allowlisted value types for known editable keys
        if setting_key == "ai.runtime_kill_switch":
            flag = body.value_json.get("force_fallback_only")
            if not isinstance(flag, bool):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="ai.runtime_kill_switch requires boolean 'force_fallback_only'",
                )
            clean_val: dict[str, Any] = {"force_fallback_only": flag}
        elif setting_key == "cms.require_distinct_reviewer":
            enabled = body.value_json.get("enabled")
            if enabled is not True:
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "Distinct-reviewer enforcement cannot be disabled "
                        "for travel knowledge publishing"
                    ),
                )
            clean_val = {"enabled": True}
        elif setting_key in {"operations.maintenance_banner", "operations.banner_notice"}:
            enabled = bool(body.value_json.get("enabled", False))
            raw_msg = str(body.value_json.get("message_vi") or body.value_json.get("message") or "")
            message = validate_safe_editorial_text(raw_msg, "banner_message")[:240]
            clean_val = {"enabled": enabled, "message_vi": message}
        else:
            clean_val = redact_audit_metadata(body.value_json)

        before = dict(row.value_json or {})
        row.value_json = clean_val
        row.updated_by = admin.user.id
        row.updated_at = now
        record_admin_audit(
            session,
            admin,
            action="admin.setting.updated",
            entity_type="system_setting",
            reason=reason,
            before={"setting_key": setting_key, "value": before},
            after={"setting_key": setting_key, "value": clean_val},
        )

    if setting_key == "ai.runtime_kill_switch":
        invalidate_runtime_overlay_cache()

    return {
        "setting_key": row.setting_key,
        "category": row.category,
        "value_json": row.value_json,
        "updated_at": now.isoformat(),
    }
