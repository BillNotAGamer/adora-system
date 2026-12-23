"""Complete the email-verification step for accounts that a test registered itself."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import update

from app.domain.models.identity import User
from app.infrastructure.database import get_session
from app.main import app


async def mark_email_verified(*emails: str) -> None:
    provider = app.dependency_overrides.get(get_session, get_session)
    async for session in provider():
        async with session.begin():
            await session.execute(
                update(User)
                .where(User.email.in_(emails))
                .values(email_verified_at=datetime.now(UTC))
            )
