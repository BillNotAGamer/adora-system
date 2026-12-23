"""F-02, F-10, F-25: a guest's survey and draft become the account's, once, and stay readable."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import AtelierSession, DiscoverySurvey
from app.modules.demo_planning import journeys
from tests.catalog_helpers import create_test_user
from tests.test_v2_1_04_editorial_and_journey import _bootstrap_confirmed_survey, _has_disposable_db

pytestmark = pytest.mark.skipif(
    not _has_disposable_db(), reason="Requires attested disposable PE-01 database"
)

CONVERSATIONS = "/api/v1/concierge/conversations"
SAVE = {"title": "Synthetic saved trip", "confirm_save": True}


async def guest_trip(client: httpx.AsyncClient) -> tuple[str, str, dict[str, str], dict[str, str]]:
    """A confirmed guest survey: survey id, conversation id, and the proof header of each."""
    survey, survey_proof, bundle = await _bootstrap_confirmed_survey(
        client,
        cluster_id="cluster:dalat",
        origin="SGN",
        duration_kind="multi_day",
        days=3,
        budget_vnd=12_000_000,
        pick_count=3,
    )
    composed = bundle["composed"]
    proof = {"X-Adora-Concierge-Guest": composed["composition"]["conversation_guest_token"]}
    return survey["id"], composed["conversation_id"], survey_proof, proof


async def owner_of(session: AsyncSession, model: Any, identifier: str) -> UUID | None:
    async with session.begin():
        return await session.scalar(select(model.user_id).where(model.id == UUID(identifier)))


@pytest.mark.parametrize("attach_first", [True, False])
async def test_signing_in_claims_the_survey_and_the_draft_together(
    api_client: httpx.AsyncClient, db_session: AsyncSession, attach_first: bool
) -> None:
    survey_id, conversation_id, _, proof = await guest_trip(api_client)
    user, account = await create_test_user(db_session, "traveler")
    headers = {**account, **proof}
    if attach_first:
        for _ in range(2):  # a repeated click changes nothing
            attached = await api_client.post(
                f"{CONVERSATIONS}/{conversation_id}/attach",
                headers=headers,
                json={"confirm_attach": True},
            )
            assert attached.status_code == 200, attached.text
            assert attached.json()["owner_scope"] == "authenticated"
    saved = await api_client.post(
        f"{CONVERSATIONS}/{conversation_id}/save-journey", headers=headers, json=SAVE
    )
    assert saved.status_code == 201, saved.text
    assert await owner_of(db_session, AtelierSession, conversation_id) == user.id
    assert await owner_of(db_session, DiscoverySurvey, survey_id) == user.id


async def test_another_person_can_claim_neither(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    survey_id, conversation_id, _, proof = await guest_trip(api_client)
    _, stranger = await create_test_user(db_session, "traveler")
    for headers in (stranger, {**stranger, "X-Adora-Concierge-Guest": "not-the-proof"}):
        for action, body in (("attach", {"confirm_attach": True}), ("save-journey", SAVE)):
            refused = await api_client.post(
                f"{CONVERSATIONS}/{conversation_id}/{action}", headers=headers, json=body
            )
            assert refused.status_code in {403, 404}, refused.text
    assert await owner_of(db_session, DiscoverySurvey, survey_id) is None

    # Once it belongs to an account, the old guest proof opens it for nobody else.
    _, owner = await create_test_user(db_session, "traveler")
    claimed = await api_client.post(
        f"{CONVERSATIONS}/{conversation_id}/save-journey", headers={**owner, **proof}, json=SAVE
    )
    assert claimed.status_code == 201, claimed.text
    late = await api_client.post(
        f"{CONVERSATIONS}/{conversation_id}/save-journey", headers={**stranger, **proof}, json=SAVE
    )
    assert late.status_code == 404
    hidden = await api_client.get(
        f"/api/v1/reference-journeys/{claimed.json()['journey_id']}", headers=stranger
    )
    assert hidden.status_code == 404


async def test_saving_again_updates_the_same_journey_and_lists_it_once(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    _, conversation_id, _, proof = await guest_trip(api_client)
    user, account = await create_test_user(db_session, "traveler")
    url = f"{CONVERSATIONS}/{conversation_id}"
    first = (
        await api_client.post(f"{url}/save-journey", headers={**account, **proof}, json=SAVE)
    ).json()["journey_id"]
    again = await api_client.post(f"{url}/save-journey", headers=account, json=SAVE)
    assert again.json()["journey_id"] == first

    draft = (await api_client.get(url, headers=account)).json()
    edited = await api_client.post(
        f"{url}/workspace",
        headers=account,
        json={"expected_revision": draft["revision"], "travelers": 4},
    )
    assert edited.status_code == 200, edited.text
    updated = await api_client.post(f"{url}/save-journey", headers=account, json=SAVE)
    assert updated.json()["journey_id"] == first
    async with db_session.begin():
        stored = await db_session.scalar(
            select(func.count(AtelierSession.id)).where(
                AtelierSession.user_id == user.id,
                AtelierSession.preferences["contract"].astext == journeys.CONTRACT,
            )
        )
    assert stored == 1

    listed = (await api_client.get("/api/v1/account/journeys", headers=account)).json()["items"]
    assert [(item["id"], item["kind"]) for item in listed] == [(first, "saved")]
    drafts = (await api_client.get(CONVERSATIONS, headers=account)).json()
    assert [item["saved_journey_id"] for item in drafts] == [first]
    view = (await api_client.get(f"/api/v1/reference-journeys/{first}", headers=account)).json()
    assert view["request"]["travelers"] == 4
    assert view["source_conversation_id"] == conversation_id


async def test_an_expired_receipt_does_not_stop_an_unchanged_draft(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    _, conversation_id, _, proof = await guest_trip(api_client)
    _, account = await create_test_user(db_session, "traveler")
    async with db_session.begin():
        row = await db_session.get(AtelierSession, UUID(conversation_id))
        assert row is not None
        document = dict(row.preferences)
        canvas = document["canvas"]
        canvas["composition"]["generation_receipt"] = "1.expired"
        row.preferences = {**document, "canvas": canvas}
    saved = await api_client.post(
        f"{CONVERSATIONS}/{conversation_id}/save-journey",
        headers={**account, **proof},
        json=SAVE,
    )
    assert saved.status_code == 201, saved.text
    view = await api_client.get(
        f"/api/v1/reference-journeys/{saved.json()['journey_id']}", headers=account
    )
    receipt = view.json()["result"]["generation_receipt"]
    assert receipt and receipt != "1.expired"


async def test_a_journey_from_an_older_catalogue_stays_readable(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    _, conversation_id, _, proof = await guest_trip(api_client)
    _, account = await create_test_user(db_session, "traveler")
    url = f"{CONVERSATIONS}/{conversation_id}"
    saved = await api_client.post(f"{url}/save-journey", headers={**account, **proof}, json=SAVE)
    journey_id = saved.json()["journey_id"]
    before = (
        await api_client.get(f"/api/v1/reference-journeys/{journey_id}", headers=account)
    ).json()

    older = "0" * 64
    async with db_session.begin():
        row = await db_session.get(AtelierSession, UUID(journey_id), populate_existing=True)
        assert row is not None
        document = dict(row.preferences)
        snapshot = {**document["composition_snapshot"], "manifest_sha256": older}
        row.preferences = {
            **document,
            "manifest_sha256": older,
            "composition_snapshot": snapshot,
        }
        draft = await db_session.get(AtelierSession, UUID(conversation_id), populate_existing=True)
        assert draft is not None
        canvas = dict(draft.preferences["canvas"])
        canvas["composition"] = {**canvas["composition"], "manifest_sha256": older}
        draft.preferences = {**draft.preferences, "canvas": canvas}

    after = (
        await api_client.get(f"/api/v1/reference-journeys/{journey_id}", headers=account)
    ).json()
    assert after["source_status"] == "stale_or_unavailable"
    assert after["result"]["days"] == before["result"]["days"]
    assert after["result"]["generation_receipt"] is None

    # Saving that older draft again is refused in words the page recognises, then can be repaired.
    refused = await api_client.post(f"{url}/save-journey", headers=account, json=SAVE)
    assert refused.status_code == 409
    body = refused.json()
    message = body.get("detail") or body["error"]["message"]
    assert message.startswith("Danh mục điểm tham quan đã được cập nhật")
    revision = (await api_client.get(url, headers=account)).json()["revision"]
    repaired = await api_client.post(
        f"{url}/workspace", headers=account, json={"expected_revision": revision}
    )
    assert repaired.status_code == 200, repaired.text
    resaved = await api_client.post(f"{url}/save-journey", headers=account, json=SAVE)
    assert resaved.status_code == 201, resaved.text
    assert resaved.json()["journey_id"] == journey_id
