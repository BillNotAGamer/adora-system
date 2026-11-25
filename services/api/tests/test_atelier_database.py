"""TEST ONLY — SYNTHETIC DATA. Runs only on attested disposable PostGIS."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from geoalchemy2 import WKTElement
from sqlalchemy import delete, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import (
    AtelierMessage,
    AtelierSession,
    Destination,
    ItineraryRevision,
    Place,
    PricingProfile,
)
from app.modules.atelier.spatial import geodesic_meters


async def guest(db: AsyncSession) -> AtelierSession:
    row = AtelierSession(
        guest_token_hash=uuid4().hex + uuid4().hex, expires_at=datetime.now(UTC) + timedelta(days=1)
    )
    db.add(row)
    await db.flush()
    return row


@pytest.mark.asyncio
async def test_guest_owner_and_message_uniqueness(db_session: AsyncSession) -> None:
    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            db_session.add(AtelierSession(expires_at=datetime.now(UTC) + timedelta(days=1)))
            await db_session.flush()
    session = await guest(db_session)
    db_session.add(
        AtelierMessage(
            session_id=session.id,
            seq_no=1,
            role="user",
            content="TEST ONLY",
            provenance="user_input",
            request_key="one",
        )
    )
    await db_session.flush()
    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            db_session.add(
                AtelierMessage(
                    session_id=session.id,
                    seq_no=1,
                    role="user",
                    content="TEST ONLY",
                    provenance="user_input",
                )
            )
            await db_session.flush()


@pytest.mark.asyncio
async def test_revision_is_append_only(db_session: AsyncSession) -> None:
    session = await guest(db_session)
    revision = ItineraryRevision(
        session_id=session.id,
        revision_no=1,
        trigger_kind="initial",
        snapshot={"label": "TEST ONLY"},
    )
    db_session.add(revision)
    await db_session.flush()
    for statement in (
        update(ItineraryRevision).where(ItineraryRevision.id == revision.id).values(snapshot={}),
        delete(ItineraryRevision).where(ItineraryRevision.id == revision.id),
    ):
        with pytest.raises(DBAPIError):
            async with db_session.begin_nested():
                await db_session.execute(statement)


@pytest.mark.asyncio
async def test_revision_owner_binding_rejects_dangling_owner(db_session: AsyncSession) -> None:
    session = await guest(db_session)
    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            db_session.add(
                ItineraryRevision(
                    session_id=session.id,
                    itinerary_id=uuid4(),
                    owner_user_id=uuid4(),
                    revision_no=1,
                    trigger_kind="initial",
                    snapshot={},
                )
            )
            await db_session.flush()


@pytest.mark.asyncio
async def test_two_synthetic_destinations_geography_and_pricing_versions(
    db_session: AsyncSession,
) -> None:
    distances: list[float] = []
    for offset, rate in ((0, 101), (20, 303)):
        destination = Destination(
            slug=f"test-only-{uuid4().hex}", name="TEST ONLY — SYNTHETIC DATA"
        )
        db_session.add(destination)
        await db_session.flush()
        places = [
            Place(
                destination_id=destination.id,
                slug=f"test-only-{index}",
                name="TEST ONLY — SYNTHETIC DATA",
                category="other",
                location=WKTElement(f"POINT({offset + index * 0.01} {offset})", srid=4326),
            )
            for index in range(2)
        ]
        db_session.add_all(places)
        profile = PricingProfile(
            destination_id=destination.id,
            budget_tier="lean",
            version=1,
            nightly_room_vnd=rate,
            daily_vehicle_vnd=rate,
            daily_food_per_person_vnd=rate,
            daily_activity_per_person_vnd=rate,
            effective_from=datetime.now(UTC),
            provenance="TEST ONLY — SYNTHETIC DATA",
            disclaimer_vi="TEST ONLY — NOT COMMERCIAL",
        )
        db_session.add(profile)
        await db_session.flush()
        distance = await geodesic_meters(db_session, places[0].id, places[1].id)
        assert distance is not None and 1000 < distance < 1200
        distances.append(distance)
        with pytest.raises(DBAPIError):
            async with db_session.begin_nested():
                await db_session.execute(
                    update(PricingProfile)
                    .where(PricingProfile.id == profile.id)
                    .values(nightly_room_vnd=rate + 1)
                )
        with pytest.raises(IntegrityError):
            async with db_session.begin_nested():
                db_session.add(
                    PricingProfile(
                        destination_id=destination.id,
                        budget_tier="lean",
                        version=1,
                        effective_from=datetime.now(UTC),
                        provenance="TEST ONLY",
                        disclaimer_vi="TEST ONLY",
                    )
                )
                await db_session.flush()
    assert distances[0] > distances[1]  # Different latitude; no city-specific constant.


@pytest.mark.asyncio
async def test_request_idempotency_key_is_unique_per_session(db_session: AsyncSession) -> None:
    session = await guest(db_session)
    for sequence in (1, 2):
        try:
            async with db_session.begin_nested():
                db_session.add(
                    AtelierMessage(
                        session_id=session.id,
                        seq_no=sequence,
                        role="user",
                        content="TEST ONLY",
                        provenance="user_input",
                        request_key="same-request",
                    )
                )
                await db_session.flush()
        except IntegrityError:
            assert sequence == 2
        else:
            assert sequence == 1
