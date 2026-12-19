"""No external I/O: authenticated synthetic events on attested disposable targets."""

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from typing import Literal, cast
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field
from sqlalchemy import select

from app.core.config import get_settings
from app.domain.models import ServiceOrderJourney, ServicePaymentAttempt, ServicePaymentEvent, User
from app.modules.demo_planning.journeys import Principal, Session
from app.modules.demo_planning.local_safety import local_customer_target
from app.modules.demo_planning.schemas import DemoDTO
from app.modules.email.outbox import enqueue_outbox_message, maybe_dispatch_inline_local_sink
from app.modules.service_commerce.router import limit, owned_order

MODE: Literal["isolated-demo-payment-v1"] = "isolated-demo-payment-v1"
NOTICE = "DEMO / TEST TRANSACTION - NOT A TAX INVOICE - NO REAL PAYMENT COLLECTED"
Outcome = Literal["success", "declined", "cancelled", "timeout"]
Status = Literal["pending", "succeeded_demo", "declined", "cancelled", "timeout", "expired"]


async def enabled() -> None:
    settings = get_settings()
    if settings.environment != "production" and not settings.demo_payment_enabled:
        raise HTTPException(404, "Payment simulation disabled")
    await local_customer_target()


router = APIRouter(
    prefix="/service-commerce", tags=["demo-payment"], dependencies=[Depends(enabled)]
)


class InitiateSimulation(DemoDTO):
    outcome: Outcome
    idempotency_key: str = Field(pattern=r"^[A-Za-z0-9_-]{16,100}$")
    confirm_simulation: Literal[True]


class CompleteSimulation(DemoDTO):
    event_token: str = Field(min_length=1, max_length=3000)


class SimulationView(DemoDTO):
    id: UUID
    order_id: UUID
    mode: Literal["isolated-demo-payment-v1"] = MODE
    amount_vnd: int
    currency: Literal["VND"] = "VND"
    outcome: Outcome
    status: Status
    expires_at: datetime
    completed_at: datetime | None
    event_token: str | None
    receipt_available: bool


class SimulationHistory(DemoDTO):
    attempts: list[SimulationView]
    order_status: str
    reconciled: bool


def event_token(row: ServicePaymentAttempt) -> str:
    fields = [
        MODE,
        str(row.id),
        str(row.user_id),
        str(row.order_id),
        row.amount_vnd,
        row.currency,
        row.outcome,
        row.expires_at.isoformat(),
    ]
    encoded = base64.urlsafe_b64encode(json.dumps(fields, separators=(",", ":")).encode()).decode()
    key = get_settings().jwt_signing_key.get_secret_value().encode()
    digest = hmac.new(
        key, b"adora-isolated-simulation-v1:" + encoded.encode(), hashlib.sha256
    ).hexdigest()
    return encoded + "." + digest


def view(row: ServicePaymentAttempt) -> SimulationView:
    return SimulationView(
        id=row.id,
        order_id=row.order_id,
        amount_vnd=row.amount_vnd,
        outcome=cast(Outcome, row.outcome),
        status=cast(Status, row.status),
        expires_at=row.expires_at,
        completed_at=row.completed_at,
        event_token=event_token(row)
        if row.status == "pending" and get_settings().environment != "production"
        else None,
        receipt_available=row.status == "succeeded_demo",
    )


async def simulation_mutation_enabled() -> None:
    if get_settings().environment == "production":
        raise HTTPException(404, "Payment simulation disabled")


@router.post(
    "/orders/{identifier}/simulations",
    response_model=SimulationView,
    status_code=201,
    dependencies=[Depends(simulation_mutation_enabled)],
)
async def initiate(
    identifier: UUID, body: InitiateSimulation, principal: Principal, db: Session
) -> SimulationView:
    owner = principal.user.id
    await limit(owner, "simulation")
    async with db.begin():
        # Customer -> order locking order is shared with checkout. Never lock a foreign row.
        await db.execute(select(User.id).where(User.id == owner).with_for_update())
        order = await owned_order(db, identifier, owner)
        if order.payment_mode != "simulated":
            raise HTTPException(409, "VietQR orders cannot use payment simulation")
        previous = await db.scalar(
            select(ServicePaymentAttempt).where(
                ServicePaymentAttempt.user_id == owner,
                ServicePaymentAttempt.idempotency_key == body.idempotency_key,
            )
        )
        if previous:
            if previous.order_id != identifier or previous.outcome != body.outcome:
                raise HTTPException(409, "Simulation key conflict")
            return view(previous)
        if order.status != "pending_payment":
            raise HTTPException(409, "Order is not eligible for simulation")
        if await db.scalar(
            select(ServicePaymentAttempt.id).where(
                ServicePaymentAttempt.order_id == identifier,
                ServicePaymentAttempt.status == "pending",
            )
        ):
            raise HTTPException(409, "Complete or expire the existing simulation first")
        row = ServicePaymentAttempt(
            user_id=owner,
            order_id=identifier,
            mode=MODE,
            amount_vnd=order.amount_vnd,
            currency=order.currency,
            outcome=body.outcome,
            status="pending",
            idempotency_key=body.idempotency_key,
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        db.add(row)
        await db.flush()
        return view(row)


@router.post(
    "/simulations/{identifier}/complete",
    response_model=SimulationView,
    dependencies=[Depends(simulation_mutation_enabled)],
)
async def complete(
    identifier: UUID, body: CompleteSimulation, principal: Principal, db: Session
) -> SimulationView:
    await limit(principal.user.id, "simulation-complete")
    async with db.begin():
        row = await db.scalar(
            select(ServicePaymentAttempt).where(
                ServicePaymentAttempt.id == identifier,
                ServicePaymentAttempt.user_id == principal.user.id,
            )
        )
        if row is None:
            raise HTTPException(404, "Simulation unavailable")
        order = await owned_order(db, row.order_id, principal.user.id)
        if order.payment_mode != "simulated":
            raise HTTPException(409, "VietQR orders cannot use payment simulation")
        # Re-read under the order lock after another request might have completed it.
        await db.refresh(row)
        if not hmac.compare_digest(body.event_token, event_token(row)):
            raise HTTPException(422, "Synthetic event authentication rejected")
        if row.status != "pending":
            return view(row)
        if order.status != "pending_payment":
            raise HTTPException(409, "Order is no longer eligible")
        now = datetime.now(UTC)
        status = (
            "expired"
            if row.expires_at <= now
            else "succeeded_demo"
            if row.outcome == "success"
            else row.outcome
        )
        event_id = uuid4()
        snapshot = {
            "mode": MODE,
            "status": status,
            "owner_id": str(row.user_id),
            "attempt_id": str(row.id),
            "order_id": str(order.id),
            "transaction_id": str(event_id),
            "journey_id": str(order.journey_id),
            "journey_revision": order.journey_revision,
            "service_name": order.service_snapshot["name"],
            "amount_vnd": order.amount_vnd,
            "currency": order.currency,
            "timestamp": now.isoformat(),
            "notice": NOTICE,
        }
        db.add(
            ServicePaymentEvent(
                id=event_id,
                attempt_id=row.id,
                order_id=order.id,
                mode=MODE,
                status=status,
                fingerprint=hashlib.sha256(body.event_token.encode()).hexdigest(),
                snapshot=snapshot,
            )
        )
        await db.flush()
        row.status = status
        row.completed_at = now
        await db.flush()
        if status == "succeeded_demo":
            order.status = "paid_demo"
            order.updated_at = now
            await db.flush()
            has_dossier = await db.get(ServiceOrderJourney, order.id) is not None
            attachment_refs = (
                [{"kind": "travel_dossier"}, {"kind": "demo_receipt"}]
                if has_dossier
                else [{"kind": "demo_receipt"}]
            )
            included_docs = (
                [
                    (
                        f"ADORA-Travel-Pack-DEMO-{order.id.hex[:8]}.pdf "
                        "(Hồ sơ Travel Dossier bất biến)"
                    ),
                    f"adora-demo-receipt-{order.id.hex[:8]}.pdf "
                    "(Biên nhận giao dịch mô phỏng — không phải hóa đơn thuế)",
                ]
                if has_dossier
                else [
                    f"adora-demo-receipt-{order.id.hex[:8]}.pdf "
                    "(Biên nhận giao dịch mô phỏng — không phải hóa đơn thuế)"
                ]
            )
            paid_display = (
                now.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%d/%m/%Y · %H:%M")
                + " (UTC+7)"
            )
            await enqueue_outbox_message(
                db,
                get_settings(),
                logical_key=f"commerce:fulfillment:{order.id}",
                category="payment_fulfillment",
                recipient_email=principal.user.email,
                recipient_name=principal.user.display_name,
                template_variables={
                    "order_id": str(order.id),
                    "transaction_id": str(event_id),
                    "service_name": str(order.service_snapshot["name"]),
                    "amount_vnd": order.amount_vnd,
                    "paid_at_display": paid_display,
                    "included_documents": included_docs,
                },
                attachment_refs=attachment_refs,
                user_id=principal.user.id,
                order_id=order.id,
                sink_metadata={
                    "purpose": "payment_fulfillment",
                    "order_id": str(order.id),
                    "transaction_id": str(event_id),
                },
            )
        result_view = view(row)
    # Post-commit inline drain in local_sink mode; any delivery error NEVER rolls back paid_demo.
    if result_view.status == "succeeded_demo":
        await maybe_dispatch_inline_local_sink(db, get_settings())
    return result_view


@router.get("/orders/{identifier}/simulations", response_model=SimulationHistory)
async def history(identifier: UUID, principal: Principal, db: Session) -> SimulationHistory:
    async with db.begin():
        order = await owned_order(db, identifier, principal.user.id)
        rows = (
            await db.scalars(
                select(ServicePaymentAttempt)
                .where(
                    ServicePaymentAttempt.order_id == identifier,
                    ServicePaymentAttempt.user_id == principal.user.id,
                )
                .order_by(ServicePaymentAttempt.created_at.desc(), ServicePaymentAttempt.id)
                .limit(50)
            )
        ).all()
        events = (
            await db.scalars(
                select(ServicePaymentEvent).where(ServicePaymentEvent.order_id == identifier)
            )
        ).all()
        successes = [event for event in events if event.status == "succeeded_demo"]
        terminal = {row.id: row for row in rows if row.status != "pending"}
        # Bounded presentation; audit all events independently of the latest-50 list.
        all_terminal = (
            await db.scalars(
                select(ServicePaymentAttempt).where(
                    ServicePaymentAttempt.order_id == identifier,
                    ServicePaymentAttempt.status != "pending",
                )
            )
        ).all()
        terminal = {row.id: row for row in all_terminal}
        reconciled = (
            len(events) == len(terminal)
            and all(
                event.attempt_id in terminal
                and terminal[event.attempt_id].status == event.status
                and event.snapshot["amount_vnd"] == order.amount_vnd
                and event.snapshot["currency"] == order.currency
                for event in events
            )
            and len(successes) == (1 if order.status == "paid_demo" else 0)
        )
        return SimulationHistory(
            attempts=[view(row) for row in rows], order_status=order.status, reconciled=reconciled
        )


def receipt_pdf(snapshot: dict[str, object]) -> bytes:
    """Single-page, escaped ASCII PDF. No HTML, external assets, scripts or PII."""
    lines = [
        "ADORA | DEMO TRANSACTION RECEIPT",
        "SIMULATED - NO REAL PAYMENT COLLECTED",
        "NOT A TAX INVOICE",
        "",
        "Service: " + str(snapshot["service_name"]),
        "Demo order: " + str(snapshot["order_id"]),
        "Demo transaction: " + str(snapshot["transaction_id"]),
        "Timestamp (UTC): " + str(snapshot["timestamp"]),
        "Amount: " + f"{snapshot['amount_vnd']:,}" + " VND (illustrative)",
        "Journey: " + str(snapshot["journey_id"]),
        "Mode: SIMULATED / " + MODE,
        "",
        "DEMO / TEST TRANSACTION - NOT A TAX INVOICE",
        "NO REAL PAYMENT COLLECTED",
        "No supplier booking, ticket, fulfillment, VAT or tax calculation.",
    ]

    def escape(value: str) -> str:
        return (
            value.encode("ascii", "replace")
            .decode()
            .replace("\\", "\\\\")
            .replace("(", "\\(")
            .replace(")", "\\)")
        )

    stream = (
        "BT /F1 11 Tf 40 760 Td 24 TL "
        + " T* ".join("(" + escape(line) + ") Tj" for line in lines)
        + " ET"
    ).encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 650 820] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    pdf = b"%PDF-1.4\n"
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += str(number).encode() + b" 0 obj\n" + obj + b"\nendobj\n"
    position = len(pdf)
    pdf += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(
        f"{n:010d} 00000 n \n".encode() for n in offsets[1:]
    )
    return pdf + f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{position}\n%%EOF\n".encode()


@router.get("/simulations/{identifier}/receipt")
async def receipt(identifier: UUID, principal: Principal, db: Session) -> Response:
    async with db.begin():
        row = await db.scalar(
            select(ServicePaymentAttempt).where(
                ServicePaymentAttempt.id == identifier,
                ServicePaymentAttempt.user_id == principal.user.id,
            )
        )
        if row is None:
            raise HTTPException(404, "Receipt unavailable")
        await owned_order(db, row.order_id, principal.user.id)
        event = await db.scalar(
            select(ServicePaymentEvent).where(ServicePaymentEvent.attempt_id == row.id)
        )
        if row.status != "succeeded_demo" or event is None or event.status != "succeeded_demo":
            raise HTTPException(404, "No successful demo receipt")
        return Response(
            receipt_pdf(event.snapshot),
            media_type="application/pdf",
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": f'attachment; filename="adora-demo-{event.id}.pdf"',
            },
        )
