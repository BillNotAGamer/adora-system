"""Sealed verification tickets that let one browser follow its own registration.

The ticket is opaque to the client and is issued with the same shape whether or not the address
belongs to a pending account, so following it never reveals who already has an ADORA account.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.models.email_ops import EmailOtpChallenge, EmailOutboxMessage
from app.modules.email.crypto import decrypt_outbox_payload, encrypt_outbox_payload

TICKET_HEADER = "X-Adora-Verification-Ticket"
TICKET_MAX_LENGTH = 4096
_TICKET_AAD = "identity:verification-ticket:v1"
_TICKET_MAX_AGE = timedelta(hours=24)
# The outbox worker normally hands a message to the provider within seconds.
_DECOY_QUEUE_SECONDS = 6
_STALLED_QUEUE_SECONDS = 90

DeliveryState = Literal["queued", "accepted", "failed", "expired", "verified"]


@dataclass(frozen=True)
class VerificationTicket:
    """`password_hash` is what this browser submitted; it applies only with a correct OTP."""

    challenge_id: UUID
    account_id: UUID
    issued_at: datetime
    password_hash: str = ""
    display_name: str = ""


@dataclass(frozen=True)
class VerificationProgress:
    state: DeliveryState
    resend_after_seconds: int
    expires_in_seconds: int


def verification_delivery_ready(settings: Settings) -> bool:
    """Deployed environments must reach real inboxes; local ones may use the sink."""
    if settings.environment in {"staging", "production"}:
        return settings.email_delivery_profile == "operational"
    return True


def seal_ticket(settings: Settings, ticket: VerificationTicket) -> str:
    return encrypt_outbox_payload(
        settings,
        {
            "c": str(ticket.challenge_id),
            "a": str(ticket.account_id),
            "t": ticket.issued_at.isoformat(),
            "p": ticket.password_hash,
            "n": ticket.display_name,
        },
        aad=_TICKET_AAD,
    )


def open_ticket(settings: Settings, raw: str | None) -> VerificationTicket | None:
    if not raw or len(raw) > TICKET_MAX_LENGTH:
        return None
    try:
        data = decrypt_outbox_payload(settings, raw, aad=_TICKET_AAD)
        ticket = VerificationTicket(
            challenge_id=UUID(data["c"]),
            account_id=UUID(data["a"]),
            issued_at=datetime.fromisoformat(data["t"]),
            password_hash=str(data["p"]),
            display_name=str(data["n"]),
        )
    except (KeyError, TypeError, ValueError):
        return None
    if datetime.now(UTC) - ticket.issued_at > _TICKET_MAX_AGE:
        return None
    return ticket


def next_ticket(
    settings: Settings,
    challenge: EmailOtpChallenge | None,
    previous: VerificationTicket | None,
) -> VerificationTicket:
    """Follow the latest challenge, keeping what this browser submitted at registration."""
    now = datetime.now(UTC)
    if challenge is not None:
        base = previous or VerificationTicket(uuid4(), challenge.user_id, now)
        return replace(base, challenge_id=challenge.id, issued_at=challenge.created_at)
    cooldown = settings.email_otp_resend_cooldown_seconds
    if previous is not None and (now - previous.issued_at).total_seconds() < cooldown:
        return previous
    base = previous or VerificationTicket(uuid4(), uuid4(), now)
    return replace(base, challenge_id=uuid4(), issued_at=now)


async def verification_progress(
    session: AsyncSession, settings: Settings, ticket: VerificationTicket
) -> VerificationProgress:
    now = datetime.now(UTC)
    async with session.begin():
        challenge = await session.get(EmailOtpChallenge, ticket.challenge_id)
        delivery = (
            await session.scalar(
                select(EmailOutboxMessage.status).where(
                    EmailOutboxMessage.otp_challenge_id == challenge.id
                )
            )
            if challenge is not None
            else None
        )
    issued_at = challenge.created_at if challenge is not None else ticket.issued_at
    age = (now - issued_at).total_seconds()
    expires_in = max(0, int(settings.email_otp_expiry_seconds - age))
    state: DeliveryState
    if challenge is not None and challenge.consumed_at is not None:
        state = "verified"
    elif expires_in == 0 or (challenge is not None and challenge.superseded_at is not None):
        state = "expired"
    elif challenge is None:
        state = "queued" if age < _DECOY_QUEUE_SECONDS else "accepted"
    elif delivery in {"provider_accepted", "delivered"}:
        state = "accepted"
    elif delivery in {"pending", "processing"} and age < _STALLED_QUEUE_SECONDS:
        state = "queued"
    else:
        state = "failed"
    return VerificationProgress(
        state=state,
        resend_after_seconds=max(0, int(settings.email_otp_resend_cooldown_seconds - age + 1)),
        expires_in_seconds=expires_in,
    )
