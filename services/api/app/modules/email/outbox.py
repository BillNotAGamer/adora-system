"""Durable PostgreSQL Transactional Outbox for ADORA V2.1-01 email delivery.

Guarantees:
- Atomic enqueue alongside business events (register, OTP, password recovery, commerce).
- Logical-key deduplication preventing duplicate logical emails on event replay.
- AES-256-GCM encryption at rest for sensitive payloads (OTPs, reset links, recipient address)
  with automatic payload scrubbing once terminal or expired.
- Concurrent multi-worker safety via SELECT ... FOR UPDATE SKIP LOCKED + leases.
- Crash recovery that moves ambiguous external in-flight sends to `uncertain_delivery`
  rather than blindly double-sending.
- Pre-send validity enforcement (never sends expired/superseded OTPs or reset links).
- Durable PostgreSQL live-test quota guard (`BREVO_LIVE_TEST_MAX_MESSAGES=5`) and exact
  recipient allowlist enforcement when `email_delivery_mode == "brevo"`.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import subprocess
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.models.email_ops import (
    EmailLiveQuotaLedger,
    EmailOtpChallenge,
    EmailOutboxEvent,
    EmailOutboxMessage,
)
from app.domain.models.identity import AuthActionToken
from app.domain.models.order_journey import ServiceOrderJourney
from app.domain.models.service_order import ServiceOrder
from app.domain.models.service_payment import ServicePaymentEvent
from app.modules.email.campaign_ledger import (
    HARD_CAMPAIGN_MAX_REQUESTS,
    record_external_campaign_outcome,
    reserve_external_campaign_slot,
)
from app.modules.email.crypto import (
    decrypt_outbox_payload,
    encrypt_outbox_payload,
    hash_email,
    mask_email,
    normalize_email,
    redact_provider_error,
)
from app.modules.email.providers import (
    MAX_TOTAL_ATTACHMENT_BYTES,
    BrevoEmailProvider,
    EmailAttachment,
    EmailProvider,
    LocalSinkEmailProvider,
    ProviderEmailRequest,
    ProviderSendResult,
    compute_attachment_sha256,
)
from app.modules.email.templates import (
    TEMPLATE_VERSION,
    EmailCategory,
    render_email_template,
)

logger = logging.getLogger(__name__)

LIVE_QUOTA_SCOPE_KEY = "brevo_live_test_default"
TERMINAL_SCRUB_STATUSES = frozenset({"provider_accepted", "delivered", "expired", "cancelled"})


def _build_provider(settings: Settings) -> EmailProvider | None:
    if settings.email_delivery_mode == "disabled":
        return None
    if settings.email_delivery_mode == "brevo":
        return BrevoEmailProvider(settings)
    return LocalSinkEmailProvider(settings)


async def enqueue_outbox_message(
    session: AsyncSession,
    settings: Settings,
    *,
    logical_key: str,
    category: EmailCategory,
    recipient_email: str,
    recipient_name: str,
    template_variables: dict[str, Any],
    attachment_refs: list[dict[str, Any]] | None = None,
    expires_at: datetime | None = None,
    user_id: UUID | None = None,
    order_id: UUID | None = None,
    otp_challenge_id: UUID | None = None,
    action_token_id: UUID | None = None,
    sink_metadata: dict[str, Any] | None = None,
) -> EmailOutboxMessage:
    """Atomically enqueue a transactional email within the caller's active DB transaction.

    Idempotent by `logical_key`: if a message with the exact logical_key already exists,
    returns the existing row without creating a duplicate logical message.
    """
    existing = await session.scalar(
        select(EmailOutboxMessage).where(EmailOutboxMessage.logical_key == logical_key)
    )
    if existing is not None:
        return existing

    rendered = render_email_template(
        category,
        {"recipient_name": recipient_name, **template_variables},
    )
    now = datetime.now(UTC)
    norm_email = normalize_email(recipient_email)
    payload_obj = {
        "recipient_email": norm_email,
        "recipient_name": recipient_name[:120],
        "template_variables": template_variables,
        "sink_metadata": sink_metadata or {},
    }
    encrypted = encrypt_outbox_payload(settings, payload_obj, aad=logical_key)
    msg_id = uuid4()
    corr_id = uuid4()
    clean_attachments = list(attachment_refs or [])

    stmt = (
        pg_insert(EmailOutboxMessage)
        .values(
            id=msg_id,
            logical_key=logical_key[:160],
            category=category,
            template_code=rendered.template_code,
            template_version=TEMPLATE_VERSION,
            recipient_email_masked=mask_email(norm_email),
            recipient_email_hash=hash_email(norm_email),
            recipient_name=recipient_name[:120],
            subject=rendered.subject[:240],
            encrypted_payload=encrypted,
            payload_key_id="v1",
            attachment_refs=clean_attachments,
            status="pending",
            attempt_count=0,
            max_attempts=settings.email_max_retries,
            next_attempt_at=now,
            expires_at=expires_at,
            correlation_id=corr_id,
            user_id=user_id,
            order_id=order_id,
            otp_challenge_id=otp_challenge_id,
            action_token_id=action_token_id,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing(index_elements=["logical_key"])
        .returning(EmailOutboxMessage.id)
    )
    inserted_id = await session.scalar(stmt)
    if inserted_id is None:
        row = await session.scalar(
            select(EmailOutboxMessage).where(EmailOutboxMessage.logical_key == logical_key)
        )
        assert row is not None
        return row

    session.add(
        EmailOutboxEvent(
            message_id=inserted_id,
            event_type="enqueued",
            status_after="pending",
            attempt_no=0,
            detail_redacted=f"Enqueued {category} ({TEMPLATE_VERSION})",
            actor_user_id=user_id,
            created_at=now,
        )
    )
    await session.flush()
    row = await session.get(EmailOutboxMessage, inserted_id)
    assert row is not None
    return row


async def _check_pre_send_validity(
    session: AsyncSession, msg: EmailOutboxMessage, now: datetime
) -> tuple[str | None, str | None]:
    """Return (terminal_status, reason_code) if message must NOT be sent."""
    if msg.expires_at is not None and msg.expires_at <= now:
        return "expired", "message_expired_before_send"

    if msg.otp_challenge_id is not None:
        otp = await session.get(EmailOtpChallenge, msg.otp_challenge_id)
        if otp is None:
            return "cancelled", "otp_challenge_missing"
        if otp.consumed_at is not None:
            return "cancelled", "otp_already_consumed"
        if otp.superseded_at is not None:
            return "cancelled", "otp_superseded"
        if otp.expires_at <= now:
            return "expired", "otp_expired_before_send"

    if msg.action_token_id is not None:
        tok = await session.get(AuthActionToken, msg.action_token_id)
        if tok is None:
            return "cancelled", "action_token_missing"
        if tok.consumed_at is not None:
            return "cancelled", "action_token_already_consumed"
        if tok.revoked_at is not None:
            return "cancelled", "action_token_revoked"
        if tok.expires_at <= now:
            return "expired", "action_token_expired_before_send"

    return None, None


class _AttachmentUnavailableRetryableError(Exception):
    pass


class _AttachmentPermanentError(Exception):
    pass


async def _resolve_attachments(
    session: AsyncSession,
    msg: EmailOutboxMessage,
) -> tuple[EmailAttachment, ...]:
    """Resolve immutable document references without storing duplicate PDF binaries in outbox."""
    refs = list(msg.attachment_refs or [])
    if not refs:
        return ()
    if msg.order_id is None or msg.user_id is None:
        raise _AttachmentPermanentError("Order or owner reference missing for document attachment")

    order = await session.scalar(
        select(ServiceOrder).where(
            ServiceOrder.id == msg.order_id,
            ServiceOrder.user_id == msg.user_id,
        )
    )
    if order is None:
        raise _AttachmentPermanentError("Order ownership validation failed for document attachment")
    if order.status != "paid_demo":
        raise _AttachmentPermanentError(
            f"Order status '{order.status}' is not eligible for fulfillment attachments"
        )

    event = await session.scalar(
        select(ServicePaymentEvent).where(
            ServicePaymentEvent.order_id == order.id,
            ServicePaymentEvent.status == "succeeded_demo",
        )
    )
    if event is None:
        raise _AttachmentPermanentError(
            "Paid demo payment event missing for fulfillment attachment"
        )

    attachments: list[EmailAttachment] = []
    total_size = 0

    for ref in refs:
        kind = str(ref.get("kind") or "")
        if kind == "travel_dossier":
            from app.modules.demo_planning.schemas import ReferenceResult
            from app.modules.service_commerce.travel_pack import (
                RENDERER,
                _render_lock,
                pack_html,
                render_pdf,
                snapshot_hash,
            )

            snap = await session.get(ServiceOrderJourney, order.id)
            if snap is None:
                continue  # Order without composed journey snapshot; attach receipt only
            if snapshot_hash(snap.snapshot) != snap.snapshot_sha256:
                raise _AttachmentPermanentError("Purchased journey snapshot SHA-256 mismatch")
            if snap.pdf_bytes is None:
                # Render once and persist immutably; never overwrite an already issued PDF.
                try:
                    result_obj = ReferenceResult.model_validate(snap.snapshot)
                    doc_html = pack_html(result_obj, event.snapshot)
                    async with _render_lock:
                        pdf_bytes = await asyncio.to_thread(render_pdf, doc_html, str(event.id))
                    snap.pdf_bytes = pdf_bytes
                    snap.pdf_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
                    snap.renderer_version = RENDERER
                    await session.flush()
                except (ValueError, OSError, subprocess.SubprocessError) as exc:
                    raise _AttachmentUnavailableRetryableError(
                        f"Travel Dossier renderer temporarily unavailable: {exc}"
                    ) from exc
            pdf_raw = snap.pdf_bytes
            actual_sha = compute_attachment_sha256(pdf_raw)
            if not pdf_raw.startswith(b"%PDF-") or actual_sha != snap.pdf_sha256:
                raise _AttachmentPermanentError("Immutable Travel Dossier PDF integrity mismatch")
            total_size += len(pdf_raw)
            attachments.append(
                EmailAttachment(
                    filename=f"ADORA-Travel-Pack-DEMO-{order.id.hex[:8]}.pdf",
                    mime_type="application/pdf",
                    content_bytes=pdf_raw,
                    sha256=actual_sha,
                    document_kind="travel_dossier",
                )
            )
        elif kind == "demo_receipt":
            from app.modules.service_commerce.simulation import receipt_pdf

            pdf_raw = receipt_pdf(event.snapshot)
            if not pdf_raw.startswith(b"%PDF-"):
                raise _AttachmentPermanentError("Demo receipt PDF header invalid")
            actual_sha = compute_attachment_sha256(pdf_raw)
            total_size += len(pdf_raw)
            attachments.append(
                EmailAttachment(
                    filename=f"adora-demo-receipt-{order.id.hex[:8]}.pdf",
                    mime_type="application/pdf",
                    content_bytes=pdf_raw,
                    sha256=actual_sha,
                    document_kind="demo_receipt",
                )
            )
        elif kind == "demo_voucher":
            # Forward-compatible contract reserved for ADORA V2.1-03 Ticketing Engine
            continue
        else:
            raise _AttachmentPermanentError(f"Unsupported attachment reference kind: {kind}")

    if total_size > MAX_TOTAL_ATTACHMENT_BYTES:
        raise _AttachmentPermanentError(
            f"Combined attachment size ({total_size} bytes) exceeds provider ceiling"
        )
    return tuple(attachments)


async def _enforce_and_reserve_live_brevo_guard(
    session: AsyncSession,
    settings: Settings,
    *,
    msg: EmailOutboxMessage,
    recipient_email: str,
    now: datetime,
) -> tuple[str | None, str | None, str | None]:
    """Enforce controlled live Brevo authorization, campaign window, recipient, and atomic quota.

    Returns (terminal_status, error_code, error_redacted) if blocked, or (None, None, None)
    if reservation succeeded and live transmission is authorized.
    """
    if not settings.brevo_live_test_enabled:
        return (
            "failed",
            "brevo_live_test_disabled",
            "Live Brevo delivery blocked because BREVO_LIVE_TEST_ENABLED=false",
        )
    allowed_recipient = normalize_email(settings.brevo_test_recipient or "")
    if not allowed_recipient:
        return (
            "failed",
            "brevo_test_recipient_unconfigured",
            "Live Brevo delivery blocked because BREVO_TEST_RECIPIENT is not configured",
        )
    recipient_norm = normalize_email(recipient_email)
    if recipient_norm != allowed_recipient:
        return (
            "cancelled",
            "live_recipient_not_authorized",
            "Blocked live send to non-allowlisted recipient (never reroutes other accounts)",
        )
    recipient_digest = hash_email(recipient_norm)

    # Atomic PostgreSQL quota ledger row lock across concurrent workers & restarts
    ledger = await session.scalar(
        select(EmailLiveQuotaLedger)
        .where(EmailLiveQuotaLedger.scope_key == LIVE_QUOTA_SCOPE_KEY)
        .with_for_update()
    )
    if ledger is None:
        exp_dt: datetime | None = None
        if settings.brevo_live_campaign_expires_at:
            exp_dt = datetime.fromisoformat(settings.brevo_live_campaign_expires_at)
        ledger = EmailLiveQuotaLedger(
            scope_key=LIVE_QUOTA_SCOPE_KEY,
            live_requests_used=0,
            max_requests=min(HARD_CAMPAIGN_MAX_REQUESTS, settings.brevo_live_test_max_messages),
            live_enabled_since=now - timedelta(seconds=1),
            campaign_id=settings.brevo_live_campaign_id,
            authorized_recipient_hash=recipient_digest,
            authorized_at=now - timedelta(seconds=1),
            expires_at=exp_dt,
            updated_at=now,
        )
        session.add(ledger)
        await session.flush()

    if ledger.closed_at is not None:
        return (
            "cancelled",
            "campaign_closed",
            "Controlled live verification campaign is closed; further Brevo sends are blocked",
        )

    if ledger.expires_at is not None and ledger.expires_at <= now:
        return (
            "cancelled",
            "campaign_expired",
            "Controlled live verification campaign has expired",
        )

    if (
        settings.brevo_live_campaign_id
        and ledger.campaign_id
        and ledger.campaign_id != settings.brevo_live_campaign_id
    ):
        return (
            "failed",
            "campaign_id_mismatch",
            "Configured campaign_id does not match database live quota ledger",
        )

    if (
        ledger.authorized_recipient_hash is not None
        and ledger.authorized_recipient_hash != recipient_digest
    ):
        return (
            "cancelled",
            "live_recipient_not_authorized",
            "Recipient does not match authorized campaign recipient hash",
        )

    if ledger.live_enabled_since is not None and msg.created_at < ledger.live_enabled_since:
        return (
            "cancelled",
            "historical_message_blocked_in_live_mode",
            "Blocked historical pre-activation outbox message from being flushed to live Brevo",
        )

    effective_max = min(
        HARD_CAMPAIGN_MAX_REQUESTS,
        ledger.max_requests,
        settings.brevo_live_test_max_messages,
    )
    if ledger.live_requests_used >= effective_max:
        return (
            "failed",
            "brevo_live_quota_exhausted",
            f"Live Brevo test allowance exhausted ({ledger.live_requests_used}/{effective_max})",
        )

    # Cross-runtime authoritative external campaign ledger prevents a second DB from getting
    # another independent 8-request allowance.
    if settings.brevo_live_campaign_ledger_file is not None:
        campaign_ref = settings.brevo_live_campaign_id or ledger.campaign_id or LIVE_QUOTA_SCOPE_KEY
        ok, ext_code, ext_msg = reserve_external_campaign_slot(
            settings.brevo_live_campaign_ledger_file,
            campaign_id=campaign_ref,
            recipient_hash=recipient_digest,
            message_id=str(msg.id),
            logical_key=msg.logical_key,
            category=msg.category,
            effective_max=effective_max,
            now=now,
        )
        if not ok:
            status_on_block = (
                "cancelled"
                if ext_code
                in {"campaign_closed", "campaign_expired", "live_recipient_not_authorized"}
                else "failed"
            )
            return status_on_block, ext_code, ext_msg

    ledger.live_requests_used += 1
    ledger.last_message_id = msg.id
    ledger.updated_at = now
    await session.flush()
    return None, None, None


async def recover_expired_leases(
    session: AsyncSession,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> int:
    """Recover crashed worker leases.

    In live Brevo mode, an expired lease after transmission started is marked
    `uncertain_delivery` to prevent blind automatic duplicate sends.
    """
    ts = now or datetime.now(UTC)
    stale_rows = (
        await session.scalars(
            select(EmailOutboxMessage)
            .where(
                EmailOutboxMessage.status == "processing",
                EmailOutboxMessage.lease_expires_at.is_not(None),
                EmailOutboxMessage.lease_expires_at <= ts,
            )
            .with_for_update(skip_locked=True)
        )
    ).all()
    recovered = 0
    for row in stale_rows:
        if settings.email_delivery_mode == "brevo" or row.provider_name == "brevo":
            row.status = "uncertain_delivery"
            row.last_error_code = "worker_lease_expired_uncertain"
            row.last_error_redacted = (
                "Worker lease expired during external send; reconcile before retrying"
            )
            event_type = "lease_recovered_uncertain"
        else:
            row.status = "retry_scheduled"
            row.next_attempt_at = ts
            row.last_error_code = "worker_lease_expired_requeued"
            row.last_error_redacted = "Worker lease expired in local_sink mode; rescheduled"
            event_type = "lease_recovered_requeued"
        row.lease_owner = None
        row.lease_expires_at = None
        row.updated_at = ts
        session.add(
            EmailOutboxEvent(
                message_id=row.id,
                event_type=event_type,
                status_after=row.status,
                attempt_no=row.attempt_count,
                error_code=row.last_error_code,
                detail_redacted=row.last_error_redacted,
                created_at=ts,
            )
        )
        recovered += 1
    return recovered


async def claim_due_outbox_messages(
    session: AsyncSession,
    settings: Settings,
    *,
    worker_id: str,
    limit: int = 10,
) -> list[UUID]:
    """Atomically claim due outbox rows using FOR UPDATE SKIP LOCKED + lease."""
    now = datetime.now(UTC)
    await recover_expired_leases(session, settings, now=now)
    lease_until = now + timedelta(seconds=settings.email_worker_lease_seconds)

    rows = (
        await session.scalars(
            select(EmailOutboxMessage)
            .where(
                EmailOutboxMessage.status.in_(("pending", "retry_scheduled")),
                EmailOutboxMessage.next_attempt_at <= now,
            )
            .order_by(EmailOutboxMessage.next_attempt_at.asc(), EmailOutboxMessage.created_at.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()

    claimed_ids: list[UUID] = []
    for row in rows:
        row.status = "processing"
        row.lease_owner = worker_id[:80]
        row.lease_expires_at = lease_until
        row.updated_at = now
        session.add(
            EmailOutboxEvent(
                message_id=row.id,
                event_type="claimed",
                status_after="processing",
                attempt_no=row.attempt_count + 1,
                detail_redacted=f"Claimed by worker {worker_id[:40]}",
                created_at=now,
            )
        )
        claimed_ids.append(row.id)
    await session.flush()
    return claimed_ids


async def process_claimed_outbox_message(
    session: AsyncSession,
    settings: Settings,
    *,
    message_id: UUID,
    worker_id: str,
    provider_override: EmailProvider | None = None,
) -> str:
    """Process one claimed outbox message in two clean phases (prepare -> send -> finalize)."""
    now = datetime.now(UTC)
    provider = provider_override or _build_provider(settings)

    # Phase 1: Validate claim, pre-send validity, decrypt payload, resolve attachments, live guard
    provider_req: ProviderEmailRequest | None = None
    attempt_no = 0

    async with session.begin():
        msg = await session.scalar(
            select(EmailOutboxMessage).where(EmailOutboxMessage.id == message_id).with_for_update()
        )
        if msg is None or msg.status != "processing" or msg.lease_owner != worker_id[:80]:
            return "skipped"

        term_status, term_code = await _check_pre_send_validity(session, msg, now)
        if term_status is not None:
            msg.status = term_status
            msg.encrypted_payload = None
            msg.lease_owner = None
            msg.lease_expires_at = None
            msg.last_error_code = term_code
            msg.last_error_redacted = f"Skipped sending: {term_code}"
            msg.updated_at = now
            session.add(
                EmailOutboxEvent(
                    message_id=msg.id,
                    event_type="skipped_pre_send",
                    status_after=term_status,
                    attempt_no=msg.attempt_count,
                    error_code=term_code,
                    detail_redacted=msg.last_error_redacted,
                    created_at=now,
                )
            )
            return term_status

        if provider is None:
            msg.status = "cancelled"
            msg.encrypted_payload = None
            msg.lease_owner = None
            msg.lease_expires_at = None
            msg.last_error_code = "email_delivery_disabled"
            msg.last_error_redacted = "Email delivery is disabled in current runtime configuration"
            msg.updated_at = now
            session.add(
                EmailOutboxEvent(
                    message_id=msg.id,
                    event_type="delivery_disabled",
                    status_after="cancelled",
                    attempt_no=msg.attempt_count,
                    error_code=msg.last_error_code,
                    detail_redacted=msg.last_error_redacted,
                    created_at=now,
                )
            )
            return "cancelled"

        if not msg.encrypted_payload:
            msg.status = "failed"
            msg.failed_at = now
            msg.lease_owner = None
            msg.lease_expires_at = None
            msg.last_error_code = "payload_missing_or_scrubbed"
            msg.last_error_redacted = "Encrypted delivery payload is unavailable"
            msg.updated_at = now
            session.add(
                EmailOutboxEvent(
                    message_id=msg.id,
                    event_type="payload_unavailable",
                    status_after="failed",
                    attempt_no=msg.attempt_count,
                    error_code=msg.last_error_code,
                    detail_redacted=msg.last_error_redacted,
                    created_at=now,
                )
            )
            return "failed"

        try:
            decrypted = decrypt_outbox_payload(settings, msg.encrypted_payload, aad=msg.logical_key)
        except ValueError as exc:
            msg.status = "failed"
            msg.failed_at = now
            msg.lease_owner = None
            msg.lease_expires_at = None
            msg.last_error_code = "payload_decryption_failed"
            msg.last_error_redacted = redact_provider_error(str(exc))
            msg.updated_at = now
            session.add(
                EmailOutboxEvent(
                    message_id=msg.id,
                    event_type="decryption_failed",
                    status_after="failed",
                    attempt_no=msg.attempt_count,
                    error_code=msg.last_error_code,
                    detail_redacted=msg.last_error_redacted,
                    created_at=now,
                )
            )
            return "failed"

        recipient_email = str(decrypted["recipient_email"])
        recipient_name = str(decrypted["recipient_name"])
        template_vars = dict(decrypted.get("template_variables") or {})
        sink_meta = dict(decrypted.get("sink_metadata") or {})

        # Enforce controlled live Brevo guard ALWAYS when provider is Brevo (even with mock HTTP)
        if provider.provider_name == "brevo":
            blk_status, blk_code, blk_msg = await _enforce_and_reserve_live_brevo_guard(
                session, settings, msg=msg, recipient_email=recipient_email, now=now
            )
            if blk_status is not None:
                msg.status = blk_status
                if blk_status in TERMINAL_SCRUB_STATUSES:
                    msg.encrypted_payload = None
                if blk_status == "failed":
                    msg.failed_at = now
                msg.lease_owner = None
                msg.lease_expires_at = None
                msg.provider_name = provider.provider_name
                msg.last_error_code = blk_code
                msg.last_error_redacted = blk_msg
                msg.updated_at = now
                session.add(
                    EmailOutboxEvent(
                        message_id=msg.id,
                        event_type="live_guard_blocked",
                        status_after=blk_status,
                        attempt_no=msg.attempt_count,
                        provider_name=provider.provider_name,
                        error_code=blk_code,
                        detail_redacted=blk_msg,
                        created_at=now,
                    )
                )
                return blk_status

        try:
            attachments = await _resolve_attachments(session, msg)
        except _AttachmentUnavailableRetryableError as exc:
            msg.attempt_count += 1
            msg.lease_owner = None
            msg.lease_expires_at = None
            msg.last_error_code = "document_renderer_unavailable"
            msg.last_error_redacted = redact_provider_error(str(exc))
            if msg.attempt_count >= msg.max_attempts:
                msg.status = "failed"
                msg.failed_at = now
            else:
                backoff_s = min(600, 30 * (2 ** (msg.attempt_count - 1)))
                msg.status = "retry_scheduled"
                msg.next_attempt_at = now + timedelta(seconds=backoff_s)
            msg.updated_at = now
            session.add(
                EmailOutboxEvent(
                    message_id=msg.id,
                    event_type="attachment_retry_scheduled",
                    status_after=msg.status,
                    attempt_no=msg.attempt_count,
                    error_code=msg.last_error_code,
                    detail_redacted=msg.last_error_redacted,
                    created_at=now,
                )
            )
            return str(msg.status)
        except _AttachmentPermanentError as exc:
            msg.attempt_count += 1
            msg.status = "failed"
            msg.failed_at = now
            msg.lease_owner = None
            msg.lease_expires_at = None
            msg.last_error_code = "attachment_integrity_failed"
            msg.last_error_redacted = redact_provider_error(str(exc))
            msg.updated_at = now
            session.add(
                EmailOutboxEvent(
                    message_id=msg.id,
                    event_type="attachment_failed",
                    status_after="failed",
                    attempt_no=msg.attempt_count,
                    error_code=msg.last_error_code,
                    detail_redacted=msg.last_error_redacted,
                    created_at=now,
                )
            )
            return "failed"

        rendered = render_email_template(
            cast(EmailCategory, msg.category),
            {"recipient_name": recipient_name, **template_vars},
        )
        msg.attempt_count += 1
        attempt_no = msg.attempt_count
        msg.provider_name = provider.provider_name
        msg.updated_at = now
        provider_req = ProviderEmailRequest(
            message_id=msg.id,
            logical_key=msg.logical_key,
            correlation_id=msg.correlation_id,
            category=msg.category,
            template_code=rendered.template_code,
            template_version=rendered.template_version,
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            subject=rendered.subject,
            html_content=rendered.html_content,
            text_content=rendered.text_content,
            attachments=attachments,
            sink_metadata=sink_meta,
        )

    # Phase 2: Perform external/local provider I/O OUTSIDE any PostgreSQL transaction lock!
    assert provider_req is not None
    send_result: ProviderSendResult = await provider.send(provider_req)

    # Phase 3: Finalize status, record audit event, scrub sensitive payload when terminal
    fin_now = datetime.now(UTC)
    if provider.provider_name == "brevo" and settings.brevo_live_campaign_ledger_file is not None:
        record_external_campaign_outcome(
            settings.brevo_live_campaign_ledger_file,
            message_id=str(message_id),
            outcome=send_result.outcome,
            http_status=send_result.http_status,
            provider_message_id=send_result.provider_message_id,
            error_code=send_result.error_code,
            now=fin_now,
        )
    async with session.begin():
        msg = await session.scalar(
            select(EmailOutboxMessage).where(EmailOutboxMessage.id == message_id).with_for_update()
        )
        if msg is None:
            return "missing"

        msg.provider_name = send_result.provider_name
        msg.provider_status_code = send_result.http_status
        msg.lease_owner = None
        msg.lease_expires_at = None
        msg.updated_at = fin_now

        if send_result.outcome == "provider_accepted":
            msg.status = "provider_accepted"
            msg.provider_message_id = send_result.provider_message_id
            msg.accepted_at = fin_now
            msg.last_error_code = None
            msg.last_error_redacted = None
            # Scrub encrypted sensitive payload at rest once accepted by provider
            msg.encrypted_payload = None
            event_type = "provider_accepted"
            detail = f"Accepted by {send_result.provider_name}"
        elif send_result.outcome == "uncertain_delivery":
            msg.status = "uncertain_delivery"
            msg.last_error_code = send_result.error_code
            msg.last_error_redacted = send_result.error_redacted
            event_type = "uncertain_delivery"
            detail = send_result.error_redacted or "Uncertain delivery outcome"
        elif send_result.outcome == "retryable_failure" and msg.attempt_count < msg.max_attempts:
            backoff_s = min(600, 30 * (2 ** max(0, msg.attempt_count - 1)))
            msg.status = "retry_scheduled"
            msg.next_attempt_at = fin_now + timedelta(seconds=backoff_s)
            msg.last_error_code = send_result.error_code
            msg.last_error_redacted = send_result.error_redacted
            event_type = "retry_scheduled"
            detail = f"Scheduled retry in {backoff_s}s: {send_result.error_code}"
        else:
            msg.status = "failed"
            msg.failed_at = fin_now
            msg.last_error_code = send_result.error_code
            msg.last_error_redacted = send_result.error_redacted
            event_type = "delivery_failed"
            detail = send_result.error_redacted or "Permanent delivery failure"

        session.add(
            EmailOutboxEvent(
                message_id=msg.id,
                event_type=event_type,
                status_after=msg.status,
                attempt_no=attempt_no,
                provider_name=send_result.provider_name,
                provider_message_id=send_result.provider_message_id,
                http_status=send_result.http_status,
                error_code=send_result.error_code,
                detail_redacted=detail[:300],
                created_at=fin_now,
            )
        )
        return str(msg.status)


async def run_outbox_batch_once(
    session: AsyncSession,
    settings: Settings,
    *,
    worker_id: str = "worker-inline",
    limit: int = 10,
    provider_override: EmailProvider | None = None,
) -> dict[str, int]:
    """Claim and process one batch of due outbox messages."""
    async with session.begin():
        claimed = await claim_due_outbox_messages(
            session, settings, worker_id=worker_id, limit=limit
        )
    summary: dict[str, int] = {"claimed": len(claimed)}
    for msg_id in claimed:
        outcome = await process_claimed_outbox_message(
            session,
            settings,
            message_id=msg_id,
            worker_id=worker_id,
            provider_override=provider_override,
        )
        summary[outcome] = summary.get(outcome, 0) + 1
    return summary


async def maybe_dispatch_inline_local_sink(session: AsyncSession, settings: Settings) -> None:
    """In local_sink mode with inline dispatch enabled, immediately drain queued messages.

    Never performs external network I/O inline during HTTP requests (Brevo mode ALWAYS runs
    through the dedicated outbox worker process).
    """
    if (
        settings.email_delivery_mode == "local_sink"
        and settings.email_inline_dispatch_in_local_sink
        and settings.email_sink_dir is not None
    ):
        try:
            await run_outbox_batch_once(session, settings, worker_id="local-sink-inline", limit=5)
        except Exception:
            logger.exception("Inline local_sink outbox drain failed; message remains queued")
