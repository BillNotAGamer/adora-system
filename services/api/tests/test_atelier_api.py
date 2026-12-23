"""TEST ONLY — SYNTHETIC DATA. Real PostgreSQL/Redis, fake provider, no live inference."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from geoalchemy2 import WKTElement
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.domain.models import DataSource, Destination, ItineraryRevision, Place, PlaceProvenance
from app.domain.models.atelier import PricingProfile
from app.main import app
from app.modules.atelier.ai_provider import AIError, GeminiProvider, Usage
from app.modules.atelier.router import get_service
from app.modules.atelier.schemas import Extraction, ModelPlan, Preferences, Turn
from app.modules.atelier.service import AtelierService, merge_facts
from tests.catalog_helpers import create_test_user


class FakeProvider:
    def __init__(self, bad: int = 0) -> None:
        self.calls: list[str] = []
        self.bad = bad

    async def request(self, operation: str, payload: dict[str, Any]) -> tuple[BaseModel, Usage]:
        self.calls.append(operation)
        if operation == "extract":
            return Extraction(inferred=Preferences(days=7)), Usage("TEST-FAKE", None, None)
        ids = payload["candidate_ids"]
        count = payload["facts"]["days"]
        stops = [
            {
                "place_id": str(uuid4()) if len(self.calls) <= self.bad else ids[i % len(ids)],
                "day": i + 1,
                "start_minute": 540,
                "end_minute": 600,
            }
            for i in range(count)
        ]
        return ModelPlan.model_validate_json(__import__("json").dumps({"stops": stops})), Usage(
            "TEST-FAKE", 4, 5
        )


async def setup(db: AsyncSession, connection: AsyncConnection, destination: int = 0):
    user, _headers = await create_test_user(db, "traveler")
    place_ids = []
    async with db.begin():
        place_source = DataSource(name="TEST ONLY — SYNTHETIC DATA", source_type="test_only")
        target = Destination(slug="test-only-" + uuid4().hex, name="TEST ONLY — SYNTHETIC DATA")
        db.add_all([place_source, target])
        await db.flush()
        for i in range(3):
            place = Place(
                destination_id=target.id,
                slug=f"test-{i}",
                name="TEST ONLY",
                category="other",
                location=WKTElement(f"POINT({destination + i * 0.001} {destination})", srid=4326),
                attributes={"intensity": 1},
            )
            db.add(place)
            await db.flush()
            place_ids.append(place.id)
            db.add(
                PlaceProvenance(
                    place_id=place.id,
                    source_id=place_source.id,
                    source_external_id=str(i),
                    authenticity_tier="curated_editorial",
                    retrieved_at=datetime.now(UTC),
                    last_verified_at=datetime.now(UTC),
                    refresh_after_days=10,
                )
            )
        db.add(
            PricingProfile(
                destination_id=target.id,
                budget_tier="balanced",
                version=1,
                nightly_room_vnd=100 + destination,
                daily_vehicle_vnd=100,
                daily_food_per_person_vnd=100,
                daily_activity_per_person_vnd=0,
                effective_from=datetime.now(UTC) - timedelta(days=1),
                provenance="TEST ONLY",
                disclaimer_vi="TEST ONLY",
            )
        )
    settings = Settings(environment="test", atelier_project_calls_per_minute=100)
    factory = async_sessionmaker(
        connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
    )
    fake = FakeProvider()
    service = AtelierService(factory, fake, settings)
    facts = Preferences(
        destination_id=target.id,
        days=2,
        travelers=2,
        start_date=datetime.now(UTC).date(),
        budget_vnd=100000,
        tier="balanced",
        pace="balanced",
    )
    return service, fake, user, facts, place_ids


@pytest.mark.parametrize("destination", [0, 20])
@pytest.mark.asyncio
async def test_two_destination_vertical_slice(
    db_session: AsyncSession, database_connection: AsyncConnection, destination: int
) -> None:
    service, fake, user, facts, _ = await setup(db_session, database_connection, destination)
    ip = str(uuid4())
    initial = await service.start(user.id, ip)
    request = Turn(expected_version=0, idempotency_key="generation-one", confirmed=facts)
    response = await service.operate(user.id, initial.session_id, "generate", request, ip)
    assert response.journey and response.journey.cost.destination_id == facts.destination_id
    assert response.journey.validation.valid
    replay = await service.operate(user.id, initial.session_id, "generate", request, ip)
    assert replay == response and fake.calls == ["plan"]
    refined = await service.operate(
        user.id,
        initial.session_id,
        "refine",
        Turn(expected_version=1, idempotency_key="refinement-one", confirmed=Preferences(days=1)),
        ip,
    )
    assert refined.journey and refined.journey.revision_no == 2
    assert refined.journey.cost.total_vnd < response.journey.cost.total_vnd
    resumed = await service.resume(user.id, initial.session_id, ip)
    assert resumed.journey == refined.journey
    async with db_session.begin():
        snapshots = list(
            await db_session.scalars(
                select(ItineraryRevision).where(ItineraryRevision.session_id == initial.session_id)
            )
        )
        assert len(snapshots) == 2


@pytest.mark.parametrize("bad", [1, 2])
@pytest.mark.asyncio
async def test_bounded_repair(
    db_session: AsyncSession, database_connection: AsyncConnection, bad: int
) -> None:
    service, fake, user, facts, _ = await setup(db_session, database_connection)
    fake.bad = bad
    initial = await service.start(user.id, str(user.id))
    request = Turn(expected_version=0, idempotency_key="repair-test", confirmed=facts)
    if bad == 1:
        result = await service.operate(
            user.id, initial.session_id, "generate", request, str(user.id)
        )
        assert result.journey
    else:
        with pytest.raises(HTTPException) as error:
            await service.operate(user.id, initial.session_id, "generate", request, str(user.id))
        assert error.value.detail["code"] == "infeasible_itinerary"
    assert fake.calls == ["plan", "repair"]


@pytest.mark.asyncio
async def test_ownership_stale_missing_and_confirmed_precedence(
    db_session: AsyncSession, database_connection: AsyncConnection
) -> None:
    service, fake, user, facts, _ = await setup(db_session, database_connection)
    ip = str(user.id)
    initial = await service.start(user.id, ip)
    with pytest.raises(HTTPException) as denied:
        await service.resume(uuid4(), initial.session_id, ip)
    assert denied.value.status_code == 404
    turn = await service.operate(
        user.id,
        initial.session_id,
        "turns",
        Turn(
            expected_version=0,
            idempotency_key="turn-one",
            text="TEST ONLY synthetic request",
            confirmed=Preferences(days=2),
        ),
        ip,
    )
    assert turn.confirmed.days == 2 and turn.inferred.days == 7
    assert merge_facts(turn.confirmed, turn.inferred).days == 2
    with pytest.raises(HTTPException) as stale:
        await service.operate(
            user.id,
            initial.session_id,
            "generate",
            Turn(expected_version=0, idempotency_key="stale-one", confirmed=facts),
            ip,
        )
    assert stale.value.status_code == 409
    with pytest.raises(HTTPException) as missing:
        await service.operate(
            user.id,
            initial.session_id,
            "generate",
            Turn(expected_version=1, idempotency_key="missing-one"),
            ip,
        )
    assert missing.value.detail["code"] == "missing_preferences"


@pytest.mark.asyncio
async def test_provider_off_by_default() -> None:
    with pytest.raises(AIError, match="ai_not_configured"):
        await GeminiProvider(Settings(_env_file=None)).request("extract", {})


def test_model_cannot_supply_money_or_arbitrary_fields() -> None:
    with pytest.raises(ValidationError):
        ModelPlan.model_validate({"stops": [], "price": 1})


@pytest.mark.parametrize("destination", [0, 20])
@pytest.mark.asyncio
async def test_http_vertical_slice(
    db_session: AsyncSession,
    database_connection: AsyncConnection,
    api_client: httpx.AsyncClient,
    destination: int,
) -> None:
    service, fake, _user, facts, _ids = await setup(db_session, database_connection, destination)
    _actor, headers = await create_test_user(db_session, "traveler")
    app.dependency_overrides[get_service] = lambda: service
    try:
        denied = await api_client.post("/api/v1/atelier/sessions")
        assert denied.status_code == 401
        created = await api_client.post("/api/v1/atelier/sessions", headers=headers)
        assert created.status_code == 201, created.text
        sid = created.json()["session_id"]
        body = {
            "expected_version": 0,
            "idempotency_key": "http-generation",
            "confirmed": facts.model_dump(mode="json", exclude_none=True),
        }
        generated = await api_client.post(
            f"/api/v1/atelier/sessions/{sid}/generate", headers=headers, json=body
        )
        assert generated.status_code == 200, generated.text
        assert generated.json()["journey"]["cost"]["destination_id"] == str(facts.destination_id)
        replay = await api_client.post(
            f"/api/v1/atelier/sessions/{sid}/generate", headers=headers, json=body
        )
        assert replay.json() == generated.json() and fake.calls == ["plan"]
        refined = await api_client.post(
            f"/api/v1/atelier/sessions/{sid}/refine",
            headers=headers,
            json={
                "expected_version": 1,
                "idempotency_key": "http-refinement",
                "confirmed": {"days": 1},
            },
        )
        assert refined.status_code == 200, refined.text
        assert refined.json()["journey"]["revision_no"] == 2
    finally:
        app.dependency_overrides.pop(get_service, None)


@pytest.mark.asyncio
async def test_inflight_and_failed_replay_are_not_recharged(
    db_session: AsyncSession, database_connection: AsyncConnection
) -> None:
    service, _fake, user, facts, _ = await setup(db_session, database_connection)
    initial = await service.start(user.id, str(user.id))
    entered = asyncio.Event()
    released = asyncio.Event()

    class Waiting(FakeProvider):
        async def request(self, operation, payload):
            entered.set()
            await released.wait()
            return await super().request(operation, payload)

    service.provider = Waiting()
    body = Turn(expected_version=0, idempotency_key="concurrent-a", confirmed=facts)
    running = asyncio.create_task(
        service.operate(user.id, initial.session_id, "generate", body, str(user.id))
    )
    await asyncio.wait_for(entered.wait(), 5)
    try:
        with pytest.raises(HTTPException) as busy:
            await service.operate(
                user.id,
                initial.session_id,
                "generate",
                body.model_copy(update={"idempotency_key": "concurrent-b"}),
                str(user.id),
            )
        assert busy.value.status_code == 409
    finally:
        released.set()
    assert (await running).journey


@pytest.mark.asyncio
async def test_missing_redis_fails_closed(
    db_session: AsyncSession, database_connection: AsyncConnection
) -> None:
    service, fake, user, _facts, _ = await setup(db_session, database_connection)
    service.limiter.settings = Settings(_env_file=None, redis_url="redis://127.0.0.1:1/15")
    with pytest.raises(HTTPException) as error:
        await service.start(user.id, str(user.id))
    assert error.value.status_code == 503 and fake.calls == []
