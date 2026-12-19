"""Counts of work waiting for staff, for an external monitor. Never returns customer data."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import ServiceBankTransfer
from app.domain.models.email_ops import EmailOutboxMessage
from app.infrastructure.database import get_session

WINDOW = timedelta(days=7)

# Requires the origin token like every other route; kept out of the client contract because only
# the monitoring workflow calls it.
router = APIRouter(tags=["system"], include_in_schema=False)


class AttentionResponse(BaseModel):
    window_days: int = WINDOW.days
    transfers_not_confirmed: int
    emails_failed: int


@router.get("/attention", response_model=AttentionResponse)
async def attention(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AttentionResponse:
    since = datetime.now(UTC) - WINDOW
    transfers = await session.scalar(
        select(func.count())
        .select_from(ServiceBankTransfer)
        .where(
            ServiceBankTransfer.disposition != "confirmed",
            ServiceBankTransfer.created_at >= since,
        )
    )
    emails = await session.scalar(
        select(func.count())
        .select_from(EmailOutboxMessage)
        .where(
            EmailOutboxMessage.status.in_(("failed", "uncertain_delivery")),
            EmailOutboxMessage.created_at >= since,
        )
    )
    return AttentionResponse(transfers_not_confirmed=transfers or 0, emails_failed=emails or 0)
