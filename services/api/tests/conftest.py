"""PostgreSQL/Redis integration fixtures that never reset existing data."""

from __future__ import annotations

import asyncio
import os
import platform
from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.core.config import get_settings
from app.infrastructure.database import engine, get_session
from app.infrastructure.database_safety import attest_disposable, validate_local_target
from app.main import app

# The whole suite calls from one address and the counters outlive a run, so the per-address
# ceilings must not depend on how often the suite ran today. Tests of a ceiling set their own.
os.environ.setdefault("ADORA_AUTH_IP_RATE_LIMIT", "1000")
os.environ.setdefault("ADORA_IDENTITY_EMAIL_DAILY_PER_IP", "5000")
get_settings.cache_clear()


@pytest.fixture(autouse=True)
def protect_direct_integration_sessions(request: pytest.FixtureRequest) -> None:
    """Cover legacy tests which instantiate their own sessions outside db_session."""
    modules = {
        "test_identity_integration",
        "test_geospatial_seed",
        "test_catalog_integration",
        "test_partner_catalog",
        "test_atelier_database",
    }
    if request.path.stem not in modules:
        return
    if not os.getenv("ADORA_DISPOSABLE_TOKEN"):
        pytest.skip("Disposable PostgreSQL/PostGIS attestation unavailable")
    url = get_settings().database_url
    validate_local_target(url)
    verifier = create_engine(url, connect_args={"connect_timeout": 3})
    try:
        with verifier.connect() as connection:
            attest_disposable(connection)
    finally:
        verifier.dispose()


def pytest_asyncio_loop_factories(config: object, item: object):  # type: ignore[no-untyped-def]
    del config, item
    if platform.system() == "Windows":
        return {"selector": asyncio.SelectorEventLoop}
    return {"default": asyncio.new_event_loop}


@pytest_asyncio.fixture
async def database_connection() -> AsyncIterator[AsyncConnection]:
    validate_local_target(get_settings().database_url)
    if not os.getenv("ADORA_DISPOSABLE_TOKEN"):
        pytest.skip("Requires an explicitly attested disposable PE-01 PostgreSQL/PostGIS database")
    async with engine.connect() as connection:
        await connection.run_sync(attest_disposable)
        await connection.rollback()
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()


@pytest_asyncio.fixture
async def db_session(database_connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(
        bind=database_connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    ) as session:
        yield session


@pytest_asyncio.fixture
async def api_client(database_connection: AsyncConnection) -> AsyncIterator[httpx.AsyncClient]:
    async def override_session() -> AsyncIterator[AsyncSession]:
        async with AsyncSession(
            bind=database_connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        ) as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)
