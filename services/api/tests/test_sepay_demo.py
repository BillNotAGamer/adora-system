"""Disposable PostGIS and ASGI regression for the VietQR financial boundary."""

import asyncio
import hashlib
import io
import re
import secrets
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import SecretStr
from pypdf import PdfReader
from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.config import Settings, get_settings
from app.domain.models import (
    AtelierSession,
    AuditLog,
    EmailOutboxMessage,
    ServiceBankTransfer,
    ServiceOrder,
    StaffRoleAssignment,
    User,
    UserRole,
)
from app.infrastructure.database import AsyncSessionFactory
from app.main import app
from app.modules.demo_planning.journeys import CONTRACT
from app.modules.demo_planning.knowledge import load_verified
from app.modules.identity.security import create_access_token
from app.modules.service_commerce import service
from app.modules.service_commerce.pricing import pricing, round_basis_points
from app.modules.service_commerce.sepay import VIETNAM
from app.modules.service_commerce.sepay_config import WEBHOOK_PATH, commercial_account, demo_account
from app.modules.service_commerce.travel_pack import render_pdf_lightweight

COMMERCE = "/api/v1/service-commerce"
HOOK = "/api/v1" + WEBHOOK_PATH
SACOMBANK_FIXTURE_ACCOUNT = "00STBTEST"
ACCOUNT = "0000000000"


@dataclass
class Scenario:
    client: httpx.AsyncClient
    settings: Settings
    owner: UUID
    journey: UUID
    other: UUID
    operator: UUID
    reconciler: UUID

    def headers(self, customer: UUID | None = None, *, admin: bool = False) -> dict[str, str]:
        token = create_access_token(
            customer or self.owner, self.settings, scope="admin" if admin else "customer"
        )
        return {"Authorization": f"Bearer {token}"}

    async def quote(self) -> dict[str, Any]:
        response = await self.client.post(
            COMMERCE + "/quotes",
            headers=self.headers(),
            json={
                "journey_id": str(self.journey),
                "sku": "ADORA-PLANNING-DEMO",
                "payment_mode": "sepay_demo",
            },
        )
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        return result

    async def create(self) -> tuple[dict[str, Any], str]:
        q = await self.quote()
        result = await self.client.post(
            COMMERCE + "/orders", headers=self.headers(), json=order_request(q["quote"])
        )
        assert result.status_code == 201, result.text
        order: dict[str, Any] = result.json()
        status = await self.client.get(
            f"{COMMERCE}/orders/{order['id']}/payment", headers=self.headers()
        )
        assert status.status_code == 200, status.text
        reference: str = status.json()["payment_reference"]
        return order, reference

    async def webhook(
        self,
        payload: dict[str, Any],
        *,
        key: str | None = None,
    ) -> httpx.Response:
        return await self.client.post(
            HOOK,
            json=payload,
            headers={
                "Authorization": "Apikey "
                + (self.settings.sepay_webhook_api_key.get_secret_value() if key is None else key),
            },
        )


@pytest.fixture
async def scenario(
    database_connection: AsyncConnection,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> AsyncIterator[Scenario]:
    del database_connection  # Require the repository's disposable DB attestation.
    settings = get_settings()
    catalog = tmp_path / "catalog.json"
    catalog.write_bytes(service._CLOUD_CANONICAL_CATALOG_JSON)
    owner, other, operator, reconciler, journey_id = (uuid4() for _ in range(5))
    for name, value in {
        "sepay_demo_enabled": True,
        "sepay_webhook_enabled": True,
        "sepay_demo_customer_ids": frozenset({owner}),
        "sepay_bank_code": "MB",
        "sepay_gateway": "",
        "sepay_account_number": ACCOUNT,
        "sepay_account_name": "ADORA TEST",
        "sepay_webhook_api_key": SecretStr(secrets.token_hex(24)),
        "quote_signing_secret": SecretStr(secrets.token_hex(32)),
        "quote_ttl_minutes": "15",
        "payment_demo_fixed_amount": "2000",
        "demo_reference_enabled": True,
        "demo_service_catalog_file": catalog,
        "email_delivery_mode": "disabled",
        "document_storage_provider": "local",
    }.items():
        monkeypatch.setattr(settings, name, value)
    async with AsyncSessionFactory.begin() as db:
        for user_id, role in [
            (owner, "traveler"),
            (other, "traveler"),
            (operator, "admin"),
            (reconciler, "admin"),
        ]:
            user = User(
                id=user_id,
                email=f"test-{user_id.hex}@example.invalid",
                display_name="Test ADORA",
                password_hash="fixture-no-login",
                email_verified_at=datetime.now(UTC),
            )
            user.roles.append(UserRole(role=role))
            db.add(user)
        await db.flush()
        db.add_all(
            [
                StaffRoleAssignment(user_id=operator, role_code="operations_manager"),
                StaffRoleAssignment(user_id=reconciler, role_code="super_admin"),
                AtelierSession(
                    id=journey_id,
                    user_id=owner,
                    expires_at=datetime.now(UTC) + timedelta(days=1),
                    preferences={
                        "contract": CONTRACT,
                        "title": "Hành trình Đà Nẵng",
                        "revision": 1,
                        "request": {"travelers": 5},
                        "proposal": {"stops": [{"day": 1}]},
                        "manifest_sha256": load_verified().manifest_sha256,
                    },
                ),
            ]
        )
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=True)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield Scenario(client, settings, owner, journey_id, other, operator, reconciler)
    finally:
        # Concurrency tests commit real rows. Keep synthetic mail out of other test workers.
        async with AsyncSessionFactory.begin() as db:
            await db.execute(
                update(EmailOutboxMessage)
                .where(EmailOutboxMessage.user_id == owner, EmailOutboxMessage.status == "pending")
                .values(status="cancelled", encrypted_payload=None)
            )


def order_request(token: str) -> dict[str, Any]:
    return {
        "quote": token,
        "idempotency_key": uuid4().hex,
        "confirm_demo_order": True,
        "confirm_real_transfer": True,
    }


def transfer(
    order: dict[str, Any],
    reference: str | None,
    *,
    amount: int = 2_000,
    timestamp: datetime | None = None,
) -> dict[str, Any]:
    provider_id = secrets.randbits(60) + 1
    bank_timestamp = timestamp or datetime.fromisoformat(order["created_at"])
    return {
        "id": provider_id,
        "gateway": "MBBank",
        "transactionDate": bank_timestamp.astimezone(VIETNAM).strftime("%Y-%m-%d %H:%M:%S"),
        "accountNumber": ACCOUNT,
        "subAccount": "",
        "code": reference,
        "content": reference or "",
        "transferType": "in",
        "description": "",
        "transferAmount": amount,
        "accumulated": 0,
        "referenceCode": "TEST" + str(provider_id),
    }


async def assert_ledger(
    order_id: str,
    payload: dict[str, Any],
    disposition: str,
    status: str,
    received: int,
) -> None:
    async with AsyncSessionFactory() as db:
        row = await db.get(ServiceBankTransfer, payload["id"])
        order = await db.get(ServiceOrder, UUID(order_id))
        assert row and row.disposition == disposition
        assert order and order.status == status and order.received_amount == received


def test_integer_pricing_and_unknown_supplier_costs() -> None:
    assert [round_basis_points(value, 750) for value in (6, 7, 19, 20, 21)] == [0, 1, 1, 2, 2]
    snapshot = {"request": {"travelers": 5}, "proposal": {"stops": [{}, {}]}}
    result = pricing(snapshot, 100_000, "a" * 64)
    assert result.grand_total == 145_225
    assert result.grand_total == sum(line.total_vnd for line in result.lines)
    assert result.estimated_travel_subtotal_vnd is None
    assert "activity_tickets" in result.unknown_cost_categories
    assert all(line.provenance for line in result.lines)


async def test_quote_integrity_ownership_and_concurrent_creation(scenario: Scenario) -> None:
    quote = await scenario.quote()
    claims = quote["claims"]
    assert claims["expires_unix"] - claims["created_unix"] == 900
    assert claims["charge_amount"] == 2_000 < claims["pricing"]["grand_total"]
    orders = COMMERCE + "/orders"
    request = order_request(quote["quote"])
    for patch in [{"confirm_real_transfer": False}, {"quote": quote["quote"] + "x"}]:
        result = await scenario.client.post(
            orders, headers=scenario.headers(), json=request | patch
        )
        assert result.status_code == 422
    result = await scenario.client.post(
        orders, headers=scenario.headers(scenario.other), json=request
    )
    assert result.status_code == 404
    result = await scenario.client.post(
        COMMERCE + "/quotes",
        headers=scenario.headers(scenario.other),
        json={
            "journey_id": str(scenario.journey),
            "sku": "ADORA-PLANNING-DEMO",
            "payment_mode": "sepay_demo",
        },
    )
    assert result.status_code == 403
    expired = service.decode(quote["quote"])
    expired.expires_unix -= 901
    expired.created_unix -= 901
    result = await scenario.client.post(
        orders, headers=scenario.headers(), json=order_request(service.encode(expired))
    )
    assert result.status_code == 410
    first, second = await asyncio.gather(
        *(scenario.client.post(orders, headers=scenario.headers(), json=request) for _ in range(2))
    )
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    replay = await scenario.client.post(
        orders, headers=scenario.headers(), json=order_request(quote["quote"])
    )
    assert replay.status_code == 409
    other_quote = await scenario.quote()
    fingerprint_conflict = await scenario.client.post(
        orders, headers=scenario.headers(), json=request | {"quote": other_quote["quote"]}
    )
    assert fingerprint_conflict.status_code == 409
    order_url = orders + "/" + first.json()["id"]
    for suffix in ("/payment", "/payment/events", "/payment/receipt"):
        assert (
            await scenario.client.get(order_url + suffix, headers=scenario.headers(scenario.other))
        ).status_code == 404
    view = await scenario.client.get(order_url + "/payment", headers=scenario.headers())
    qr = urlsplit(view.json()["qr_url"])
    assert (qr.netloc, qr.path) == ("vietqr.app", "/img")
    assert parse_qs(qr.query)["amount"] == ["2000"]
    assert first.json()["amount_vnd"] == first.json()["pricing"]["grand_total"]
    async with AsyncSessionFactory.begin() as db:
        with pytest.raises(DBAPIError), db.no_autoflush:
            async with db.begin_nested():
                await db.execute(
                    update(ServiceOrder)
                    .where(ServiceOrder.id == UUID(first.json()["id"]))
                    .values(payment_reference="ADORA0000000000000000")
                )


async def test_webhook_validation_conflicts_and_commit(
    scenario: Scenario,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    order, reference = await scenario.create()
    payload = transfer(order, reference)
    monkeypatch.setattr(scenario.settings, "origin_auth_required", True)
    monkeypatch.setattr(scenario.settings, "origin_auth_secret", SecretStr(secrets.token_hex(32)))
    assert (await scenario.client.get(HOOK)).status_code == 403
    assert (await scenario.client.post(HOOK + "/", json=payload)).status_code == 403
    assert (await scenario.webhook(payload, key="invalid")).status_code == 401
    for patch in [
        {"accountNumber": "0000000001"},
        {"gateway": "ACB"},
        {"subAccount": "TEST"},
        {"transferType": "out"},
        {"transferAmount": 2_000.0},
        {"transactionDate": "2026-02-29 10:00:00"},
    ]:
        assert (await scenario.webhook(payload | patch)).status_code == 422
    async with AsyncSessionFactory() as db:
        assert await db.get(ServiceBankTransfer, payload["id"]) is None
    # A follow-up status read and fulfillment use PostgreSQL even when Redis is unavailable.
    monkeypatch.setattr(scenario.settings, "redis_url", "redis://127.0.0.1:1/0")
    response, replay = await asyncio.gather(scenario.webhook(payload), scenario.webhook(payload))
    assert response.json() == replay.json() == {"success": True}
    await assert_ledger(order["id"], payload, "confirmed", "paid", 2_000)
    assert (await scenario.webhook(payload | {"transferAmount": 1_000})).json() == {"success": True}
    extra = transfer(order, reference, amount=1_000)
    assert (await scenario.webhook(extra)).status_code == 200
    await assert_ledger(order["id"], extra, "additional", "paid", 2_000)
    same_bank_movement = transfer(order, reference) | {"referenceCode": payload["referenceCode"]}
    assert (await scenario.webhook(same_bank_movement)).status_code == 200
    await assert_ledger(order["id"], same_bank_movement, "ambiguous", "paid", 2_000)
    async with AsyncSessionFactory() as db:
        assert (
            await db.scalar(
                select(func.count())
                .select_from(EmailOutboxMessage)
                .where(EmailOutboxMessage.logical_key == f"commerce:fulfillment:{order['id']}")
            )
            == 1
        )
        row = await db.get(ServiceBankTransfer, payload["id"])
        assert row and row.conflict_count == 1
    monkeypatch.setattr(scenario.settings, "origin_auth_required", False)
    url = f"{COMMERCE}/orders/{order['id']}/payment"
    sse = await scenario.client.get(url + "/events", headers=scenario.headers())
    assert sse.headers["content-type"].startswith("text/event-stream")
    assert '"status":"paid"' in sse.text
    receipt = await scenario.client.get(url + "/receipt", headers=scenario.headers())
    assert receipt.status_code == 200
    receipt_text = PdfReader(io.BytesIO(receipt.content)).pages[0].extract_text()
    assert "Biên nhận chuyển khoản VietQR" in receipt_text
    assert re.search(r"2\.000\s*₫", receipt_text)
    again = await scenario.client.get(url + "/receipt", headers=scenario.headers())
    assert receipt.content == again.content
    documents = await scenario.client.get("/api/v1/account/documents", headers=scenario.headers())
    assert documents.json()["items"][0]["document_type"] == "sepay_receipt"
    assert documents.json()["items"][0]["amount_vnd"] == 2_000


@pytest.mark.parametrize(
    ("amount", "disposition"),
    [(1999, "underpaid"), (2001, "overpaid")],
)
async def test_inexact_transfers_are_durable_and_not_payments(
    scenario: Scenario,
    amount: int,
    disposition: str,
) -> None:
    order, reference = await scenario.create()
    payload = transfer(order, reference, amount=amount)
    assert (await scenario.webhook(payload)).status_code == 200
    await assert_ledger(order["id"], payload, disposition, "manual_review", 0)
    assert (
        await scenario.client.get(
            f"{COMMERCE}/orders/{order['id']}/payment/receipt", headers=scenario.headers()
        )
    ).status_code == 404


async def test_commit_failure_retries_and_document_failure_preserves_payment(
    scenario: Scenario,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    order, reference = await scenario.create()
    payload = transfer(order, reference)

    async def unavailable(*args: Any, **kwargs: Any) -> None:
        raise SQLAlchemyError("fixture outbox write failure")

    with monkeypatch.context() as failure:
        failure.setattr("app.modules.service_commerce.sepay.enqueue_outbox_message", unavailable)
        assert (await scenario.webhook(payload)).status_code == 503
    async with AsyncSessionFactory() as db:
        assert await db.get(ServiceBankTransfer, payload["id"]) is None
        row = await db.get(ServiceOrder, UUID(order["id"]))
        assert row and row.status == "pending_payment" and row.received_amount == 0
    assert (await scenario.webhook(payload)).json() == {"success": True}
    await assert_ledger(order["id"], payload, "confirmed", "paid", 2_000)

    archive_attempts = 0

    async def archive_failure(order_id: UUID, kind: str, pdf: bytes, sha256: str) -> None:
        nonlocal archive_attempts
        archive_attempts += 1
        assert order_id == UUID(order["id"]) and kind == "vietqr-receipt"
        # Check visibility from a different transaction while the archive is down.
        async with AsyncSessionFactory() as db:
            stored = await db.get(ServiceBankTransfer, payload["id"])
            assert stored and stored.receipt_pdf == pdf
            assert stored.receipt_sha256 == sha256 == hashlib.sha256(pdf).hexdigest()
        raise OSError("fixture archive unavailable")

    url = f"{COMMERCE}/orders/{order['id']}/payment/receipt"
    with monkeypatch.context() as failure:
        failure.setattr("app.modules.service_commerce.paid_documents.archive_pdf", archive_failure)
        first = await scenario.client.get(url, headers=scenario.headers())
        second = await scenario.client.get(url, headers=scenario.headers())
        assert first.status_code == second.status_code == 200
        assert first.content == second.content
    assert archive_attempts == 2
    await assert_ledger(order["id"], payload, "confirmed", "paid", 2_000)
    assert (await scenario.client.get(url, headers=scenario.headers())).status_code == 200


@pytest.mark.parametrize("with_code", [True, False])
async def test_vietinbank_qr_matching_and_replay(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch, with_code: bool
) -> None:
    monkeypatch.setattr(scenario.settings, "sepay_bank_code", "ICB")
    monkeypatch.setattr(scenario.settings, "sepay_gateway", "VietinBank")
    order, reference = await scenario.create()
    url = f"{COMMERCE}/orders/{order['id']}/payment"
    status = (await scenario.client.get(url, headers=scenario.headers())).json()
    description = f"SEVQR {reference}"
    assert status["payment_reference"] == reference
    assert status["transfer_description"] == description
    query = parse_qs(urlsplit(status["qr_url"]).query)
    assert query["des"] == [description] and query["bank"] == ["ICB"]
    payload = transfer(order, reference) | {"gateway": "VietinBank", "content": description}
    if not with_code:
        del payload["code"]

    wrong_ref = "ADORA" + ("X" if reference[-1] != "X" else "Y") * 16
    ambiguous = transfer(order, reference) | {
        "gateway": "VietinBank",
        "content": f"{description} {wrong_ref}",
    }
    conflicting_code = transfer(order, wrong_ref) | {
        "gateway": "VietinBank",
        "content": description,
    }
    for mismatch in (ambiguous, conflicting_code):
        assert (await scenario.webhook(mismatch)).status_code == 200
        await assert_ledger(order["id"], mismatch, "ambiguous", "pending_payment", 0)
    assert (await scenario.webhook(payload | {"accountNumber": "0000000001"})).status_code == 422

    first, replay = await asyncio.gather(
        scenario.webhook(payload), scenario.webhook(payload | {"code": reference})
    )
    assert first.json() == replay.json() == {"success": True}
    await assert_ledger(order["id"], payload, "confirmed", "paid", 2_000)
    extra = transfer(order, reference) | {"gateway": "VietinBank", "content": description}
    assert (await scenario.webhook(extra)).status_code == 200
    await assert_ledger(order["id"], extra, "additional", "paid", 2_000)
    async with AsyncSessionFactory() as db:
        row = await db.get(ServiceBankTransfer, payload["id"])
        assert row and row.conflict_count == 0
        assert (
            await db.scalar(
                select(func.count())
                .select_from(EmailOutboxMessage)
                .where(EmailOutboxMessage.logical_key == f"commerce:fulfillment:{order['id']}")
            )
            == 1
        )


async def test_concurrent_webhooks_at_expiry_after_sleep(
    scenario: Scenario,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class BeforeSleep(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:
            return datetime.now(tz) - timedelta(minutes=25)

    with monkeypatch.context() as clock:
        clock.setattr(service, "datetime", BeforeSleep)
        quote = await scenario.quote()
        result = await scenario.client.post(
            COMMERCE + "/orders", headers=scenario.headers(), json=order_request(quote["quote"])
        )
        assert result.status_code == 201
        order = result.json()

    async with AsyncSessionFactory() as db:
        row = await db.get(ServiceOrder, UUID(order["id"]))
        assert row and row.payment_reference and row.payment_expires_at
        reference, expiry = row.payment_reference, row.payment_expires_at
    view = await scenario.client.get(
        f"{COMMERCE}/orders/{order['id']}/payment", headers=scenario.headers()
    )
    assert view.json()["status"] == "expired" and view.json()["transfer_description"] is None

    in_time = transfer(order, reference, timestamp=expiry - timedelta(seconds=1))
    at_expiry = transfer(order, reference, timestamp=expiry)
    results = await asyncio.gather(*(scenario.webhook(p) for p in (in_time, at_expiry, in_time)))
    assert all(result.json() == {"success": True} for result in results)
    async with AsyncSessionFactory() as db:
        timely = await db.get(ServiceBankTransfer, in_time["id"])
        late = await db.get(ServiceBankTransfer, at_expiry["id"])
        saved = await db.get(ServiceOrder, UUID(order["id"]))
        assert timely and late and saved
        # If the late event locks first, the order conservatively stays in manual review.
        assert (timely.disposition, late.disposition, saved.status, saved.received_amount) in {
            ("confirmed", "additional", "paid", 2_000),
            ("review", "late", "manual_review", 0),
        }


async def test_expiry_race_and_manual_reconciliation(
    scenario: Scenario,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class PastClock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:
            return datetime.now(tz) - timedelta(minutes=25)

    with monkeypatch.context() as clock:
        clock.setattr(service, "datetime", PastClock)
        quote = await scenario.quote()
        response = await scenario.client.post(
            COMMERCE + "/orders", headers=scenario.headers(), json=order_request(quote["quote"])
        )
        assert response.status_code == 201, response.text
        order = response.json()
    async with AsyncSessionFactory() as db:
        row = await db.get(ServiceOrder, UUID(order["id"]))
        assert row and row.payment_reference and row.payment_expires_at
        reference, expiry = row.payment_reference, row.payment_expires_at
    payment_url = f"{COMMERCE}/orders/{order['id']}/payment"
    already_expired = await scenario.client.get(payment_url, headers=scenario.headers())
    assert already_expired.json()["status"] == "expired"
    timely = transfer(order, reference, timestamp=expiry - timedelta(seconds=2))
    assert (await scenario.webhook(timely)).status_code == 200
    await assert_ledger(order["id"], timely, "confirmed", "paid", 2_000)

    second, second_reference = await scenario.create()
    at_expiry = datetime.fromisoformat(second["payment_expires_at"])
    # Expiry sleeps are unnecessary: the bank timestamp and app arrival clock are independent.
    monkeypatch.setattr("app.modules.service_commerce.sepay.datetime", FutureClock(at_expiry))
    late = transfer(second, second_reference, timestamp=at_expiry)
    assert (await scenario.webhook(late)).status_code == 200
    await assert_ledger(second["id"], late, "late", "manual_review", 0)
    unknown = transfer(second, None)
    assert (await scenario.webhook(unknown)).status_code == 200
    await assert_ledger(second["id"], unknown, "unmatched", "manual_review", 0)
    route = f"/api/v1/admin/payments/sepay/{late['id']}/reconcile"
    payload = {
        "order_id": second["id"],
        "bank_reference": late["referenceCode"],
        "reason": "Đã đối chiếu giờ nhận và sao kê thử nghiệm",
    }
    response = await scenario.client.post(
        route, headers=scenario.headers(scenario.operator, admin=True), json=payload
    )
    assert response.status_code == 403
    admin = scenario.headers(scenario.reconciler, admin=True)
    response = await scenario.client.post(
        route, headers=admin, json=payload | {"bank_reference": "wrong"}
    )
    assert response.status_code == 409
    assert (
        await scenario.client.post(route, headers=admin, json=payload | {"reason": ""})
    ).status_code == 422
    assert (await scenario.client.post(route, headers=admin, json=payload)).status_code == 200
    await assert_ledger(second["id"], late, "confirmed", "paid", 2_000)
    assert (await scenario.client.post(route, headers=admin, json=payload)).status_code == 200
    async with AsyncSessionFactory() as db:
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.entity_id == UUID(second["id"]),
                    AuditLog.action == "admin.payments.sepay.reconciled",
                )
            )
            == 1
        )


@dataclass
class FutureClock:
    deadline: datetime

    def now(self, tz: Any = None) -> datetime:
        return (self.deadline + timedelta(minutes=1)).astimezone(tz)

    fromisoformat = staticmethod(datetime.fromisoformat)


def test_vietnamese_pdf_is_searchable_and_paginates() -> None:
    html = "<h1>Hồ sơ Đà Nẵng</h1>" + "".join(
        f"<p>Điểm đến số {index} · Khám phá Hội An</p>" for index in range(130)
    )
    reader = PdfReader(io.BytesIO(render_pdf_lightweight(html, "fixture")))
    assert len(reader.pages) > 1
    assert "Hồ sơ Đà Nẵng" in reader.pages[0].extract_text()
    assert "Điểm đến số 129 · Khám phá Hội An" in reader.pages[-1].extract_text()


def test_default_and_invalid_provider_configuration_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings().model_copy()
    assert demo_account(settings, uuid4()) is None
    owner = uuid4()
    for name, value in {
        "sepay_demo_enabled": True,
        "sepay_webhook_enabled": True,
        "sepay_demo_customer_ids": frozenset({owner}),
        "sepay_bank_code": "INVALID",
        "sepay_account_number": ACCOUNT,
        "sepay_account_name": "ADORA TEST",
        "sepay_webhook_api_key": SecretStr(secrets.token_hex(24)),
        "quote_signing_secret": SecretStr(secrets.token_hex(32)),
    }.items():
        monkeypatch.setattr(settings, name, value)
    assert demo_account(settings, owner) is None
    monkeypatch.setattr(settings, "sepay_bank_code", "MB")
    assert demo_account(settings, owner) is not None
    monkeypatch.setattr(settings, "payment_demo_fixed_amount", "2001")
    assert demo_account(settings, owner) is None


async def enable_commercial(scenario: Scenario, monkeypatch: pytest.MonkeyPatch) -> None:
    """Turn on commercial payment for the scenario owner and give them a composed journey."""
    monkeypatch.setattr(scenario.settings, "sepay_bank_code", "ICB")
    monkeypatch.setattr(scenario.settings, "sepay_gateway", "VietinBank")
    monkeypatch.setattr(scenario.settings, "sepay_demo_enabled", False)
    monkeypatch.setattr(scenario.settings, "sepay_demo_customer_ids", frozenset())
    monkeypatch.setattr(scenario.settings, "commercial_payment_enabled", True)
    async with AsyncSessionFactory.begin() as db:
        owner = await db.get(User, scenario.owner)
        journey = await db.get(AtelierSession, scenario.journey)
        assert owner is not None and journey is not None
        owner.email_verified_at = datetime.now(UTC)
        journey.preferences = {
            **journey.preferences,
            "composition_snapshot": {
                "status": "partial",
                "request": {"cluster": "danang-hoian", "days": 3, "interests": ["culture"]},
                "manifest_sha256": load_verified().manifest_sha256,
                "considered": 0,
                "eligible": 0,
                "rejection_counts": {},
                "days": [],
                "warnings": [],
                "composition": {
                    "hubs": [],
                    "request": {"destination_id": "fixture", "start_date": "2026-12-20"},
                    "discovery_version": "fixture",
                    "discovery_sha256": "a" * 64,
                    "transport_version": "fixture",
                    "transport_sha256": "b" * 64,
                    "status": "partial",
                    "inbound": None,
                    "outbound": None,
                    "options": [],
                    "days": [],
                    "local_legs": [],
                    "accommodation": {
                        "label": "Khu vực tham khảo",
                        "anchor_source_id": "fixture",
                        "latitude": 16.0,
                        "longitude": 108.0,
                    },
                    "estimated_transport_subtotal_vnd": 500_000,
                    "warnings": [],
                },
            },
        }


def set_sacombank_receiver(scenario: Scenario, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(scenario.settings, "sepay_bank_code", "970403")
    monkeypatch.setattr(scenario.settings, "sepay_gateway", "sacom-bank")
    monkeypatch.setattr(scenario.settings, "sepay_account_number", SACOMBANK_FIXTURE_ACCOUNT)
    monkeypatch.setattr(scenario.settings, "sepay_account_name", "ADORA SACOMBANK TEST")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("sepay_bank_code", "ACB"),
        ("sepay_gateway", "unknown"),
        ("sepay_gateway", "VietinBank"),
        ("sepay_account_number", "00-123"),
        ("sepay_account_name", " name "),
    ],
)
async def test_commercial_receiver_rejects_invalid_configuration(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch, key: str, value: str
) -> None:
    await enable_commercial(scenario, monkeypatch)
    set_sacombank_receiver(scenario, monkeypatch)
    if key == "sepay_bank_code":
        monkeypatch.setattr(scenario.settings, "sepay_gateway", "ACB")
    monkeypatch.setattr(scenario.settings, key, value)
    assert commercial_account(scenario.settings) is None


@pytest.mark.parametrize(("bank", "gateway"), [("ICB", "VietinBank"), ("STB", "Sacombank")])
async def test_commercial_checkout_exact_amount_and_resume(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch, bank: str, gateway: str
) -> None:
    await enable_commercial(scenario, monkeypatch)
    if bank == "STB":
        set_sacombank_receiver(scenario, monkeypatch)
    headers = scenario.headers()
    quotes = COMMERCE + "/quotes"
    orders = COMMERCE + "/orders"
    request = {
        "journey_id": str(scenario.journey),
        "sku": "ADORA-PLANNING-DEMO",
        "payment_mode": "sepay_commercial",
    }
    first = await scenario.client.post(quotes, headers=headers, json=request)
    assert first.status_code == 200, first.text
    quote = first.json()
    amount = quote["claims"]["pricing"]["grand_total"]
    assert amount > 2000 and quote["claims"]["charge_amount"] == amount
    body = {
        "quote": quote["quote"],
        "idempotency_key": uuid4().hex,
        "confirm_order": True,
        "confirm_real_transfer": True,
    }
    monkeypatch.setattr(scenario.settings, "commercial_payment_enabled", False)
    assert (await scenario.client.post(orders, headers=headers, json=body)).status_code == 503
    monkeypatch.setattr(scenario.settings, "commercial_payment_enabled", True)
    created = await scenario.client.post(orders, headers=headers, json=body)
    assert created.status_code == 201, created.text
    order = created.json()
    assert order["charge_amount"] == order["amount_vnd"] == amount

    second = await scenario.client.post(quotes, headers=headers, json=request)
    body.update(quote=second.json()["quote"], idempotency_key=uuid4().hex)
    resumed = await scenario.client.post(orders, headers=headers, json=body)
    assert resumed.status_code == 201 and resumed.json()["id"] == order["id"]
    monkeypatch.setattr(scenario.settings, "commercial_payment_enabled", False)
    payment = f"{orders}/{order['id']}/payment"
    assert (
        await scenario.client.get(payment, headers=scenario.headers(scenario.other))
    ).status_code == 404
    view = (await scenario.client.get(payment, headers=headers)).json()
    reference = view["payment_reference"]
    assert re.fullmatch(r"ADORA[A-Z0-9]{16}", reference)
    memo = f"SEVQR {reference}" if bank == "ICB" else reference
    number = SACOMBANK_FIXTURE_ACCOUNT if bank == "STB" else ACCOUNT
    name = "ADORA SACOMBANK TEST" if bank == "STB" else "ADORA TEST"
    qr = urlsplit(view["qr_url"])
    assert (qr.scheme, qr.netloc) == ("https", "vietqr.app")
    assert parse_qs(qr.query) == {
        "bank": [bank],
        "acc": [number],
        "amount": [str(amount)],
        "des": [memo],
        "template": ["qronly"],
    }
    assert view["transfer_description"] == memo
    assert (view["bank"], view["account_number"], view["account_name"]) == (bank, number, name)

    payload = transfer(order, reference, amount=amount) | {
        "gateway": gateway,
        "accountNumber": number,
        "code": None,
        "content": memo,
    }
    assert (await scenario.webhook(payload, key="wrong")).status_code == 401
    for bad in [
        {"accountNumber": "00WRONG"},
        {"gateway": "ACB"},
        {"subAccount": "TEST"},
        {"transferType": "out"},
        {"transferAmount": 0},
        {"transactionDate": "invalid"},
    ]:
        assert (await scenario.webhook(payload | bad)).status_code == 422
    missing_amount = {key: value for key, value in payload.items() if key != "transferAmount"}
    assert (await scenario.webhook(missing_amount)).status_code == 422
    async with AsyncSessionFactory() as db:
        assert await db.get(ServiceBankTransfer, payload["id"]) is None

    unknown = transfer(order, "ADORA" + "Z" * 16, amount=amount) | {
        "gateway": gateway,
        "accountNumber": number,
    }
    assert (await scenario.webhook(unknown)).status_code == 200
    await assert_ledger(order["id"], unknown, "unmatched", "pending_payment", 0)

    response = await scenario.webhook(payload)
    assert response.status_code == 200 and response.json() == {"success": True}
    assert (await scenario.webhook(payload)).json() == {"success": True}
    assert (await scenario.webhook(payload | {"transferAmount": amount - 1})).status_code == 200
    await assert_ledger(order["id"], payload, "confirmed", "paid", amount)
    async with AsyncSessionFactory() as db:
        settled = await db.get(ServiceBankTransfer, payload["id"])
        assert settled is not None and settled.conflict_count == 1
        before_fingerprint = settled.receiving_account_sha256
        paid_order = await db.get(ServiceOrder, UUID(order["id"]))
        assert paid_order is not None
        before_terms = paid_order.payment_terms
        assert (
            await db.scalar(
                select(func.count())
                .select_from(EmailOutboxMessage)
                .where(EmailOutboxMessage.logical_key == f"commerce:fulfillment:{order['id']}")
            )
            == 1
        )

    receipt = await scenario.client.get(payment + "/receipt", headers=headers)
    repeat = await scenario.client.get(payment + "/receipt", headers=headers)
    assert receipt.status_code == repeat.status_code == 200
    assert receipt.content == repeat.content
    text = PdfReader(io.BytesIO(receipt.content)).pages[0].extract_text()
    shown = f"{amount:,}".replace(",", ".")
    assert reference in text and re.search(rf"{re.escape(shown)}\s₫", text)
    if bank == "ICB":
        set_sacombank_receiver(scenario, monkeypatch)
        assert (await scenario.client.get(payment, headers=headers)).json()["status"] == "paid"
        historical_receipt = await scenario.client.get(payment + "/receipt", headers=headers)
        assert historical_receipt.status_code == 200
        assert historical_receipt.content == receipt.content
        async with AsyncSessionFactory() as db:
            historical_order = await db.get(ServiceOrder, UUID(order["id"]))
            historical_transfer = await db.get(ServiceBankTransfer, payload["id"])
            assert historical_order and historical_order.payment_terms == before_terms
            assert (
                historical_transfer
                and historical_transfer.receiving_account_sha256 == before_fingerprint
            )

    dossier = await scenario.client.get(f"{orders}/{order['id']}/travel-pack", headers=headers)
    assert dossier.status_code == 200 and dossier.content.startswith(b"%PDF-")
    assert quote["claims"]["pricing"]["estimated_travel_subtotal_vnd"] == 500_000


def test_sepay_null_subaccount_and_spaced_sacombank_reference() -> None:
    from app.modules.service_commerce.sepay import SepayTransfer

    ref = "ADORATESTAB12CD34EF56"
    base = {
        "id": 999000111,
        "gateway": "Sacombank",
        "transactionDate": "2026-12-23 08:25:34",
        "accountNumber": SACOMBANK_FIXTURE_ACCOUNT,
        "subAccount": None,
        "code": None,
        "content": (
            "100000000001-0900000000-ADORATEST AB12CD34EF56 CKN 000001 TESTREF1 "
            "- CONG TY TEST - Ngan hang TMCP TEST"
        ),
        "transferType": "in",
        "description": "BankAPINotify 100000000001-0900000000-ADORATEST AB12CD34EF56",
        "transferAmount": 133500,
        "accumulated": 0,
        "referenceCode": "FT000000000000TEST01",
    }
    null_sub = SepayTransfer.model_validate(base)
    empty_sub = SepayTransfer.model_validate(base | {"subAccount": ""})
    assert null_sub.fingerprint() == empty_sub.fingerprint()
    assert null_sub.match() == (ref, "unmatched")

    # Ambiguous when both a contiguous reference and a different space-split reference appear.
    ambiguous = SepayTransfer.model_validate(
        base | {"content": f"ADORATEST AB12CD34EF56 ADORA{'Z' * 16}"}
    )
    assert ambiguous.match() == (None, "ambiguous")

    # Conflicting provider-parsed code still marks ambiguous.
    conflicting = SepayTransfer.model_validate(base | {"code": f"ADORA{'Z' * 16}"})
    assert conflicting.match() == (None, "ambiguous")

    # 17-character tail must not match.
    too_long = SepayTransfer.model_validate(
        base | {"content": f"PAY {ref[:9]} {ref[9:]}X DONE"}
    )
    assert too_long.match() == (None, "unmatched")


async def test_sepay_read_transfer_accepts_null_subaccount_and_rejects_va() -> None:
    import json

    from fastapi import HTTPException
    from starlette.requests import Request

    from app.modules.service_commerce.sepay import read_transfer
    from app.modules.service_commerce.sepay_config import ReceivingAccount

    key = "k" * 32
    settings = Settings(
        _env_file=None,
        sepay_webhook_api_key=SecretStr(key),
    )
    expected = ReceivingAccount("STB", "Sacombank", SACOMBANK_FIXTURE_ACCOUNT, "TEST RECEIVER")

    def make_request(body: dict[str, Any]) -> Request:
        encoded = json.dumps(body).encode("utf-8")

        async def receive() -> dict[str, Any]:
            return {"type": "http.request", "body": encoded, "more_body": False}

        return Request(
            {
                "type": "http",
                "method": "POST",
                "path": HOOK,
                "headers": [
                    (b"authorization", f"Apikey {key}".encode()),
                    (b"content-type", b"application/json"),
                ],
            },
            receive,
        )

    valid_body = {
        "id": 999000111,
        "gateway": "Sacombank",
        "transactionDate": "2026-12-23 08:25:34",
        "accountNumber": SACOMBANK_FIXTURE_ACCOUNT,
        "subAccount": None,
        "code": None,
        "content": "100000000001-0900000000-ADORATEST AB12CD34EF56 CKN 000001",
        "transferType": "in",
        "description": "BankAPINotify",
        "transferAmount": 133500,
        "accumulated": 0,
        "referenceCode": "FT000000000000TEST01",
    }
    parsed = await read_transfer(make_request(valid_body), settings, expected)
    assert parsed.subAccount is None
    assert parsed.match() == ("ADORATESTAB12CD34EF56", "unmatched")

    with pytest.raises(HTTPException) as exc:
        await read_transfer(make_request(valid_body | {"subAccount": "VA123"}), settings, expected)
    assert exc.value.status_code == 422
    assert exc.value.detail == "Transfer receiving account rejected"
