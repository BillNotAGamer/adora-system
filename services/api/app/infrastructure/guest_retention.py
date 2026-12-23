"""Bounded removal of expired guest planning data, as the retention notice promises visitors."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from app.domain.models import ServiceOrderJourney
from app.domain.models.atelier import AtelierSession, ItineraryRevision
from app.domain.models.discovery_survey import DiscoverySurvey

logger = logging.getLogger("adora.guest_retention")

GRACE = timedelta(days=1)
BATCH_LIMIT = 200
INTERVAL_SECONDS = 6 * 60 * 60
START_DELAY_SECONDS = 120


def _expired_surveys(cutoff: datetime) -> tuple[ColumnElement[bool], ...]:
    return (
        DiscoverySurvey.user_id.is_(None),
        DiscoverySurvey.saved_journey_id.is_(None),
        DiscoverySurvey.expires_at < cutoff,
    )


def _expired_conversations(cutoff: datetime) -> tuple[ColumnElement[bool], ...]:
    """Guest conversations nothing durable depends on: no owner, order, revision or live survey."""
    survey = aliased(DiscoverySurvey)
    return (
        AtelierSession.user_id.is_(None),
        AtelierSession.active_itinerary_id.is_(None),
        AtelierSession.expires_at < cutoff,
        ~select(ServiceOrderJourney.order_id)
        .where(ServiceOrderJourney.journey_id == AtelierSession.id)
        .exists(),
        ~select(ItineraryRevision.id)
        .where(ItineraryRevision.session_id == AtelierSession.id)
        .exists(),
        ~select(survey.id)
        .where(
            survey.composed_conversation_id == AtelierSession.id,
            survey.user_id.is_not(None) | (survey.expires_at >= cutoff),
        )
        .exists(),
    )


async def count_expired(session: AsyncSession, *, now: datetime | None = None) -> dict[str, int]:
    cutoff = (now or datetime.now(UTC)) - GRACE
    return {
        "surveys": int(
            await session.scalar(
                select(func.count())
                .select_from(DiscoverySurvey)
                .where(*_expired_surveys(cutoff))
            )
            or 0
        ),
        "conversations": int(
            await session.scalar(
                select(func.count())
                .select_from(AtelierSession)
                .where(*_expired_conversations(cutoff))
            )
            or 0
        ),
    }


async def purge_expired(
    session: AsyncSession, *, now: datetime | None = None, limit: int = BATCH_LIMIT
) -> dict[str, int]:
    """Delete one bounded batch. Rows another transaction is using are left for the next run."""
    cutoff = (now or datetime.now(UTC)) - GRACE
    async with session.begin():
        surveys = (
            await session.scalars(
                select(DiscoverySurvey.id)
                .where(*_expired_surveys(cutoff))
                .order_by(DiscoverySurvey.expires_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        ).all()
        if surveys:
            await session.execute(delete(DiscoverySurvey).where(DiscoverySurvey.id.in_(surveys)))
        conversations = (
            await session.scalars(
                select(AtelierSession.id)
                .where(*_expired_conversations(cutoff))
                .order_by(AtelierSession.expires_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        ).all()
        if conversations:
            # Messages follow through ON DELETE CASCADE.
            await session.execute(
                delete(AtelierSession).where(AtelierSession.id.in_(conversations))
            )
    return {"surveys": len(surveys), "conversations": len(conversations)}


async def run_retention_loop(
    sessions: async_sessionmaker[AsyncSession], stop_event: asyncio.Event
) -> None:
    """Purge while the instance happens to be awake; no separate scheduler is needed."""
    delay = START_DELAY_SECONDS
    while not stop_event.is_set():
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop_event.wait(), timeout=delay)
        if stop_event.is_set():
            return
        delay = INTERVAL_SECONDS
        try:
            async with sessions() as session:
                removed = await purge_expired(session)
            if any(removed.values()):
                logger.info("Expired guest data removed", extra=removed)
            if max(removed.values()) >= BATCH_LIMIT:
                delay = START_DELAY_SECONDS
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Guest retention run failed: %s", type(exc).__name__)
