"""ADORA Email Operations Studio API (/api/v1/admin/email/*).

Strictly least-privilege & privacy-safe:
- Never exposes API keys, encryption keys, OTPs, password-reset tokens, full recipient emails,
  or private message contents.
- Never provides arbitrary-recipient sending or bulk-sending endpoints.
- Distinguishes `provider_accepted` (HTTP 201 + messageId) from independently evidenced `delivered`.
- All retry & reconciliation mutations require `email.retry` / `email.manage` (super_admin and
  operations_manager only) and write immutable audit logs.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.models.email_ops import (
    EmailLiveQuotaLedger,
    EmailOtpChallenge,
    EmailOutboxEvent,
    EmailOutboxMessage,
)
from app.domain.models.identity import AuthActionToken
from app.infrastructure.database import get_session
from app.modules.admin.dependencies import (
    AdminPrincipal,
    record_admin_audit,
    require_admin_permission,
)
from app.modules.admin.permissions import validate_safe_editorial_text
from app.modules.email.crypto import mask_email
from app.modules.email.outbox import LIVE_QUOTA_SCOPE_KEY
from app.modules.email.templates import (
    ALL_EMAIL_CATEGORIES,
    TEMPLATE_VERSION,
    EmailCategory,
    render_synthetic_preview,
)

router = APIRouter(prefix="/admin/email", tags=["admin-email-operations"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


class StrictEmailOpsModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RetryEmailRequest(StrictEmailOpsModel):
    reason: str = Field(min_length=4, max_length=300)
    confirm_uncertain_reconciliation: bool = False

    @field_validator("reason")
    @classmethod
    def _safe_reason(cls, v: str) -> str:
        return validate_safe_editorial_text(v, "reason")


class ReconcileEmailRequest(StrictEmailOpsModel):
    resolution: Literal["mark_cancelled", "mark_failed", "mark_provider_accepted"]
    reason: str = Field(min_length=4, max_length=300)
    provider_message_id: str | None = Field(default=None, max_length=240)

    @field_validator("reason")
    @classmethod
    def _safe_reason(cls, v: str) -> str:
        return validate_safe_editorial_text(v, "reason")


def _serialize_message(row: EmailOutboxMessage) -> dict[str, Any]:
    safe_subject = (
        "ADORA — Mã xác minh địa chỉ email của bạn"
        if row.category == "account_verification_otp"
        else row.subject
    )
    return {
        "id": str(row.id),
        "logical_key": row.logical_key,
        "category": row.category,
        "template_code": row.template_code,
        "template_version": row.template_version,
        "recipient_email_masked": row.recipient_email_masked,
        "recipient_name": row.recipient_name,
        "subject": safe_subject,
        "status": row.status,
        "attempt_count": int(row.attempt_count),
        "max_attempts": int(row.max_attempts),
        "provider_name": row.provider_name,
        "provider_message_id": row.provider_message_id,
        "provider_status_code": row.provider_status_code,
        "last_error_code": row.last_error_code,
        "last_error_redacted": row.last_error_redacted,
        "attachment_count": len(row.attachment_refs or []),
        "attachment_kinds": [
            str(a.get("kind") or "attachment") for a in (row.attachment_refs or [])
        ],
        "payload_scrubbed": row.encrypted_payload is None,
        "correlation_id": str(row.correlation_id),
        "user_id": str(row.user_id) if row.user_id else None,
        "order_id": str(row.order_id) if row.order_id else None,
        "created_at": row.created_at.isoformat(),
        "next_attempt_at": row.next_attempt_at.isoformat(),
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "accepted_at": row.accepted_at.isoformat() if row.accepted_at else None,
        "delivered_at": row.delivered_at.isoformat() if row.delivered_at else None,
        "failed_at": row.failed_at.isoformat() if row.failed_at else None,
        "updated_at": row.updated_at.isoformat(),
    }


@router.get("/overview")
async def get_email_operations_overview(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("email.read"))],
    session: SessionDep,
) -> dict[str, Any]:
    settings = get_settings()
    async with session.begin():
        status_rows = (
            await session.execute(
                select(EmailOutboxMessage.status, func.count(EmailOutboxMessage.id)).group_by(
                    EmailOutboxMessage.status
                )
            )
        ).all()
        category_rows = (
            await session.execute(
                select(EmailOutboxMessage.category, func.count(EmailOutboxMessage.id)).group_by(
                    EmailOutboxMessage.category
                )
            )
        ).all()
        ledger = await session.get(EmailLiveQuotaLedger, LIVE_QUOTA_SCOPE_KEY)

    status_counts = {str(s): int(c) for s, c in status_rows}
    category_counts = {str(cat): int(c) for cat, c in category_rows}
    total_messages = sum(status_counts.values())

    delivery_profile = (
        "operational"
        if settings.email_delivery_mode == "brevo" and settings.email_operational_enabled
        else (
            "controlled_live_test"
            if settings.email_delivery_mode == "brevo" and settings.brevo_live_test_enabled
            else settings.email_delivery_mode
        )
    )

    return {
        "configuration": {
            "email_provider": settings.email_provider,
            "email_delivery_mode": settings.email_delivery_mode,
            "email_delivery_profile": delivery_profile,
            "email_operational_enabled": bool(settings.email_operational_enabled),
            "email_operational_since": settings.email_operational_since,
            "brevo_live_test_enabled": bool(settings.brevo_live_test_enabled),
            "brevo_live_test_max_messages": int(settings.brevo_live_test_max_messages),
            "brevo_api_key_configured": bool(
                settings.brevo_api_key and settings.brevo_api_key.get_secret_value().strip()
            ),
            "sender_name": settings.email_from_name,
            "sender_address_masked": mask_email(settings.email_from_address),
            "test_recipient_masked": (
                mask_email(settings.brevo_test_recipient) if settings.brevo_test_recipient else None
            ),
            "otp_length": int(settings.email_otp_length),
            "otp_expiry_seconds": int(settings.email_otp_expiry_seconds),
            "otp_resend_cooldown_seconds": int(settings.email_otp_resend_cooldown_seconds),
            "otp_max_attempts": int(settings.email_otp_max_attempts),
            "template_version": TEMPLATE_VERSION,
        },
        "live_quota": {
            "scope_key": LIVE_QUOTA_SCOPE_KEY,
            "campaign_id": ledger.campaign_id if ledger else settings.brevo_live_campaign_id,
            "live_requests_used": int(ledger.live_requests_used) if ledger else 0,
            "max_requests": int(
                min(8, ledger.max_requests, settings.brevo_live_test_max_messages)
                if ledger
                else min(8, settings.brevo_live_test_max_messages)
            ),
            "remaining_requests": max(
                0,
                int(
                    min(8, ledger.max_requests, settings.brevo_live_test_max_messages)
                    if ledger
                    else min(8, settings.brevo_live_test_max_messages)
                )
                - (int(ledger.live_requests_used) if ledger else 0),
            ),
            "live_enabled_since": (
                ledger.live_enabled_since.isoformat()
                if ledger and ledger.live_enabled_since
                else None
            ),
            "authorized_at": (
                ledger.authorized_at.isoformat() if ledger and ledger.authorized_at else None
            ),
            "expires_at": (ledger.expires_at.isoformat() if ledger and ledger.expires_at else None),
            "closed_at": ledger.closed_at.isoformat() if ledger and ledger.closed_at else None,
        },
        "queue_summary": {
            "total": total_messages,
            "pending": status_counts.get("pending", 0),
            "processing": status_counts.get("processing", 0),
            "retry_scheduled": status_counts.get("retry_scheduled", 0),
            "provider_accepted": status_counts.get("provider_accepted", 0),
            "delivered": status_counts.get("delivered", 0),
            "failed": status_counts.get("failed", 0),
            "uncertain_delivery": status_counts.get("uncertain_delivery", 0),
            "expired": status_counts.get("expired", 0),
            "cancelled": status_counts.get("cancelled", 0),
        },
        "category_counts": category_counts,
        "delivery_semantics_notice": (
            "Trạng thái provider_accepted (HTTP 201 + messageId) phản ánh nhà cung cấp đã tiếp "
            "nhận yêu cầu gửi, KHÔNG đồng nghĩa xác nhận thư đã vào hộp thư đến. Trong môi "
            "trường cục bộ chưa bật webhook xác thực công khai, trạng thái delivered chỉ ghi nhận "
            "khi có bằng chứng xác nhận độc lập."
        ),
    }


@router.get("/messages")
async def list_email_outbox_messages(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("email.read"))],
    session: SessionDep,
    category: Annotated[str | None, Query(max_length=48)] = None,
    status_filter: Annotated[str | None, Query(alias="status", max_length=32)] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict[str, Any]:
    async with session.begin():
        stmt = select(EmailOutboxMessage)
        if category and category.strip():
            stmt = stmt.where(EmailOutboxMessage.category == category.strip())
        if status_filter and status_filter.strip():
            stmt = stmt.where(EmailOutboxMessage.status == status_filter.strip())
        if q and q.strip():
            term = f"%{q.strip()}%"
            stmt = stmt.where(
                EmailOutboxMessage.logical_key.ilike(term)
                | EmailOutboxMessage.recipient_email_masked.ilike(term)
                | EmailOutboxMessage.provider_message_id.ilike(term)
            )
        rows = (
            await session.scalars(
                stmt.order_by(EmailOutboxMessage.created_at.desc(), EmailOutboxMessage.id).limit(
                    limit
                )
            )
        ).all()
    return {
        "privacy_notice": (
            "Địa chỉ người nhận được che một phần; OTP, liên kết đặt lại mật khẩu và nội dung "
            "nhạy cảm không bao giờ hiển thị qua giao diện quản trị."
        ),
        "items": [_serialize_message(r) for r in rows],
        "count": len(rows),
    }


@router.get("/messages/{message_id}")
async def read_email_outbox_message_detail(
    message_id: UUID,
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("email.read"))],
    session: SessionDep,
) -> dict[str, Any]:
    async with session.begin():
        msg = await session.get(EmailOutboxMessage, message_id)
        if msg is None:
            raise HTTPException(status_code=404, detail="Outbox message not found")
        events = (
            await session.scalars(
                select(EmailOutboxEvent)
                .where(EmailOutboxEvent.message_id == message_id)
                .order_by(EmailOutboxEvent.created_at.asc())
            )
        ).all()
    return {
        "message": _serialize_message(msg),
        "events": [
            {
                "id": str(ev.id),
                "event_type": ev.event_type,
                "status_after": ev.status_after,
                "attempt_no": int(ev.attempt_no),
                "provider_name": ev.provider_name,
                "provider_message_id": ev.provider_message_id,
                "http_status": ev.http_status,
                "error_code": ev.error_code,
                "detail_redacted": ev.detail_redacted,
                "actor_user_id": str(ev.actor_user_id) if ev.actor_user_id else None,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in events
        ],
    }


@router.post("/messages/{message_id}/retry")
async def retry_email_outbox_message(
    message_id: UUID,
    body: RetryEmailRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("email.retry"))],
    session: SessionDep,
) -> dict[str, Any]:
    """Authorized manual retry for failed or explicitly reconciled uncertain messages."""
    now = datetime.now(UTC)
    async with session.begin():
        msg = await session.scalar(
            select(EmailOutboxMessage).where(EmailOutboxMessage.id == message_id).with_for_update()
        )
        if msg is None:
            raise HTTPException(status_code=404, detail="Outbox message not found")

        if msg.status in {"provider_accepted", "delivered", "expired", "cancelled", "processing"}:
            raise HTTPException(
                status_code=409,
                detail=f"Message in status '{msg.status}' cannot be retried",
            )
        if msg.status == "uncertain_delivery" and not body.confirm_uncertain_reconciliation:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Message has uncertain_delivery outcome; verify provider logs and set "
                    "confirm_uncertain_reconciliation=true before retrying"
                ),
            )
        if not msg.encrypted_payload:
            raise HTTPException(
                status_code=409,
                detail="Message payload was scrubbed and cannot be retried",
            )
        if msg.expires_at is not None and msg.expires_at <= now:
            raise HTTPException(
                status_code=409,
                detail="Expired transactional message cannot be retried",
            )
        if msg.otp_challenge_id is not None:
            otp = await session.get(EmailOtpChallenge, msg.otp_challenge_id)
            if otp is None or otp.consumed_at or otp.superseded_at or otp.expires_at <= now:
                raise HTTPException(
                    status_code=409,
                    detail="Superseded, consumed, or expired OTP challenge cannot be retried",
                )
        if msg.action_token_id is not None:
            tok = await session.get(AuthActionToken, msg.action_token_id)
            if tok is None or tok.consumed_at or tok.revoked_at or tok.expires_at <= now:
                raise HTTPException(
                    status_code=409,
                    detail="Revoked, consumed, or expired recovery link cannot be retried",
                )

        prev_status = msg.status
        msg.status = "pending"
        msg.next_attempt_at = now
        msg.max_attempts = min(10, max(int(msg.max_attempts), int(msg.attempt_count) + 1))
        msg.lease_owner = None
        msg.lease_expires_at = None
        msg.updated_at = now
        session.add(
            EmailOutboxEvent(
                message_id=msg.id,
                event_type="manual_retry_requested",
                status_after="pending",
                attempt_no=msg.attempt_count,
                detail_redacted=f"Manual retry authorized: {body.reason[:200]}",
                actor_user_id=admin.user.id,
                created_at=now,
            )
        )
        record_admin_audit(
            session,
            admin,
            action="admin.email.retry_requested",
            entity_type="email_outbox_message",
            entity_id=msg.id,
            reason=body.reason,
            before={"status": prev_status, "attempt_count": msg.attempt_count},
            after={"status": "pending", "max_attempts": msg.max_attempts},
        )
        result = _serialize_message(msg)
    return result


@router.post("/messages/{message_id}/reconcile")
async def reconcile_email_outbox_message(
    message_id: UUID,
    body: ReconcileEmailRequest,
    admin: Annotated[AdminPrincipal, Depends(require_admin_permission("email.manage"))],
    session: SessionDep,
) -> dict[str, Any]:
    """Resolve an uncertain_delivery or failed message after operator verification."""
    now = datetime.now(UTC)
    async with session.begin():
        msg = await session.scalar(
            select(EmailOutboxMessage).where(EmailOutboxMessage.id == message_id).with_for_update()
        )
        if msg is None:
            raise HTTPException(status_code=404, detail="Outbox message not found")
        if msg.status not in {"uncertain_delivery", "failed", "retry_scheduled", "pending"}:
            raise HTTPException(
                status_code=409,
                detail=f"Message in status '{msg.status}' cannot be manually reconciled",
            )
        prev_status = msg.status
        if body.resolution == "mark_cancelled":
            msg.status = "cancelled"
            msg.encrypted_payload = None
        elif body.resolution == "mark_failed":
            msg.status = "failed"
            msg.failed_at = now
        else:
            if not body.provider_message_id or not body.provider_message_id.strip():
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="provider_message_id is required for mark_provider_accepted",
                )
            msg.status = "provider_accepted"
            msg.provider_message_id = body.provider_message_id.strip()[:240]
            msg.accepted_at = now
            msg.encrypted_payload = None

        msg.lease_owner = None
        msg.lease_expires_at = None
        msg.updated_at = now
        session.add(
            EmailOutboxEvent(
                message_id=msg.id,
                event_type=f"manual_reconcile:{body.resolution}",
                status_after=msg.status,
                attempt_no=msg.attempt_count,
                provider_message_id=msg.provider_message_id,
                detail_redacted=f"Reconciled by staff: {body.reason[:200]}",
                actor_user_id=admin.user.id,
                created_at=now,
            )
        )
        record_admin_audit(
            session,
            admin,
            action="admin.email.reconciled",
            entity_type="email_outbox_message",
            entity_id=msg.id,
            reason=body.reason,
            before={"status": prev_status},
            after={"status": msg.status, "provider_message_id": msg.provider_message_id},
        )
        result = _serialize_message(msg)
    return result


@router.get("/templates")
async def list_email_templates(
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("email.read"))],
) -> dict[str, Any]:
    labels: dict[EmailCategory, tuple[str, str]] = {
        "account_verification_otp": (
            "Xác minh tài khoản (OTP 6 chữ số)",
            "Gửi mã OTP 6 chữ số có hiệu lực 10 phút khi đăng ký hoặc yêu cầu gửi lại.",
        ),
        "welcome_verified": (
            "Chào mừng thành viên ADORA",
            "Gửi một lần sau khi khách hàng xác minh địa chỉ email thành công.",
        ),
        "password_reset": (
            "Khôi phục mật khẩu",
            "Gửi liên kết đặt lại mật khẩu một lần từ nguồn ứng dụng tin cậy.",
        ),
        "password_changed": (
            "Thông báo bảo mật: Đổi mật khẩu",
            "Cảnh báo khách hàng ngay khi mật khẩu thay đổi và các phiên cũ bị thu hồi.",
        ),
        "order_confirmation": (
            "Xác nhận đơn dịch vụ mô phỏng",
            "Thông báo khởi tạo đơn dịch vụ lập kế hoạch ADORA (100.000 VND mô phỏng).",
        ),
        "payment_fulfillment": (
            "Xác nhận thanh toán mô phỏng & Bàn giao tài liệu",
            "Đính kèm Hồ sơ Travel Dossier bất biến và biên nhận giao dịch mô phỏng (PDF).",
        ),
        "order_cancellation": (
            "Xác nhận hủy đơn dịch vụ mô phỏng",
            "Thông báo khi đơn hàng mô phỏng bị hủy trước khi thanh toán.",
        ),
    }
    return {
        "template_version": TEMPLATE_VERSION,
        "editable_in_admin": False,
        "items": [
            {
                "category": cat,
                "template_code": cat,
                "template_version": TEMPLATE_VERSION,
                "title_vi": labels[cat][0],
                "description_vi": labels[cat][1],
            }
            for cat in ALL_EMAIL_CATEGORIES
        ],
    }


@router.get("/templates/{category}/preview")
async def preview_email_template(
    category: EmailCategory,
    _admin: Annotated[AdminPrincipal, Depends(require_admin_permission("email.read"))],
) -> dict[str, Any]:
    rendered = render_synthetic_preview(category)
    return {
        "synthetic_only": True,
        "category": rendered.category,
        "template_code": rendered.template_code,
        "template_version": rendered.template_version,
        "subject": rendered.subject,
        "html_content": rendered.html_content,
        "text_content": rendered.text_content,
    }
