"""Signed short-lived quotes and transactional, owner-scoped, idempotent orders."""

import base64
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.models import IdempotencyRequest, ServiceOrder, ServiceOrderJourney, User
from app.modules.demo_planning.journeys import owned
from app.modules.demo_planning.knowledge import MANIFEST_HASH
from app.modules.email.outbox import enqueue_outbox_message, maybe_dispatch_inline_local_sink
from app.modules.service_commerce.pricing import PRICE_VERSION, QuotePricing, pricing
from app.modules.service_commerce.schemas import (
    CatalogView,
    CheckoutRequest,
    DemoCatalog,
    OrderStatus,
    OrderView,
    PaymentMode,
    QuoteClaims,
    QuoteRequest,
    QuoteView,
)
from app.modules.service_commerce.sepay_config import (
    DEMO_AMOUNT,
    TTL_MINUTES,
    demo_account,
    new_reference,
    quote_key,
)

OPERATION = "adora-demo-service-checkout-v1"


_CLOUD_CANONICAL_CATALOG_JSON = json.dumps(
    {
        "contract": "adora-demo-service-catalog-v1",
        "sku": "ADORA-PLANNING-DEMO",
        "name": "Gói lập kế hoạch hành trình cá nhân hóa ADORA",
        "description": (
            "Dịch vụ sắp xếp lịch trình tham khảo kèm hồ sơ hành trình (PDF). Phương tiện "
            "trong lịch trình là mô phỏng. Thanh toán ở chế độ mô phỏng, trừ khi bạn chọn "
            "chuyển khoản thử nghiệm VietQR bằng tiền thật."
        ),
        "category": "adora_owned_planning",
        "demo_only": True,
        "currency": "VND",
        "amount_vnd": 100000,
        "price_version": "adora-v2-demo-2026-01",
        "available": True,
        "exclusions": (
            "Không bao gồm vé máy bay, vé xe khách, phòng khách sạn, bảo hiểm du lịch, "
            "hóa đơn thuế VAT hoặc xác nhận đặt chỗ từ nhà cung cấp bên thứ ba."
        ),
        "tax_status": "undetermined",
    },
    ensure_ascii=False,
    sort_keys=True,
    separators=(",", ":"),
).encode("utf-8")


def catalog() -> CatalogView:
    settings = get_settings()
    path = settings.demo_service_catalog_file
    if settings.cloud_runtime_enabled and settings.environment in {"staging", "production"}:
        if path is None:
            data = DemoCatalog.model_validate_json(_CLOUD_CANONICAL_CATALOG_JSON)
            return CatalogView(
                **data.model_dump(),
                configuration_sha256=hashlib.sha256(_CLOUD_CANONICAL_CATALOG_JSON).hexdigest(),
            )
    elif settings.environment not in {"development", "test"} or path is None:
        raise HTTPException(503, "Demo catalog is not configured")
    try:
        if path.stat().st_size > 4096:
            raise ValueError
        raw = path.read_bytes()
        data = DemoCatalog.model_validate_json(raw)
        return CatalogView(
            **data.model_dump(), configuration_sha256=hashlib.sha256(raw).hexdigest()
        )
    except (OSError, ValueError):
        raise HTTPException(503, "Demo catalog configuration unavailable") from None


def signature(encoded: str, *, real: bool = False) -> str:
    settings = get_settings()
    key = quote_key(settings) if real else settings.jwt_signing_key.get_secret_value().encode()
    if key is None:
        raise HTTPException(503, "Quote signing unavailable")
    domain = b"adora-service-quote-v2:" if real else b"adora-service-quote-v1:"
    return hmac.new(key, domain + encoded.encode(), hashlib.sha256).hexdigest()


def encode(claims: QuoteClaims) -> str:
    raw = json.dumps(claims.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
    value = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    real = claims.payment_mode == "sepay_demo"
    return ("v2." if real else "") + value + "." + signature(value, real=real)


def decode(token: str) -> QuoteClaims:
    try:
        real = token.startswith("v2.")
        encoded, digest = token.removeprefix("v2.").split(".")
        if not hmac.compare_digest(signature(encoded, real=real).encode(), digest.encode()):
            raise ValueError
        claims = QuoteClaims.model_validate_json(
            base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        )
        if real != (claims.payment_mode == "sepay_demo"):
            raise ValueError
        return claims
    except (ValueError, ValidationError):
        raise HTTPException(422, "Quote integrity rejected") from None


async def quote(db: AsyncSession, owner: UUID, body: QuoteRequest) -> QuoteView:
    service = catalog()
    real = body.payment_mode == "sepay_demo"
    available = demo_account(get_settings(), owner) is not None
    if real and not available:
        raise HTTPException(403, "VietQR demonstration unavailable")
    async with db.begin():
        journey = await owned(db, body.journey_id, owner)
        if (
            not journey.preferences["proposal"]["stops"]
            or journey.preferences["manifest_sha256"] != MANIFEST_HASH
        ):
            raise HTTPException(409, "A saved grounded journey is required")
        now = int(time.time())
        items = (
            pricing(journey.preferences, service.amount_vnd, service.configuration_sha256)
            if real else None
        )
        if items and items.grand_total > 10**12:
            raise HTTPException(503, "Price outside supported bounds")
        claims = QuoteClaims(
            contract="adora-demo-checkout-v1",
            purpose="create_demo_service_order",
            environment="local_disposable",
            quote_id=uuid4(),
            owner_id=owner,
            journey_id=journey.id,
            journey_revision=journey.preferences["revision"],
            sku=service.sku,
            currency=service.currency,
            amount_vnd=items.grand_total if items else service.amount_vnd,
            price_version=PRICE_VERSION if real else service.price_version,
            configuration_sha256=service.configuration_sha256,
            created_unix=now,
            expires_unix=now + (TTL_MINUTES * 60 if real else 300),
            payment_mode=body.payment_mode,
            pricing=items,
            charge_amount=DEMO_AMOUNT if real else None,
        )
        return QuoteView(
            quote=encode(claims),
            claims=claims,
            service=service.model_copy(update={"sepay_demo_available": available}),
            journey_title=journey.preferences["title"],
        )


def view(row: ServiceOrder) -> OrderView:
    return OrderView(
        id=row.id,
        journey_id=row.journey_id,
        journey_revision=row.journey_revision,
        service_sku=row.service_sku,
        service_snapshot=CatalogView.model_validate(row.service_snapshot),
        amount_vnd=row.amount_vnd,
        currency="VND",
        price_version=row.price_version,
        configuration_sha256=row.configuration_sha256,
        status=cast(OrderStatus, row.status),
        payment_mode=cast(PaymentMode, row.payment_mode),
        payment_execution_enabled=row.payment_mode == "sepay_demo",
        grand_total=row.grand_total,
        charge_amount=row.charge_amount,
        received_amount=row.received_amount,
        payment_expires_at=row.payment_expires_at,
        pricing=QuotePricing.model_validate(row.pricing_snapshot) if row.pricing_snapshot else None,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def checkout(db: AsyncSession, owner: UUID, body: CheckoutRequest) -> OrderView:
    claims = decode(body.quote)
    if claims.owner_id != owner:
        raise HTTPException(404, "Quote unavailable")
    real = claims.payment_mode == "sepay_demo"
    if body.confirm_real_transfer != real:
        raise HTTPException(422, "Explicit transfer consent is required")
    request_hash = hashlib.sha256(
        (body.quote + (":confirmed-real-vnd-2000" if real else "")).encode()
    ).hexdigest()
    async with db.begin():
        # Serialize one customer's submissions. The DB unique keys remain a second guard.
        owner_status = await db.scalar(
            select(User.status).where(User.id == owner).with_for_update()
        )
        if owner_status != "active":
            raise HTTPException(403, "Active customer required")
        old = await db.scalar(
            select(IdempotencyRequest).where(
                IdempotencyRequest.user_id == owner,
                IdempotencyRequest.operation == OPERATION,
                IdempotencyRequest.idempotency_key == body.idempotency_key,
            )
        )
        if old is not None:
            if (
                old.request_hash != request_hash
                or old.status != "completed"
                or not old.response_metadata
            ):
                raise HTTPException(409, "Idempotency key reused with a different request")
            row = await db.get(ServiceOrder, UUID(old.response_metadata["order_id"]))
            if row is None or row.user_id != owner:
                raise HTTPException(409, "Stored order unavailable")
            return view(row)
        # Same quote cannot create multiple orders even with a different caller key.
        if await db.scalar(
            select(ServiceOrder.id).where(
                ServiceOrder.user_id == owner, ServiceOrder.quote_id == claims.quote_id
            )
        ):
            raise HTTPException(409, "Quote already consumed; inspect order history")
        # Check the signed lifetime after acquiring the journey lock as well.
        journey = await owned(db, claims.journey_id, owner)
        now = int(time.time())
        if (
            claims.expires_unix <= now
            or claims.created_unix > now
            or claims.expires_unix - claims.created_unix != (TTL_MINUTES * 60 if real else 300)
        ):
            raise HTTPException(410, "Quote expired; request a new quote")
        service = catalog()
        if (
            claims.configuration_sha256,
            claims.currency,
            claims.sku,
        ) != (
            service.configuration_sha256,
            service.currency,
            service.sku,
        ):
            raise HTTPException(409, "Price configuration changed; review a new quote")
        if journey.preferences["revision"] != claims.journey_revision:
            raise HTTPException(409, "Journey changed; review a new quote")
        account = demo_account(get_settings(), owner) if real else None
        if real and account is None:
            raise HTTPException(403, "VietQR demonstration unavailable")
        items = (
            pricing(journey.preferences, service.amount_vnd, service.configuration_sha256)
            if real else None
        )
        amount = items.grand_total if items else service.amount_vnd
        if (
            claims.amount_vnd != amount
            or claims.price_version != (PRICE_VERSION if real else service.price_version)
            or claims.pricing != items
            or claims.charge_amount != (DEMO_AMOUNT if real else None)
        ):
            raise HTTPException(409, "Price configuration changed; review a new quote")
        payment_created_at = datetime.now(UTC)
        row = ServiceOrder(
            user_id=owner,
            journey_id=journey.id,
            journey_revision=claims.journey_revision,
            service_sku=service.sku,
            service_snapshot=service.model_dump(),
            amount_vnd=amount,
            currency=service.currency,
            price_version=claims.price_version,
            configuration_sha256=service.configuration_sha256,
            status="pending_payment",
            quote_id=claims.quote_id,
            idempotency_key=body.idempotency_key,
            request_hash=request_hash,
            payment_mode=claims.payment_mode,
            grand_total=amount if real else None,
            charge_amount=DEMO_AMOUNT if real else None,
            received_amount=0 if real else None,
            payment_reference=new_reference() if real else None,
            payment_terms=account.snapshot() if account else None,
            payment_expires_at=(
                payment_created_at.replace(microsecond=0) + timedelta(minutes=TTL_MINUTES)
                if real else None
            ),
            pricing_snapshot=items.model_dump(mode="json") if items else None,
            created_at=payment_created_at,
            updated_at=payment_created_at,
        )
        db.add(row)
        await db.flush()
        if journey.preferences.get("composition_snapshot"):
            from app.modules.service_commerce.travel_pack import snapshot_hash

            payload = journey.preferences["composition_snapshot"]
            db.add(
                ServiceOrderJourney(
                    order_id=row.id,
                    journey_id=journey.id,
                    journey_revision=claims.journey_revision,
                    snapshot=payload,
                    snapshot_sha256=snapshot_hash(payload),
                )
            )
        db.add(
            IdempotencyRequest(
                user_id=owner,
                operation=OPERATION,
                idempotency_key=body.idempotency_key,
                request_hash=request_hash,
                status="completed",
                response_metadata={"order_id": str(row.id)},
                completed_at=datetime.now(UTC),
            )
        )
        await db.flush()
        customer = await db.get(User, owner)
        if customer is not None:
            await enqueue_outbox_message(
                db,
                get_settings(),
                logical_key=f"commerce:order_created:{row.id}",
                category="order_confirmation",
                recipient_email=customer.email,
                recipient_name=customer.display_name,
                template_variables={
                    "order_id": str(row.id),
                    "journey_title": str(journey.preferences.get("title") or "Hành trình ADORA"),
                    "service_name": service.name,
                    "amount_vnd": DEMO_AMOUNT if real else amount,
                    "payment_mode": claims.payment_mode,
                },
                user_id=owner,
                order_id=row.id,
                sink_metadata={"purpose": "order_confirmation", "order_id": str(row.id)},
            )
        result_view = view(row)
    await maybe_dispatch_inline_local_sink(db, get_settings())
    return result_view
