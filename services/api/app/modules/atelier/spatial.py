"""PostGIS geodesic measurement adapter; no routing or constant-speed claims."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.domain.models.catalog import Place


async def geodesic_meters(session: AsyncSession, first: UUID, second: UUID) -> float | None:
    destination = aliased(Place)
    result = await session.scalar(
        select(func.ST_Distance(Place.location, destination.location))
        .select_from(Place)
        .join(destination, destination.id == second)
        .where(Place.id == first, Place.status == "active", destination.status == "active")
    )
    return float(result) if result is not None else None
