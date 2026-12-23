"""Real disposable PostgreSQL synthetic payments; no external gateway calls."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.core.config import get_settings
from app.domain.models import ServiceOrder, ServicePaymentEvent
from app.main import app
from app.modules.service_commerce import simulation
from tests.test_demo03 import quote, setup

ROOT = "/api/v1/service-commerce"


async def order(client: httpx.AsyncClient) -> tuple[dict[str, str], str]:
    headers, journey = await setup(client)
    q = await quote(client, headers, journey)
    response = await client.post(
        ROOT + "/orders",
        headers=headers,
        json={"quote": q["quote"], "idempotency_key": uuid4().hex, "confirm_demo_order": True},
    )
    assert response.status_code == 201
    return headers, response.json()["id"]


async def start(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    identifier: str,
    outcome: str = "success",
    key: str | None = None,
) -> dict[str, Any]:
    response = await client.post(
        ROOT + f"/orders/{identifier}/simulations",
        headers=headers,
        json={
            "outcome": outcome,
            "idempotency_key": key or uuid4().hex,
            "confirm_simulation": True,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


async def finish(
    client: httpx.AsyncClient, headers: dict[str, str], attempt: dict[str, Any]
) -> httpx.Response:
    return await client.post(
        ROOT + f"/simulations/{attempt['id']}/complete",
        headers=headers,
        json={"event_token": attempt["event_token"]},
    )


@pytest.mark.parametrize(
    "outcome,status",
    [
        ("success", "succeeded_demo"),
        ("declined", "declined"),
        ("cancelled", "cancelled"),
        ("timeout", "timeout"),
    ],
)
async def test_outcomes_atomic_replay_and_receipt(
    api_client: httpx.AsyncClient, db_session: AsyncSession, outcome: str, status: str
) -> None:
    headers, identifier = await order(api_client)
    key = uuid4().hex
    attempt = await start(api_client, headers, identifier, outcome, key)
    assert (await start(api_client, headers, identifier, outcome, key))["id"] == attempt["id"]
    completed = await finish(api_client, headers, attempt)
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == status
    assert (await finish(api_client, headers, attempt)).json() == completed.json()
    history = (
        await api_client.get(ROOT + f"/orders/{identifier}/simulations", headers=headers)
    ).json()
    assert len(history["attempts"]) == 1 and history["reconciled"] is True
    expected = "paid_demo" if outcome == "success" else "pending_payment"
    assert history["order_status"] == expected
    receipt = await api_client.get(ROOT + f"/simulations/{attempt['id']}/receipt", headers=headers)
    if outcome == "success":
        assert receipt.status_code == 200 and receipt.content.startswith(b"%PDF-1.4")
        assert (
            b"NO REAL PAYMENT COLLECTED" in receipt.content
            and b"NOT A TAX INVOICE" in receipt.content
        )
        assert b"100,000 VND" in receipt.content and identifier.encode() in receipt.content
        assert receipt.headers["cache-control"] == "no-store"
        assert receipt.headers["content-disposition"].startswith("attachment;")
        assert (
            await api_client.get(ROOT + f"/simulations/{attempt['id']}/receipt", headers=headers)
        ).content == receipt.content
        assert (
            await api_client.post(ROOT + f"/orders/{identifier}/cancel", headers=headers)
        ).status_code == 409
        mutations: list[dict[str, Any]] = [
            {"amount_vnd": 1},
            {"status": "pending_payment"},
            {"status": "paid"},
        ]
        for values in mutations:
            with pytest.raises(DBAPIError):
                async with db_session.begin_nested():
                    await db_session.execute(
                        update(ServiceOrder)
                        .where(ServiceOrder.id == UUID(identifier))
                        .values(**values)
                    )
        event_id = await db_session.scalar(
            select(ServicePaymentEvent.id).where(ServicePaymentEvent.order_id == UUID(identifier))
        )
        for statement in [
            update(ServicePaymentEvent)
            .where(ServicePaymentEvent.id == event_id)
            .values(snapshot={}),
            delete(ServicePaymentEvent).where(ServicePaymentEvent.id == event_id),
        ]:
            with pytest.raises(DBAPIError):
                async with db_session.begin_nested():
                    await db_session.execute(statement)
    else:
        assert receipt.status_code == 404
        retry = await start(api_client, headers, identifier)
        assert (await finish(api_client, headers, retry)).json()["status"] == "succeeded_demo"


async def test_forged_events_amount_cancelled_and_cross_account(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    headers, identifier = await order(api_client)
    other, _ = await order(api_client)
    attempt = await start(api_client, headers, identifier)
    assert (
        await finish(
            api_client, headers, {**attempt, "event_token": attempt["event_token"] + "bad"}
        )
    ).status_code == 422
    for body in [
        {
            "outcome": "success",
            "idempotency_key": uuid4().hex,
            "confirm_simulation": True,
            "amount_vnd": 1,
        },
        {"outcome": "paid", "idempotency_key": uuid4().hex, "confirm_simulation": True},
    ]:
        assert (
            await api_client.post(
                ROOT + f"/orders/{identifier}/simulations", headers=headers, json=body
            )
        ).status_code == 422
    assert (
        await api_client.get(ROOT + f"/orders/{identifier}/simulations", headers=other)
    ).status_code == 404
    assert (await finish(api_client, other, attempt)).status_code == 404
    assert (
        await api_client.get(ROOT + f"/simulations/{attempt['id']}/receipt", headers=other)
    ).status_code == 404
    assert (
        await api_client.post(
            ROOT + f"/orders/{identifier}/simulations",
            headers=other,
            json={"outcome": "success", "idempotency_key": uuid4().hex, "confirm_simulation": True},
        )
    ).status_code == 404
    assert (await api_client.get(ROOT + f"/orders/{identifier}/simulations")).status_code == 401
    with pytest.raises(DBAPIError):
        async with db_session.begin_nested():
            await db_session.execute(
                update(ServiceOrder)
                .where(ServiceOrder.id == UUID(identifier))
                .values(status="paid_demo")
            )
    await api_client.post(ROOT + f"/orders/{identifier}/cancel", headers=headers)
    assert (await finish(api_client, headers, attempt)).status_code == 409
    assert (
        await api_client.post(
            ROOT + f"/orders/{identifier}/simulations",
            headers=headers,
            json={"outcome": "success", "idempotency_key": uuid4().hex, "confirm_simulation": True},
        )
    ).status_code == 409


async def test_expiry_pending_recovery_and_key_conflict(
    api_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, identifier = await order(api_client)

    class Earlier:
        @classmethod
        def now(cls, tz: Any = None) -> datetime:
            return datetime.now(UTC) - timedelta(minutes=10)

    monkeypatch.setattr(simulation, "datetime", Earlier)
    key = uuid4().hex
    attempt = await start(api_client, headers, identifier, key=key)
    monkeypatch.setattr(simulation, "datetime", datetime)
    history = (
        await api_client.get(ROOT + f"/orders/{identifier}/simulations", headers=headers)
    ).json()
    assert history["attempts"][0]["event_token"] == attempt["event_token"]
    changed = await api_client.post(
        ROOT + f"/orders/{identifier}/simulations",
        headers=headers,
        json={"outcome": "timeout", "idempotency_key": key, "confirm_simulation": True},
    )
    assert changed.status_code == 409
    assert (await finish(api_client, headers, attempt)).json()["status"] == "expired"
    assert (await api_client.get(ROOT + f"/orders/{identifier}", headers=headers)).json()[
        "status"
    ] == "pending_payment"
    retry = await start(api_client, headers, identifier)
    assert (await finish(api_client, headers, retry)).json()["status"] == "succeeded_demo"


async def test_concurrent_initiation_completion_exactly_once(
    database_connection: AsyncConnection,
) -> None:
    assert database_connection is not None and not app.dependency_overrides
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        headers, identifier = await order(client)
        key = uuid4().hex
        rows = await asyncio.gather(
            *(start(client, headers, identifier, key=key) for _ in range(2))
        )
        assert rows[0] == rows[1]
        results = await asyncio.gather(*(finish(client, headers, rows[0]) for _ in range(2)))
        assert all(r.status_code == 200 and r.json()["status"] == "succeeded_demo" for r in results)
        history = (
            await client.get(ROOT + f"/orders/{identifier}/simulations", headers=headers)
        ).json()
        assert len(history["attempts"]) == 1 and history["reconciled"]
        async with AsyncSession(bind=database_connection) as db:
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(ServicePaymentEvent)
                    .where(ServicePaymentEvent.order_id == UUID(identifier))
                )
                == 1
            )


async def test_failed_completion_rolls_back_and_recovers(
    api_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, identifier = await order(api_client)
    attempt = await start(api_client, headers, identifier)
    original = AsyncSession.flush

    async def fault(self: AsyncSession, *args: Any, **kwargs: Any) -> None:
        if any(isinstance(row, ServiceOrder) and row.status == "paid_demo" for row in self.dirty):
            raise RuntimeError("Synthetic fault after event insert")
        await original(self, *args, **kwargs)

    monkeypatch.setattr(AsyncSession, "flush", fault)
    result = await finish(api_client, headers, attempt)
    assert result.status_code == 500 and "Synthetic fault" not in result.text
    monkeypatch.setattr(AsyncSession, "flush", original)
    history = (
        await api_client.get(ROOT + f"/orders/{identifier}/simulations", headers=headers)
    ).json()
    assert history["reconciled"] and history["order_status"] == "pending_payment"
    assert history["attempts"][0]["status"] == "pending"
    assert (await finish(api_client, headers, attempt)).json()["status"] == "succeeded_demo"


async def test_simulator_isolation(
    api_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    url = ROOT + f"/orders/{uuid4()}/simulations"
    monkeypatch.setattr(settings, "demo_payment_enabled", False)
    assert (await api_client.get(url)).status_code == 404
    monkeypatch.setattr(settings, "demo_payment_enabled", True)
    monkeypatch.setattr(settings, "environment", "production")
    assert (await api_client.get(url)).status_code == 404
    monkeypatch.setattr(settings, "environment", "test")
    monkeypatch.setattr(
        settings, "database_url", "postgresql+psycopg://unused:unused@127.0.0.1/arbitrary"
    )
    assert (await api_client.get(url)).status_code == 503


def test_pdf_offsets_and_escape_are_deterministic() -> None:
    snapshot = dict(
        service_name="Synthetic (service)\\",
        order_id="order",
        transaction_id="transaction",
        timestamp="2026-11-29T00:00:00+00:00",
        amount_vnd=100000,
        journey_id="journey",
    )
    pdf = simulation.receipt_pdf(snapshot)
    assert pdf == simulation.receipt_pdf(snapshot) and b"\\(service\\)" in pdf
    xref = int(pdf.split(b"startxref\n")[1].splitlines()[0])
    assert pdf[xref:].startswith(b"xref\n")
    offsets = pdf[xref:].splitlines()[3:8]
    for number, offset in enumerate(offsets, 1):
        assert pdf[int(offset[:10]) :].startswith(f"{number} 0 obj".encode())
