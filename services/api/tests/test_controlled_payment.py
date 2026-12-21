"""Commercial payment eligibility, reissue, review evidence and documents."""

import asyncio
import io
import json
import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import SecretStr
from pypdf import PdfReader
from sqlalchemy import func, select

from app.core.config import Settings, get_settings
from app.domain.models import (
    AtelierSession,
    AuditLog,
    EmailOutboxMessage,
    ServiceBankTransfer,
    ServiceOrder,
    User,
)
from app.infrastructure.database import AsyncSessionFactory
from app.modules.admin import payment_router
from app.modules.demo_planning.schemas import ReferenceResult
from app.modules.service_commerce import controlled_payment, order_state, service
from app.modules.service_commerce.commercial_dossier import commercial_dossier_pdf
from app.modules.service_commerce.sepay_history import (
    HistoryTransaction,
    HistoryUnavailable,
    incoming_history,
)
from app.modules.service_commerce.travel_pack import pack_html
from app.modules.service_commerce.vietqr_preview import crc16, preview_payload, vietqr_preview
from tests.test_sepay_demo import (  # noqa: F401
    ACCOUNT,
    COMMERCE,
    SACOMBANK_FIXTURE_ACCOUNT,
    Scenario,
    assert_ledger,
    enable_commercial,
    scenario,
    set_sacombank_receiver,
    transfer,
)

ADMIN = "/api/v1/admin/payments/sepay"
REASON = "Đã đối chiếu sao kê thử nghiệm"


class PastClock(datetime):
    """Creates an order whose 15-minute payment window closed ten minutes ago."""

    @classmethod
    def now(cls, tz: Any = None) -> datetime:
        return datetime.now(tz) - timedelta(minutes=25)


@dataclass
class Shop:
    base: Scenario
    monkeypatch: pytest.MonkeyPatch
    customer: UUID | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        return self.base.client

    @property
    def staff(self) -> dict[str, str]:
        return self.base.headers(self.base.reconciler, admin=True)

    def set(self, name: str, value: object) -> None:
        self.monkeypatch.setattr(self.base.settings, name, value)

    def headers(self) -> dict[str, str]:
        return self.base.headers(self.customer)

    async def request_quote(self, journey: UUID) -> httpx.Response:
        return await self.client.post(
            COMMERCE + "/quotes",
            headers=self.headers(),
            json={
                "journey_id": str(journey),
                "sku": "ADORA-PLANNING-DEMO",
                "payment_mode": "sepay_commercial",
            },
        )

    async def quote(self, journey: UUID | None = None) -> dict[str, Any]:
        response = await self.request_quote(journey or self.base.journey)
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        return result

    async def submit(self, quote: dict[str, Any], **override: Any) -> httpx.Response:
        return await self.client.post(
            COMMERCE + "/orders",
            headers=self.headers(),
            json={
                "quote": quote["quote"],
                "idempotency_key": uuid4().hex,
                "confirm_order": True,
                "confirm_real_transfer": True,
            }
            | override,
        )

    async def order(self, journey: UUID | None = None, *, expired: bool = False) -> dict[str, Any]:
        quote = await self.quote(journey)
        with self.monkeypatch.context() as clock:
            if expired:
                clock.setattr(service, "datetime", PastClock)
            response = await self.submit(quote)
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result

    async def payment(self, order: dict[str, Any]) -> dict[str, Any]:
        response = await self.client.get(
            f"{COMMERCE}/orders/{order['id']}/payment", headers=self.headers()
        )
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        return result

    async def pay(self, order: dict[str, Any], *, late: bool = False, **patch: Any) -> int:
        """Deliver the webhook the bank would send for this order."""
        async with AsyncSessionFactory() as db:
            row = await db.get(ServiceOrder, UUID(order["id"]))
            assert row and row.payment_expires_at and row.charge_amount
            when = row.payment_expires_at + timedelta(seconds=5) if late else row.created_at
            payload = transfer(
                order, row.payment_reference, amount=row.charge_amount, timestamp=when
            )
        payload |= {"gateway": "VietinBank"} | patch
        response = await self.base.webhook(payload)
        assert response.json() == {"success": True}
        provider_id: int = payload["id"]
        return provider_id

    async def copy_journey(self, *, owner: UUID | None = None) -> UUID:
        identifier = uuid4()
        async with AsyncSessionFactory.begin() as db:
            source = await db.get(AtelierSession, self.base.journey)
            assert source is not None
            db.add(
                AtelierSession(
                    id=identifier,
                    user_id=owner or source.user_id,
                    expires_at=source.expires_at,
                    preferences=dict(source.preferences),
                )
            )
        return identifier

    async def change_journey(self, **patch: Any) -> None:
        async with AsyncSessionFactory.begin() as db:
            row = await db.get(AtelierSession, self.base.journey)
            assert row is not None
            row.preferences = row.preferences | patch

    async def reconcile(self, provider_id: int, order: dict[str, Any]) -> httpx.Response:
        async with AsyncSessionFactory() as db:
            row = await db.get(ServiceBankTransfer, provider_id)
            assert row and row.bank_reference
            body = {
                "order_id": order["id"],
                "bank_reference": row.bank_reference,
                "reason": REASON,
            }
        return await self.client.post(
            f"{ADMIN}/{provider_id}/reconcile", headers=self.staff, json=body
        )

    async def resolve(
        self, provider_id: int, *, staff: UUID | None = None, **body: Any
    ) -> httpx.Response:
        return await self.client.post(
            f"{ADMIN}/{provider_id}/resolve",
            headers=self.base.headers(staff or self.base.reconciler, admin=True),
            json={"reason": REASON} | body,
        )

    async def summary(self) -> dict[str, Any]:
        response = await self.client.get(ADMIN + "/summary", headers=self.staff)
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        return result


@pytest.fixture
async def shop(scenario: Scenario, monkeypatch: pytest.MonkeyPatch) -> Shop:  # noqa: F811
    await enable_commercial(scenario, monkeypatch)
    return Shop(scenario, monkeypatch)


async def order_count(owner: UUID) -> int:
    async with AsyncSessionFactory() as db:
        return int(
            await db.scalar(
                select(func.count()).select_from(ServiceOrder).where(ServiceOrder.user_id == owner)
            )
            or 0
        )


@pytest.mark.parametrize("configured", [False, True])
async def test_independent_customers_can_checkout_with_or_without_legacy_setting(
    shop: Shop, configured: bool
) -> None:
    shop.set("controlled_payment_customer_id", shop.base.other if configured else None)
    other = replace(shop, customer=shop.base.other)
    other_journey = await shop.copy_journey(owner=shop.base.other)
    for shopper, journey in ((shop, shop.base.journey), (other, other_journey)):
        quote = await shopper.quote(journey)
        assert quote["payment_access"]["reason"] == "eligible"
        assert quote["service"]["commercial_payment_available"] is True
        assert quote["claims"]["pricing"]["grand_total"] == quote["claims"]["charge_amount"]
        assert quote["claims"]["pricing"]["estimated_travel_subtotal_vnd"] == 500_000
        assert quote["vietqr_preview"] is None
        serialized = json.dumps(quote)
        assert ACCOUNT not in serialized and "vietqr.app" not in serialized
        order = await shopper.submit(quote)
        assert order.status_code == 201
        assert (await shopper.payment(order.json()))["qr_url"]
    assert await order_count(shop.base.owner) == await order_count(shop.base.other) == 1


async def test_commercial_requires_auth_owned_composed_journey_and_consent(shop: Shop) -> None:
    quote = await shop.quote()
    assert (
        await shop.client.post(
            COMMERCE + "/orders",
            json={
                "quote": quote["quote"],
                "idempotency_key": uuid4().hex,
                "confirm_order": True,
                "confirm_real_transfer": True,
            },
        )
    ).status_code == 401
    other = replace(shop, customer=shop.base.other)
    assert (await other.request_quote(shop.base.journey)).status_code == 404
    assert (await other.submit(quote)).status_code == 404
    assert (await shop.submit(quote, confirm_order=False)).status_code == 422
    assert (await shop.submit(quote, confirm_real_transfer=False)).status_code == 422
    await shop.change_journey(composition_snapshot=None)
    assert (await shop.request_quote(shop.base.journey)).status_code == 422
    assert (await shop.submit(quote)).status_code == 422
    assert await order_count(shop.base.owner) == 0


async def test_commercial_quote_expiry_signature_and_server_price(shop: Shop) -> None:
    quote = await shop.quote()
    encoded, signature = quote["quote"].rsplit(".", 1)
    tampered = encoded + "." + ("A" if signature[0] != "A" else "B") + signature[1:]
    assert (await shop.submit({"quote": tampered})).status_code == 422
    claims = service.decode(quote["quote"])
    expired = claims.model_copy(
        update={
            "created_unix": claims.created_unix - 1800,
            "expires_unix": claims.expires_unix - 1800,
        }
    )
    assert (await shop.submit({"quote": service.encode(expired)})).status_code == 410
    changed = claims.model_copy(update={"amount_vnd": claims.amount_vnd - 1})
    assert (await shop.submit({"quote": service.encode(changed)})).status_code == 409
    assert await order_count(shop.base.owner) == 0
    assert (await shop.submit(quote)).status_code == 201


@pytest.mark.parametrize(("bank", "gateway"), [("ACB", "ACB"), ("STB", "VietinBank")])
async def test_unavailable_receiver_fails_closed(shop: Shop, bank: str, gateway: str) -> None:
    shop.set("sepay_bank_code", bank)
    shop.set("sepay_gateway", gateway)
    quote = await shop.quote()
    assert quote["payment_access"]["reason"] == "payments_paused"
    assert quote["service"]["commercial_payment_available"] is False
    assert quote["vietqr_preview"] is None
    assert (await shop.submit(quote)).status_code == 503
    assert await order_count(shop.base.owner) == 0


async def test_kill_switch_stops_new_orders_only(shop: Shop) -> None:
    order = await shop.order()
    shop.set("commercial_payment_enabled", False)
    # The live order stays payable, its transfer is recorded and its documents still download.
    assert (await shop.payment(order))["qr_url"]
    await shop.pay(order)
    assert (await shop.payment(order))["status"] == "paid"
    base = f"{COMMERCE}/orders/{order['id']}"
    for suffix in ("/payment/receipt", "/travel-pack"):
        document = await shop.client.get(base + suffix, headers=shop.base.headers())
        assert document.status_code == 200 and document.content.startswith(b"%PDF-")


async def test_kill_switch_reports_paused_for_new_orders(shop: Shop) -> None:
    quote = await shop.quote()
    assert quote["payment_access"] == {
        "mode": "payable",
        "reason": "eligible",
        "message_vi": controlled_payment.MESSAGES["eligible"],
        "order_id": None,
    }
    assert quote["vietqr_preview"] is None
    shop.set("commercial_payment_enabled", False)
    assert (await shop.quote())["payment_access"]["reason"] == "payments_paused"
    refused = await shop.submit(quote)
    assert refused.status_code == 503
    assert refused.json()["error"]["details"]["code"] == "payments_paused"
    assert await order_count(shop.base.owner) == 0


async def test_fee_over_the_fixed_ceiling_is_refused_without_discount(shop: Shop) -> None:
    assert controlled_payment.MAX_COMMERCIAL_PAYMENT_VND == 299_999
    fitting = await shop.quote()
    fee = fitting["claims"]["charge_amount"]
    with shop.monkeypatch.context() as patch:
        patch.setattr(controlled_payment, "MAX_COMMERCIAL_PAYMENT_VND", fee - 1)
        refused = await shop.submit(fitting)
        assert (refused.status_code, refused.json()["error"]["details"]["code"]) == (
            409,
            "over_limit",
        )
        patch.setattr(controlled_payment, "MAX_COMMERCIAL_PAYMENT_VND", fee)
        assert (await shop.quote())["payment_access"]["mode"] == "payable"

    await shop.change_journey(
        request={"travelers": 12}, proposal={"stops": [{"day": 1} for _ in range(28)]}
    )
    large = await shop.quote()
    assert large["claims"]["charge_amount"] > 299_999
    assert large["claims"]["charge_amount"] == large["claims"]["pricing"]["grand_total"]
    assert large["payment_access"]["reason"] == "over_limit"
    assert large["vietqr_preview"] is None
    refused = await shop.submit(large)
    assert (refused.status_code, refused.json()["error"]["details"]["code"]) == (409, "over_limit")
    assert await order_count(shop.base.owner) == 0


async def test_one_live_order_at_a_time_even_when_submitted_together(shop: Shop) -> None:
    second = await shop.copy_journey()
    quotes = [await shop.quote(), await shop.quote(second)]
    results = await asyncio.gather(*(shop.submit(quote) for quote in quotes))
    assert sorted(result.status_code for result in results) == [201, 409]
    refused = next(result for result in results if result.status_code == 409)
    assert refused.json()["error"]["details"]["code"] == "order_in_progress"
    assert await order_count(shop.base.owner) == 1


async def test_prior_refund_keeps_audits_and_allows_another_purchase(shop: Shop) -> None:
    order = await shop.order()
    provider_id = await shop.pay(order)
    second = await shop.copy_journey()
    assert (await shop.quote(second))["payment_access"]["reason"] == "eligible"

    async with AsyncSessionFactory() as db:
        row = await db.get(ServiceBankTransfer, provider_id)
        assert row and row.bank_reference
        incoming, amount = row.bank_reference, row.amount_vnd
    # No evidence, the incoming transfer as evidence, a wrong amount: none of them is a refund.
    assert (
        await shop.resolve(provider_id, resolution="refunded", amount_vnd=amount)
    ).status_code == 422
    refund = {"resolution": "refunded", "evidence_reference": "FT-OUT-1", "amount_vnd": amount}
    for patch in (
        {"evidence_reference": incoming},
        {"amount_vnd": amount - 1},
        {"resolution": "closed"},
    ):
        assert (await shop.resolve(provider_id, **(refund | patch))).status_code == 409
    assert (await shop.resolve(provider_id, staff=shop.base.operator, **refund)).status_code == 403
    assert (await shop.payment(order))["status"] == "paid"

    recorded, replay = await asyncio.gather(
        shop.resolve(provider_id, **refund), shop.resolve(provider_id, **refund)
    )
    assert recorded.status_code == replay.status_code == 200
    assert recorded.json()["resolution"] == "refunded"
    assert (
        await shop.resolve(provider_id, **(refund | {"evidence_reference": "FT-OUT-2"}))
    ).status_code == 409
    view = await shop.payment(order)
    assert (view["status"], view["refunded_amount"]) == ("refunded", amount)
    assert view["can_start_new_order"] is True
    new = await shop.order(second)
    assert new["id"] != order["id"]
    async with AsyncSessionFactory() as db:
        audits = (
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.action == "admin.payments.sepay.resolved",
                    AuditLog.entity_id == UUID(order["id"]),
                )
            )
        ).all()
    assert len(audits) == 1 and audits[0].actor_user_id == shop.base.reconciler
    assert audits[0].event_metadata["details"]["evidence_reference"] == "FT-OUT-1"
    # The ledger row stays as the bank reported it.
    await assert_ledger(order["id"], {"id": provider_id}, "confirmed", "paid", amount)


async def test_customer_completes_two_independent_sacombank_orders(shop: Shop) -> None:
    set_sacombank_receiver(shop.base, shop.monkeypatch)
    destination = {"gateway": "Sacombank", "accountNumber": SACOMBANK_FIXTURE_ACCOUNT}
    first_quote = await shop.quote()
    idem = uuid4().hex
    created, replay = await asyncio.gather(
        shop.submit(first_quote, idempotency_key=idem),
        shop.submit(first_quote, idempotency_key=idem),
    )
    assert created.status_code == replay.status_code == 201
    first = created.json()
    assert replay.json()["id"] == first["id"]
    first_payment = await shop.payment(first)
    assert parse_qs(urlsplit(first_payment["qr_url"]).query) == {
        "acc": [SACOMBANK_FIXTURE_ACCOUNT],
        "bank": ["STB"],
        "amount": [str(first["charge_amount"])],
        "des": [first_payment["payment_reference"]],
        "template": ["qronly"],
    }
    assert first_payment["account_name"] == "ADORA SACOMBANK TEST"
    await shop.pay(first, **destination)
    assert (await shop.payment(first))["status"] == "paid"
    assert (await shop.submit(first_quote, idempotency_key=idem)).json()["id"] == first["id"]
    # Reusing the same journey revision still resumes its order.
    assert (await shop.submit(await shop.quote())).json()["id"] == first["id"]

    another_journey = await shop.copy_journey()
    second = await shop.order(another_journey)
    second_payment = await shop.payment(second)
    assert first["id"] != second["id"] and first["journey_id"] != second["journey_id"]
    assert second_payment["payment_reference"] != first_payment["payment_reference"]

    # Use the first order's provider transaction ID with another reference. It cannot pay order B.
    async with AsyncSessionFactory() as db:
        first_transfer = await db.scalar(
            select(ServiceBankTransfer).where(
                ServiceBankTransfer.order_id == UUID(first["id"]),
            )
        )
        assert first_transfer is not None
        provider_id, bank_ref = first_transfer.provider_id, first_transfer.bank_reference
    conflict = transfer(second, second_payment["payment_reference"], amount=second["charge_amount"])
    conflict |= destination | {"id": provider_id, "referenceCode": bank_ref}
    assert (await shop.base.webhook(conflict)).status_code == 200
    assert (await shop.payment(second))["status"] == "pending"
    await assert_ledger(
        first["id"], {"id": provider_id}, "confirmed", "paid", first["charge_amount"]
    )

    second_payload = transfer(
        second, second_payment["payment_reference"], amount=second["charge_amount"]
    )
    second_payload |= destination
    post, duplicate = await asyncio.gather(
        shop.base.webhook(second_payload), shop.base.webhook(second_payload)
    )
    assert post.status_code == duplicate.status_code == 200
    await assert_ledger(second["id"], second_payload, "confirmed", "paid", second["charge_amount"])
    for order in (first, second):
        base = f"{COMMERCE}/orders/{order['id']}"
        for path in ("/payment/receipt", "/travel-pack"):
            document = await shop.client.get(base + path, headers=shop.headers())
            assert document.status_code == 200 and document.content.startswith(b"%PDF-")
    async with AsyncSessionFactory() as db:
        for order, payment in ((first, first_payment), (second, second_payment)):
            row = await db.get(ServiceOrder, UUID(order["id"]))
            assert row is not None and row.payment_terms is not None
            assert row.payment_terms["bank"] == "STB"
            assert row.payment_reference == payment["payment_reference"]
            assert row.payment_expires_at == datetime.fromisoformat(payment["expires_at"])
            assert (
                await db.scalar(
                    select(func.count())
                    .select_from(EmailOutboxMessage)
                    .where(
                        EmailOutboxMessage.logical_key == f"commerce:fulfillment:{order['id']}",
                    )
                )
                == 1
            )


@pytest.mark.parametrize("bank", ["ICB", "STB"])
async def test_expired_order_gives_way_to_a_new_one_and_late_money_is_reviewed(
    shop: Shop, bank: str
) -> None:
    destination = {}
    if bank == "STB":
        set_sacombank_receiver(shop.base, shop.monkeypatch)
        destination = {"gateway": "Sacombank", "accountNumber": SACOMBANK_FIXTURE_ACCOUNT}
    old = await shop.order(expired=True)
    view = await shop.payment(old)
    assert view["status"] == "expired" and view["qr_url"] is None
    assert view["can_start_new_order"] is True
    listed = await shop.client.get(
        "/api/v1/account/orders", params={"status": "expired"}, headers=shop.base.headers()
    )
    assert [item["payment_state"] for item in listed.json()["items"]] == ["expired"]
    unpaid = await shop.client.get(
        "/api/v1/account/orders", params={"status": "pending_payment"}, headers=shop.base.headers()
    )
    assert unpaid.json()["items"] == []

    quotes = [await shop.quote(), await shop.quote()]
    results = await asyncio.gather(*(shop.submit(quote) for quote in quotes))
    assert {result.status_code for result in results} == {201}
    assert len({result.json()["id"] for result in results}) == 1
    new = results[0].json()
    assert new["id"] != old["id"]
    assert new["journey_revision"] == old["journey_revision"] + 1
    async with AsyncSessionFactory() as db:
        journey = await db.get(AtelierSession, shop.base.journey)
        before = await db.get(ServiceOrder, UUID(old["id"]))
        after = await db.get(ServiceOrder, UUID(new["id"]))
        assert journey and before and after
        assert journey.preferences["revision"] == new["journey_revision"]
        assert before.status == "pending_payment"
        assert before.payment_reference != after.payment_reference

    late = await shop.pay(old, late=True, **destination)
    amount = old["charge_amount"]
    await assert_ledger(old["id"], {"id": late}, "late", "manual_review", 0)
    await assert_ledger(new["id"], {"id": late}, "late", "pending_payment", 0)
    view = await shop.payment(old)
    assert (view["status"], view["received_amount"]) == ("manual_review", 0)
    assert (view["transferred_amount"], view["review_reason"]) == (amount, "late")

    await shop.pay(new, **destination)
    assert (await shop.payment(new))["status"] == "paid"
    assert (await shop.summary())["unresolved_transfers"] >= 1

    # Late transfers still require staff review. An unrelated paid order is no longer a veto.
    assert (await shop.reconcile(late, new)).status_code == 409
    assert (await shop.reconcile(late, old)).status_code == 200
    assert (await shop.reconcile(late, old)).status_code == 200
    await assert_ledger(old["id"], {"id": late}, "confirmed", "paid", amount)
    assert (await shop.payment(new))["status"] == "paid"


async def test_sacombank_inexact_transfer_requires_review(shop: Shop) -> None:
    set_sacombank_receiver(shop.base, shop.monkeypatch)
    order = await shop.order()
    view = await shop.payment(order)
    payload = transfer(order, view["payment_reference"], amount=view["charge_amount"] - 1) | {
        "gateway": "Sacombank",
        "accountNumber": SACOMBANK_FIXTURE_ACCOUNT,
    }
    assert (await shop.base.webhook(payload)).status_code == 200
    await assert_ledger(order["id"], payload, "underpaid", "manual_review", 0)
    assert (await shop.payment(order))["qr_url"] is None


async def test_receiver_migration_keeps_pending_orders_bound_to_the_original_account(
    shop: Shop,
) -> None:
    old = await shop.order(expired=True)
    async with AsyncSessionFactory() as db:
        old_order = await db.get(ServiceOrder, UUID(old["id"]))
        assert old_order is not None and old_order.payment_expires_at is not None
        terms = old_order.payment_terms
        created, expires = old_order.created_at, old_order.payment_expires_at
    # Show the old order inside its payment window, then simulate a configuration-only cutover.
    with shop.monkeypatch.context() as clock:
        clock.setattr(order_state, "datetime", PastClock)
        old_view = await shop.payment(old)
        assert old_view["account_number"] == ACCOUNT and old_view["qr_url"]
        set_sacombank_receiver(shop.base, shop.monkeypatch)
        current_view = await shop.payment(old)
        assert current_view["payment_reference"] == old_view["payment_reference"]
        for field in ("bank", "account_number", "account_name", "qr_url", "transfer_description"):
            assert current_view[field] is None

    new = await shop.order()
    new_view = await shop.payment(new)
    assert new_view["account_number"] == SACOMBANK_FIXTURE_ACCOUNT and new_view["qr_url"]
    old_transfer = transfer(new, new_view["payment_reference"], amount=new_view["charge_amount"])
    assert (await shop.base.webhook(old_transfer | {"gateway": "VietinBank"})).status_code == 422
    new_transfer = transfer(
        old, old_view["payment_reference"], amount=old_view["charge_amount"], timestamp=created
    ) | {"gateway": "Sacombank", "accountNumber": SACOMBANK_FIXTURE_ACCOUNT}
    assert (await shop.base.webhook(new_transfer)).status_code == 200
    await assert_ledger(old["id"], new_transfer, "unmatched", "pending_payment", 0)
    assert (await shop.payment(new))["status"] == "pending"
    async with AsyncSessionFactory() as db:
        old_order = await db.get(ServiceOrder, UUID(old["id"]))
        assert old_order is not None and old_order.payment_terms == terms
        assert old_order.payment_expires_at == expires
        assert await db.get(ServiceBankTransfer, old_transfer["id"]) is None


async def test_late_money_blocks_a_new_order_until_staff_decide(shop: Shop) -> None:
    old = await shop.order(expired=True)
    late = await shop.pay(old, late=True)
    quote = await shop.quote()
    assert quote["payment_access"]["reason"] == "payment_in_review"
    assert (await shop.submit(quote)).json()["id"] == old["id"]
    closed = await shop.resolve(
        late,
        resolution="closed",
        evidence_reference="BIENBAN-001",
        amount_vnd=old["charge_amount"],
    )
    assert closed.status_code == 200
    view = await shop.payment(old)
    assert view["status"] == "closed" and view["can_start_new_order"] is True
    new = await shop.order()
    assert new["id"] != old["id"]
    # A closed transfer cannot be turned into a payment afterwards.
    assert (await shop.reconcile(late, old)).status_code == 409


async def test_concurrent_settlement_preserves_each_orders_own_payment_window(shop: Shop) -> None:
    old = await shop.order(expired=True)
    new = await shop.order()
    # Both transfers were made inside their own window; only the reports arrive together.
    await asyncio.gather(shop.pay(old), shop.pay(new))
    async with AsyncSessionFactory() as db:
        rows = (
            (
                await db.execute(
                    select(ServiceOrder.status, ServiceBankTransfer.disposition)
                    .join(ServiceBankTransfer, ServiceBankTransfer.order_id == ServiceOrder.id)
                    .where(ServiceOrder.user_id == shop.base.owner)
                )
            )
            .tuples()
            .all()
        )
    assert rows == [("paid", "confirmed"), ("paid", "confirmed")]


async def test_reconcile_ignores_legacy_customer_and_keeps_per_order_ceiling(shop: Shop) -> None:
    order = await shop.order(expired=True)
    late = await shop.pay(order, late=True)
    shop.set("controlled_payment_customer_id", shop.base.other)
    with shop.monkeypatch.context() as patch:
        patch.setattr(controlled_payment, "MAX_COMMERCIAL_PAYMENT_VND", order["charge_amount"] - 1)
        assert "over_limit" in (await shop.reconcile(late, order)).text
    assert (await shop.reconcile(late, order)).status_code == 200
    assert (await shop.payment(order))["status"] == "paid"


async def test_same_bank_movement_reported_twice_is_not_shown_as_double_money(shop: Shop) -> None:
    order = await shop.order()
    first = await shop.pay(order)
    async with AsyncSessionFactory() as db:
        row = await db.get(ServiceBankTransfer, first)
        assert row is not None
    await shop.pay(order, referenceCode=row.bank_reference)
    assert (await shop.payment(order))["transferred_amount"] == order["charge_amount"]


async def test_unverified_or_inactive_customer_is_never_eligible(shop: Shop) -> None:
    async with AsyncSessionFactory() as db:
        customer = await db.get(User, shop.base.owner)
        assert customer is not None
        with db.no_autoflush:
            for name, value in {"email_verified_at": None, "status": "suspended"}.items():
                original = getattr(customer, name)
                setattr(customer, name, value)
                access = await controlled_payment.payment_access(
                    db, customer, shop.base.settings, 1
                )
                assert access.reason == "account_unverified"
                setattr(customer, name, original)
        await db.rollback()


async def test_staff_views_separate_real_money_from_simulation(shop: Shop) -> None:
    async def overview() -> dict[str, int]:
        response = await shop.client.get("/api/v1/admin/overview", headers=shop.staff)
        assert response.status_code == 200, response.text
        result: dict[str, int] = response.json()["metrics"]["commerce_real"]
        return result

    before, summary_before = await overview(), await shop.summary()
    order = await shop.order()
    waiting = await shop.summary()
    assert order["id"] in {item["order_id"] for item in waiting["waiting_orders"]}
    await shop.pay(order)
    after, summary_after = await overview(), await shop.summary()
    amount = order["charge_amount"]
    assert after["received_vnd"] - before["received_vnd"] == amount
    assert summary_after["received_vnd"] - summary_before["received_vnd"] == amount
    assert order["id"] not in {item["order_id"] for item in summary_after["waiting_orders"]}
    assert not any(order["id"] in anomaly for anomaly in summary_after["anomalies"])
    ledger = await shop.client.get("/api/v1/admin/payments", headers=shop.staff)
    assert ledger.json()["reconciliation"]["scope"] == "simulated_orders_only"
    orders = await shop.client.get("/api/v1/admin/orders", headers=shop.staff)
    row = next(item for item in orders.json()["items"] if item["id"] == order["id"])
    assert (row["payment_state"], row["transferred_amount"]) == ("paid", amount)


async def test_history_check_reports_missing_transfers_without_inventing_them(shop: Shop) -> None:
    url = ADMIN + "/history-check"
    assert (await shop.client.post(url, headers=shop.staff)).json()["status"] == "not_configured"
    denied = await shop.client.post(url, headers=shop.base.headers(shop.base.operator, admin=True))
    assert denied.status_code == 403

    order = await shop.order()
    known = await shop.pay(order)
    async with AsyncSessionFactory() as db:
        row = await db.get(ServiceBankTransfer, known)
        assert row is not None
        count = await db.scalar(select(func.count()).select_from(ServiceBankTransfer))

    def item(reference: str | None, amount: int) -> HistoryTransaction:
        return HistoryTransaction(
            id=str(uuid4()),
            transaction_date="2026-12-20 10:00:00",
            account_number=ACCOUNT,
            amount_in=amount,
            reference_number=reference,
            webhook_success=0,
        )

    async def history(*_: Any) -> tuple[list[HistoryTransaction], bool]:
        return [item(row.bank_reference, row.amount_vnd), item("MISSED-" + uuid4().hex, 5)], True

    shop.set("sepay_api_token", SecretStr("fixture"))
    shop.monkeypatch.setattr(payment_router, "incoming_history", history)
    result = (await shop.client.post(url, headers=shop.staff)).json()
    assert (result["status"], result["checked"], result["complete"]) == ("checked", 2, True)
    assert [entry["amount_vnd"] for entry in result["missing"]] == [5]
    async with AsyncSessionFactory() as db:
        assert count == await db.scalar(select(func.count()).select_from(ServiceBankTransfer))


async def test_history_client_uses_the_documented_contract() -> None:
    seen: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        first = request.url.params["page"] == "1"
        row = {
            "id": "a1b2",
            "transaction_date": "2026-12-20 10:00:00",
            "account_number": ACCOUNT if first else "999",
            "amount_in": 10,
            "amount_out": 0,
            "reference_number": "FT1",
        }
        return httpx.Response(
            200, json={"data": [row], "meta": {"pagination": {"has_more": first}}}
        )

    settings: Settings = get_settings().model_copy(
        update={"sepay_api_token": SecretStr("fixture"), "sepay_account_number": ACCOUNT}
    )
    end = datetime(2026, 12, 20, 5, tzinfo=UTC)
    rows, complete = await incoming_history(
        settings, end - timedelta(hours=1), end, transport=httpx.MockTransport(respond)
    )
    assert complete and [row.reference_number for row in rows] == ["FT1"]
    assert str(seen[0].url).startswith("https://userapi.sepay.vn/v2/transactions?")
    assert seen[0].url.params["transaction_date_to"] == "2026-12-20 12:00:00"
    assert seen[0].headers["authorization"] == "Bearer fixture"
    for status, document in ((401, {}), (200, {"data": "x"})):
        broken = httpx.MockTransport(
            lambda _, status=status, document=document: httpx.Response(status, json=document)
        )
        with pytest.raises(HistoryUnavailable):
            await incoming_history(settings, end, end, transport=broken)


def test_preview_code_has_the_real_layout_but_no_bank_accepts_it() -> None:
    assert crc16("123456789") == 0x29B1
    payload = preview_payload(148_500)
    fields, position = {}, 0
    while position < len(payload):
        length = int(payload[position + 2 : position + 4])
        fields[payload[position : position + 2]] = payload[position + 4 : position + 4 + length]
        position += 4 + length
    assert fields["53"] == "704" and fields["54"] == "148500" and fields["58"] == "VN"
    assert "A000000727" in fields["38"] and "BANXEMTRUOC" in fields["38"]
    assert int(fields["63"], 16) != crc16(payload[:-4])
    preview = vietqr_preview(148_500)
    assert preview.payable is False and preview.size == 49
    assert re.fullmatch(r"(M\d+ \d+h\d+v1h-\d+z)+", preview.path)


def itinerary() -> ReferenceResult:
    place = {
        "id": "fixture",
        "name": "Bảo tàng Thử nghiệm",
        "cluster": "hanoi",
        "area": "hanoi",
        "latitude": 21.0,
        "longitude": 105.8,
        "taxonomy": "museum",
        "topics": ["culture"],
        "quality": "R1",
        "evidence_fields": ["name"],
        "verification": [],
        "geometry_method": "fixture",
        "evidence": [],
        "licenses": ["ODbL-1.0"],
        "source_url": "https://www.openstreetmap.org/node/1",
        "category_label": "Bảo tàng",
        "summary": "Trưng bày hiện vật <gốc> & tư liệu.",
    }
    flight = {
        "id": "fixture",
        "mode": "flight",
        "carrier": "HÃNG MÔ PHỎNG",
        "origin_hub": "sgn",
        "destination_hub": "han",
        "departure": "2027-01-15T07:00:00+07:00",
        "arrival": "2027-01-15T09:10:00+07:00",
        "estimated_minutes": 130,
        "estimated_door_to_door_minutes": 310,
        "illustrative_fare_vnd": 1_500_000,
        "version": "fixture",
        "explanation": "fixture",
    }
    composition = {
        "hubs": [],
        "request": {"destination_id": "fixture", "start_date": "2027-01-15", "days": 2},
        "discovery_version": "fixture",
        "discovery_sha256": "a" * 64,
        "transport_version": "fixture",
        "transport_sha256": "b" * 64,
        "status": "partial",
        "inbound": flight,
        "outbound": None,
        "options": [],
        "days": [
            {
                "day": 1,
                "area": "hanoi",
                "date": "2027-01-15",
                "free_from_minute": 780,
                "free_until_minute": 1080,
                "rest_minutes": 60,
                "visits": [{"reference_id": "fixture", "start_minute": 780, "end_minute": 840}],
            },
            {
                "day": 2,
                "area": "hanoi",
                "date": "2027-01-16",
                "free_from_minute": 540,
                "free_until_minute": 1080,
                "rest_minutes": 0,
                "visits": [],
            },
        ],
        "local_legs": [],
        "accommodation": {
            "label": "Khu vực phố cổ — ghi chú nội bộ",
            "anchor_source_id": "fixture",
            "latitude": 21.0,
            "longitude": 105.8,
        },
        "estimated_transport_subtotal_vnd": 3_000_000,
        "warnings": [],
    }
    return ReferenceResult.model_validate(
        {
            "status": "partial",
            "request": {"cluster": "hanoi", "days": 2, "interests": ["culture"]},
            "manifest_sha256": "a" * 64,
            "considered": 1,
            "eligible": 1,
            "rejection_counts": {},
            "warnings": [],
            "days": [
                {
                    "day": 1,
                    "area": "hanoi",
                    "visits": [
                        {
                            "place": place,
                            "geodesic_from_previous_km": None,
                            "estimated_visit_minutes": 60,
                        }
                    ],
                }
            ],
            "composition": composition,
        }
    )


def test_paid_dossier_is_truthful_and_carries_no_demo_marks() -> None:
    result = itinerary()
    receipt = {
        "mode": "sepay_commercial",
        "order_id": str(uuid4()),
        "transaction_id": "900000001",
        "payment_reference": "ADORAFIXTURE00000000",
        "journey_id": str(uuid4()),
        "journey_revision": 2,
        "service_name": "Gói lập kế hoạch hành trình cá nhân hóa ADORA",
        "amount_vnd": 148_500,
        "timestamp_display": "20/12/2026 10:00:00 (UTC+7)",
    }
    pdf = commercial_dossier_pdf(result, receipt)
    assert pdf == commercial_dossier_pdf(result, receipt)
    text = " ".join(
        " ".join(page.extract_text().split()) for page in PdfReader(io.BytesIO(pdf)).pages
    )
    for expected in (
        "Đây là kế hoạch, không phải đặt chỗ",
        "không phải hóa đơn thuế",
        "148.500 ₫",
        "Trưng bày hiện vật <gốc> & tư liệu.",
        "Chưa xếp điểm tham quan",
        "Lịch này chưa kín",
    ):
        assert expected in text
    for forbidden in ("DEMO", "TRÌNH DIỄN", "MÔ PHỎNG", "SIMULATED", "GHI CHÚ NỘI BỘ"):
        assert forbidden not in text.upper()
    with pytest.raises(ValueError, match="commercial dossier"):
        pack_html(result, receipt, b"%PDF-")
