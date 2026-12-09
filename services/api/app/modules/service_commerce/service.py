"""Signed short-lived quotes and transactional, owner-scoped, idempotent orders."""

import base64
import hashlib
import hmac
import json
import time
from datetime import UTC, datetime
from typing import Literal, cast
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
from app.modules.service_commerce.schemas import (
    CatalogView,
    CheckoutRequest,
    DemoCatalog,
    OrderView,
    QuoteClaims,
    QuoteRequest,
    QuoteView,
)

OPERATION = "adora-demo-service-checkout-v1"


_CLOUD_CANONICAL_CATALOG_JSON = json.dumps(
    {
        "contract": "adora-demo-service-catalog-v1",
        "sku": "ADORA-PLANNING-DEMO",
        "name": "Gói lập kế hoạch hành trình cá nhân hóa ADORA (Demo)",
        "description": (
            "Dịch vụ tổ chức lịch trình tham khảo có nguồn kiểm chứng và hồ sơ hành trình "
            "Travel Dossier PDF. Mọi phương tiện và thanh toán đều ở chế độ mô phỏng."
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


def signature(encoded: str) -> str:
    key = get_settings().jwt_signing_key.get_secret_value().encode()
    return hmac.new(key, b"adora-service-quote-v1:" + encoded.encode(), hashlib.sha256).hexdigest()


def encode(claims: QuoteClaims) -> str:
    raw = json.dumps(claims.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
    value = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return value + "." + signature(value)


def decode(token: str) -> QuoteClaims:
    try:
        encoded, digest = token.split(".")
        if not hmac.compare_digest(signature(encoded), digest):
            raise ValueError
        return QuoteClaims.model_validate_json(
            base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        )
    except (ValueError, ValidationError):
        raise HTTPException(422, "Quote integrity rejected") from None


async def quote(db: AsyncSession, owner: UUID, body: QuoteRequest) -> QuoteView:
    service = catalog()
    async with db.begin():
        journey = await owned(db, body.journey_id, owner)
        if (
            not journey.preferences["proposal"]["stops"]
            or journey.preferences["manifest_sha256"] != MANIFEST_HASH
        ):
            raise HTTPException(409, "A saved grounded journey is required")
        now = int(time.time())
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
            amount_vnd=service.amount_vnd,
            price_version=service.price_version,
            configuration_sha256=service.configuration_sha256,
            created_unix=now,
            expires_unix=now + 300,
        )
        return QuoteView(
            quote=encode(claims),
            claims=claims,
            service=service,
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
        status=cast(Literal["pending_payment", "cancelled", "paid_demo"], row.status),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def checkout(db: AsyncSession, owner: UUID, body: CheckoutRequest) -> OrderView:
    claims = decode(body.quote)
    if claims.owner_id != owner:
        raise HTTPException(404, "Quote unavailable")
    request_hash = hashlib.sha256(body.quote.encode()).hexdigest()
    async with db.begin():
        # Serialize one customer's submissions. The DB unique keys remain a second guard.
        await db.execute(select(User.id).where(User.id == owner).with_for_update())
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
        now = int(time.time())
        if (
            claims.expires_unix <= now
            or claims.created_unix > now
            or claims.expires_unix - claims.created_unix != 300
        ):
            raise HTTPException(410, "Quote expired; request a new quote")
        service = catalog()
        if (
            claims.configuration_sha256,
            claims.price_version,
            claims.amount_vnd,
            claims.currency,
            claims.sku,
        ) != (
            service.configuration_sha256,
            service.price_version,
            service.amount_vnd,
            service.currency,
            service.sku,
        ):
            raise HTTPException(409, "Price configuration changed; review a new quote")
        journey = await owned(db, claims.journey_id, owner)
        if journey.preferences["revision"] != claims.journey_revision:
            raise HTTPException(409, "Journey changed; review a new quote")
        row = ServiceOrder(
            user_id=owner,
            journey_id=journey.id,
            journey_revision=claims.journey_revision,
            service_sku=service.sku,
            service_snapshot=service.model_dump(),
            amount_vnd=service.amount_vnd,
            currency=service.currency,
            price_version=service.price_version,
            configuration_sha256=service.configuration_sha256,
            status="pending_payment",
            quote_id=claims.quote_id,
            idempotency_key=body.idempotency_key,
            request_hash=request_hash,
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
                    "amount_vnd": service.amount_vnd,
                },
                user_id=owner,
                order_id=row.id,
                sink_metadata={"purpose": "order_confirmation", "order_id": str(row.id)},
            )
        result_view = view(row)
    await maybe_dispatch_inline_local_sink(db, get_settings())
    return result_view
