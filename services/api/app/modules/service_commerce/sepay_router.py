"""Customer payment status and independently authenticated SePay webhook."""

import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask

from app.core.config import get_settings
from app.domain.models import ServiceOrder
from app.infrastructure.database import AsyncSessionFactory
from app.modules.demo_planning.journeys import Principal, Session
from app.modules.demo_planning.local_safety import local_customer_target
from app.modules.demo_planning.schemas import DemoDTO
from app.modules.service_commerce.paid_documents import archive_document, paid_evidence
from app.modules.service_commerce.schemas import VietQR_MODES
from app.modules.service_commerce.sepay import persist_transfer, read_transfer
from app.modules.service_commerce.sepay_config import WEBHOOK_PATH, account, demo_account

webhook_router = APIRouter(tags=["sepay-webhook"])
logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/service-commerce", tags=["vietqr"], dependencies=[Depends(local_customer_target)]
)


class PaymentView(DemoDTO):
    status: Literal["pending", "expired", "manual_review", "paid", "cancelled"]
    charge_amount: int
    received_amount: int
    expires_at: datetime
    payment_reference: str | None = None
    transfer_description: str | None = None
    qr_url: str | None = None
    bank: str | None = None
    account_number: str | None = None
    account_name: str | None = None


@webhook_router.post(WEBHOOK_PATH)
async def sepay_webhook(request: Request, db: Session) -> dict[str, bool]:
    settings = get_settings()
    receiver = account(settings)
    if not settings.sepay_webhook_enabled or receiver is None:
        raise HTTPException(503, "SePay webhook unavailable")
    transfer = await read_transfer(request, settings, receiver)
    try:
        await persist_transfer(db, transfer, settings)
    except SQLAlchemyError as exc:
        logger.warning("SePay persistence unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, "SePay transaction could not be persisted") from None
    return {"success": True}


async def payment_view(db: AsyncSession, identifier: UUID, owner: UUID) -> PaymentView:
    row = await db.scalar(
        select(ServiceOrder).where(
            ServiceOrder.id == identifier,
            ServiceOrder.user_id == owner,
            ServiceOrder.payment_mode.in_(VietQR_MODES),
        )
    )
    if row is None:
        raise HTTPException(404, "VietQR order unavailable")
    assert (
        row.payment_expires_at and row.charge_amount is not None and row.received_amount is not None
    )
    state: Literal["pending", "expired", "manual_review", "paid", "cancelled"]
    if row.status == "paid":
        state = "paid"
    elif row.status == "manual_review":
        state = "manual_review"
    elif row.status == "cancelled":
        state = "cancelled"
    else:
        state = "expired" if row.payment_expires_at <= datetime.now(UTC) else "pending"
    view = PaymentView(
        status=state,
        charge_amount=row.charge_amount,
        received_amount=row.received_amount,
        expires_at=row.payment_expires_at,
        payment_reference=row.payment_reference,
    )
    settings = get_settings()
    if row.payment_mode == "sepay_commercial" and settings.sepay_webhook_enabled:
        receiver = account(settings)
    else:
        receiver = demo_account(settings, owner)
    if (
        state == "pending"
        and receiver is not None
        and row.payment_terms == receiver.snapshot()
        and row.payment_reference
    ):
        view.transfer_description = receiver.transfer_description(row.payment_reference)
        view.qr_url = receiver.qr_url(row.payment_reference, row.charge_amount)
        view.bank = receiver.bank
        view.account_number = receiver.number
        view.account_name = receiver.name
    return view


@router.get("/orders/{identifier}/payment", response_model=PaymentView)
async def payment(identifier: UUID, principal: Principal, db: Session) -> PaymentView:
    return await payment_view(db, identifier, principal.user.id)


@router.get("/orders/{identifier}/payment/receipt")
async def receipt(identifier: UUID, principal: Principal, db: Session) -> Response:
    async with db.begin():
        order = await db.scalar(
            select(ServiceOrder).where(
                ServiceOrder.id == identifier,
                ServiceOrder.user_id == principal.user.id,
                ServiceOrder.payment_mode.in_(VietQR_MODES),
            )
        )
        try:
            evidence = await paid_evidence(db, order) if order is not None else None
        except (ValueError, OSError):
            raise HTTPException(503, "Receipt temporarily unavailable") from None
        if evidence is None:
            raise HTTPException(404, "Receipt unavailable")
    return Response(
        evidence[1],
        media_type="application/pdf",
        background=BackgroundTask(archive_document, identifier, "vietqr-receipt", evidence[1]),
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="adora-vietqr-{identifier}.pdf"',
        },
    )


@router.get("/orders/{identifier}/payment/events", response_class=StreamingResponse)
async def payment_events(
    identifier: UUID, principal: Principal, db: Session, request: Request
) -> StreamingResponse:
    owner = principal.user.id
    first = await payment_view(db, identifier, owner)
    await db.rollback()

    async def events() -> AsyncIterator[str]:
        yield f"data: {first.model_dump_json()}\n\n"
        previous = first
        for _ in range(7):
            if previous.status in {"paid", "cancelled"} or await request.is_disconnected():
                return
            await asyncio.sleep(3)
            async with AsyncSessionFactory() as session:
                current = await payment_view(session, identifier, owner)
            if current != previous:
                yield f"data: {current.model_dump_json()}\n\n"
                previous = current
            else:
                yield ": heartbeat\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
    )
