from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.core.config import get_settings
from app.domain.models import ServiceOrder
from app.infrastructure.rate_limit import AuthRateLimiter, RateLimitExceeded, RateLimitUnavailable
from app.modules.demo_planning.journeys import Principal, Session
from app.modules.demo_planning.local_safety import local_customer_target
from app.modules.service_commerce import service
from app.modules.service_commerce.controlled_payment import payment_access
from app.modules.service_commerce.schemas import (
    CatalogView,
    CheckoutRequest,
    OrderView,
    QuoteRequest,
    QuoteView,
)
from app.modules.service_commerce.sepay_config import commercial_account, demo_account

router = APIRouter(
    prefix="/service-commerce",
    tags=["service-commerce"],
    dependencies=[Depends(local_customer_target)],
)


async def limit(owner: UUID, action: str) -> None:
    try:
        await AuthRateLimiter().consume("commerce-" + action, str(owner), 30)
    except RateLimitExceeded:
        raise HTTPException(429, "Too many checkout requests") from None
    except RateLimitUnavailable:
        raise HTTPException(503, "Checkout protection unavailable") from None


@router.get("/catalog", response_model=CatalogView)
async def catalog(principal: Principal, db: Session) -> CatalogView:
    settings = get_settings()
    catalog = service.catalog()
    if settings.environment == "production" or commercial_account(settings) is not None:
        catalog = service.commercial_catalog(catalog)
    access = await payment_access(db, principal.user, settings, None)
    return catalog.model_copy(
        update={
            "sepay_demo_available": demo_account(settings, principal.user.id) is not None,
            "commercial_payment_available": access.mode == "payable",
        }
    )


@router.post("/quotes", response_model=QuoteView)
async def quote(body: QuoteRequest, principal: Principal, db: Session) -> QuoteView:
    await limit(principal.user.id, "quote")
    return await service.quote(db, principal.user.id, body)


@router.post("/orders", response_model=OrderView, status_code=201)
async def checkout(body: CheckoutRequest, principal: Principal, db: Session) -> OrderView:
    await limit(principal.user.id, "order")
    return await service.checkout(db, principal.user.id, body)


@router.get("/orders", response_model=list[OrderView])
async def listing(principal: Principal, db: Session) -> list[OrderView]:
    async with db.begin():
        rows = (
            await db.scalars(
                select(ServiceOrder)
                .where(ServiceOrder.user_id == principal.user.id)
                .order_by(ServiceOrder.created_at.desc(), ServiceOrder.id)
                .limit(50)
            )
        ).all()
    return [service.view(row) for row in rows]


async def owned_order(db: Session, identifier: UUID, owner: UUID) -> ServiceOrder:
    row = await db.scalar(
        select(ServiceOrder)
        .where(ServiceOrder.id == identifier, ServiceOrder.user_id == owner)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Order unavailable")
    return row


@router.get("/orders/{identifier}", response_model=OrderView)
async def read(identifier: UUID, principal: Principal, db: Session) -> OrderView:
    async with db.begin():
        row = await owned_order(db, identifier, principal.user.id)
    return service.view(row)


@router.post("/orders/{identifier}/cancel", response_model=OrderView)
async def cancel(identifier: UUID, principal: Principal, db: Session) -> OrderView:
    from datetime import UTC, datetime

    from app.core.config import get_settings
    from app.modules.email.outbox import enqueue_outbox_message, maybe_dispatch_inline_local_sink

    await limit(principal.user.id, "cancel")
    async with db.begin():
        row = await owned_order(db, identifier, principal.user.id)
        if row.status != "pending_payment" or row.payment_mode != "simulated":
            raise HTTPException(409, "Order is already terminal")
        row.status = "cancelled"
        row.updated_at = datetime.now(UTC)
        await db.flush()
        await enqueue_outbox_message(
            db,
            get_settings(),
            logical_key=f"commerce:order_cancelled:{row.id}",
            category="order_cancellation",
            recipient_email=principal.user.email,
            recipient_name=principal.user.display_name,
            template_variables={
                "order_id": str(row.id),
                "service_name": str(
                    row.service_snapshot.get("name") or "Dịch vụ lập kế hoạch ADORA"
                ),
                "amount_vnd": row.amount_vnd,
                "reason": "Khách hàng hủy đơn trước khi hoàn tất thanh toán mô phỏng",
            },
            user_id=principal.user.id,
            order_id=row.id,
            sink_metadata={"purpose": "order_cancellation", "order_id": str(row.id)},
        )
        result_view = service.view(row)
    await maybe_dispatch_inline_local_sink(db, get_settings())
    return result_view
