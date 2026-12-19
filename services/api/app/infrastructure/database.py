"""SQLAlchemy async engine, bounded cloud connection pooling, and schema readiness check."""

from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.infrastructure.database_safety import SPATIAL_CONNECT_ARGS

EXPECTED_SCHEMA_REVISION = "0013_commercial_payment"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _build_connect_args(database_url: str) -> dict[str, Any]:
    """Use libpq search_path startup option on local Postgres; avoid Supavisor startup rejection."""
    try:
        parsed = make_url(database_url)
        host = (parsed.host or "").lower()
    except Exception:
        host = ""
    if host in _LOOPBACK_HOSTS:
        return dict(SPATIAL_CONNECT_ARGS)
    return {"connect_timeout": 10}


settings = get_settings()
engine = create_async_engine(
    settings.database_url,
    hide_parameters=True,
    pool_pre_ping=True,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_recycle=settings.db_pool_recycle_seconds,
    pool_timeout=10,
    connect_args=_build_connect_args(settings.database_url),
)
AsyncSessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionFactory() as session:
        yield session


async def check_database() -> None:
    """Verify PostgreSQL connectivity and schema compatibility with EXPECTED_SCHEMA_REVISION."""

    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
        has_version = await connection.scalar(
            text("SELECT to_regclass('public.alembic_version') IS NOT NULL")
        )
        if not has_version:
            raise RuntimeError("Database schema revision table public.alembic_version is missing")
        revisions = [
            str(row[0])
            for row in (
                await connection.execute(text("SELECT version_num FROM public.alembic_version"))
            ).all()
        ]
        if revisions != [EXPECTED_SCHEMA_REVISION]:
            raise RuntimeError(
                f"Incompatible database schema revision {revisions!r}; "
                f"expected [{EXPECTED_SCHEMA_REVISION!r}]"
            )
