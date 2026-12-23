"""Isolated PostgreSQL financial integrity, real concurrent requests, and demo-only prices."""

import asyncio
import json
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.core.config import get_settings
from app.domain.models import IdempotencyRequest, ServiceOrder
from app.main import app
from app.modules.service_commerce import service
from app.modules.service_commerce.schemas import DemoCatalog
from tests.test_demo02 import saved_input, user


async def setup(client: httpx.AsyncClient) -> tuple[dict[str, str], str]:
    token, _ = await user(client)
    headers = {"Authorization": f"Bearer {token}"}
    saved = await client.post(
        "/api/v1/reference-journeys", headers=headers, json=await saved_input(client)
    )
    assert saved.status_code == 201
    return headers, saved.json()["id"]


async def quote(client: httpx.AsyncClient, headers: dict[str, str], journey: str) -> dict[str, Any]:
    response = await client.post(
        "/api/v1/service-commerce/quotes",
        headers=headers,
        json={"journey_id": journey, "sku": "ADORA-PLANNING-DEMO"},
    )
    assert response.status_code == 200, response.text
    return cast(dict[str, Any], response.json())


async def test_checkout_idempotency_ownership_cancellation(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    a, journey = await setup(api_client)
    b, _ = await setup(api_client)
    q = await quote(api_client, a, journey)
    body = {"quote": q["quote"], "idempotency_key": uuid4().hex, "confirm_demo_order": True}
    created = await api_client.post("/api/v1/service-commerce/orders", headers=a, json=body)
    assert created.status_code == 201, created.text
    record = created.json()
    url = "/api/v1/service-commerce/orders/" + record["id"]
    assert record["status"] == "pending_payment" and record["payment_execution_enabled"] is False
    assert record["amount_vnd"] == 100000 and record["service_snapshot"]["demo_only"] is True
    retry = await api_client.post("/api/v1/service-commerce/orders", headers=a, json=body)
    assert retry.json()["id"] == record["id"]
    assert (
        await api_client.post(
            "/api/v1/service-commerce/quotes",
            headers=b,
            json={"journey_id": journey, "sku": "ADORA-PLANNING-DEMO"},
        )
    ).status_code == 404
    assert (await api_client.get(url, headers=b)).status_code == 404
    assert (await api_client.post(url + "/cancel", headers=b)).status_code == 404
    assert (
        await api_client.delete("/api/v1/reference-journeys/" + journey, headers=a)
    ).status_code == 409
    assert (await api_client.post(url + "/cancel", headers=a)).json()["status"] == "cancelled"
    assert (await api_client.post(url + "/cancel", headers=a)).status_code == 409
    # DB constraints/trigger protect snapshot and terminal status beyond the API.
    changes: list[dict[str, Any]] = [
        {"amount_vnd": 1},
        {"status": "paid"},
        {"status": "pending_payment"},
    ]
    for values in changes:
        with pytest.raises(DBAPIError):
            async with db_session.begin_nested():
                await db_session.execute(
                    update(ServiceOrder)
                    .where(ServiceOrder.id == UUID(record["id"]))
                    .values(**values)
                )


async def test_tampering_expiry_price_and_revision(
    api_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    headers, journey = await setup(api_client)
    q = await quote(api_client, headers, journey)
    body = {"quote": q["quote"], "idempotency_key": uuid4().hex, "confirm_demo_order": True}
    patches: list[dict[str, Any]] = [
        {"amount_vnd": 1},
        {"currency": "USD"},
        {"status": "paid"},
        {"owner_id": str(uuid4())},
        {"confirm_demo_order": False},
        {"quote": q["quote"] + "bad"},
    ]
    for patch in patches:
        assert (
            await api_client.post(
                "/api/v1/service-commerce/orders", headers=headers, json={**body, **patch}
            )
        ).status_code == 422
    old = service.decode(q["quote"])
    old.created_unix -= 600
    old.expires_unix -= 600
    assert (
        await api_client.post(
            "/api/v1/service-commerce/orders",
            headers=headers,
            json={**body, "quote": service.encode(old)},
        )
    ).status_code == 410
    settings = get_settings()
    original = settings.demo_service_catalog_file
    assert original
    changed = json.loads(original.read_text(encoding="utf-8"))
    changed["amount_vnd"] = 200000
    changed["price_version"] = "illustrative-test-v2"
    different = tmp_path / "catalog.json"
    different.write_text(json.dumps(changed), encoding="utf-8")
    monkeypatch.setattr(settings, "demo_service_catalog_file", different)
    assert (
        await api_client.post("/api/v1/service-commerce/orders", headers=headers, json=body)
    ).status_code == 409
    monkeypatch.setattr(settings, "demo_service_catalog_file", original)
    saved = await saved_input(api_client)
    assert (
        await api_client.put(
            "/api/v1/reference-journeys/" + journey, headers=headers, json={**saved, "revision": 1}
        )
    ).status_code == 200
    assert (
        await api_client.post("/api/v1/service-commerce/orders", headers=headers, json=body)
    ).status_code == 409


async def test_history_survives_price_changes_and_catalog_failure(
    api_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    headers, journey = await setup(api_client)
    q = await quote(api_client, headers, journey)
    body = {"quote": q["quote"], "idempotency_key": uuid4().hex, "confirm_demo_order": True}
    row = await api_client.post("/api/v1/service-commerce/orders", headers=headers, json=body)
    assert row.status_code == 201
    settings = get_settings()
    assert settings.demo_service_catalog_file is not None
    changed = json.loads(settings.demo_service_catalog_file.read_text(encoding="utf-8"))
    original_price_version = changed["price_version"]
    assert original_price_version != "illustrative-changed-v2"
    changed["amount_vnd"] = 200000
    changed["price_version"] = "illustrative-changed-v2"
    different = tmp_path / "new-price.json"
    different.write_text(json.dumps(changed), encoding="utf-8")
    monkeypatch.setattr(settings, "demo_service_catalog_file", different)
    assert (await api_client.get("/api/v1/service-commerce/catalog", headers=headers)).json()[
        "amount_vnd"
    ] == 200000
    historical = await api_client.get("/api/v1/service-commerce/orders", headers=headers)
    assert historical.json()[0]["amount_vnd"] == 100000
    assert historical.json()[0]["service_snapshot"]["price_version"] == original_price_version
    monkeypatch.setattr(get_settings(), "demo_service_catalog_file", None)
    assert (
        await api_client.get("/api/v1/service-commerce/catalog", headers=headers)
    ).status_code == 503
    history = await api_client.get("/api/v1/service-commerce/orders", headers=headers)
    assert history.status_code == 200 and history.json()[0]["amount_vnd"] == 100000
    assert (
        await api_client.post("/api/v1/service-commerce/orders", headers=headers, json=body)
    ).json()["id"] == row.json()["id"]


async def test_real_concurrent_http_submissions(database_connection: AsyncConnection) -> None:
    # Separate request-scoped PostgreSQL connections, not concurrent use of a fixture transaction.
    assert database_connection is not None and not app.dependency_overrides
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        headers, journey = await setup(client)
        q = await quote(client, headers, journey)
        body = {"quote": q["quote"], "idempotency_key": uuid4().hex, "confirm_demo_order": True}
        results = await asyncio.gather(
            *[
                client.post("/api/v1/service-commerce/orders", headers=headers, json=body)
                for _ in range(2)
            ]
        )
        assert [r.status_code for r in results] == [201, 201]
        assert results[0].json()["id"] == results[1].json()["id"]
        history = await client.get("/api/v1/service-commerce/orders", headers=headers)
        assert len(history.json()) == 1
        other = await quote(client, headers, journey)
        assert (
            await client.post(
                "/api/v1/service-commerce/orders",
                headers=headers,
                json={**body, "quote": other["quote"]},
            )
        ).status_code == 409
        assert (
            await client.post(
                "/api/v1/service-commerce/orders",
                headers=headers,
                json={**body, "idempotency_key": uuid4().hex},
            )
        ).status_code == 409


async def test_controlled_database_failure_rolls_back_order_and_registry(
    api_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, journey = await setup(api_client)
    q = await quote(api_client, headers, journey)
    body = {"quote": q["quote"], "idempotency_key": uuid4().hex, "confirm_demo_order": True}
    assert (await api_client.get("/api/v1/service-commerce/orders")).status_code == 401
    original = AsyncSession.flush

    async def fail_registry(self: AsyncSession, *args: Any, **kwargs: Any) -> None:
        if any(isinstance(row, IdempotencyRequest) for row in self.new):
            raise RuntimeError("Synthetic transaction rollback fault")
        await original(self, *args, **kwargs)

    monkeypatch.setattr(AsyncSession, "flush", fail_registry)
    response = await api_client.post("/api/v1/service-commerce/orders", headers=headers, json=body)
    assert response.status_code == 500 and "Synthetic" not in response.text
    monkeypatch.setattr(AsyncSession, "flush", original)
    assert (await api_client.get("/api/v1/service-commerce/orders", headers=headers)).json() == []
    retry = await api_client.post("/api/v1/service-commerce/orders", headers=headers, json=body)
    assert retry.status_code == 201


@pytest.mark.parametrize(
    "patch",
    [
        {"amount_vnd": 1.5},
        {"amount_vnd": -1},
        {"currency": "USD"},
        {"price_version": ""},
        {"demo_only": False},
    ],
)
def test_demo_catalog_rejects_invalid_money_and_public_claims(patch: dict[str, Any]) -> None:
    path = Path(__file__).parent / "fixtures/demo_service_catalog.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    with pytest.raises(ValidationError):
        DemoCatalog.model_validate({**data, **patch})
