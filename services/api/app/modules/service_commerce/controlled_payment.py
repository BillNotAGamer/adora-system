"""Owner policy for real payments: one named customer, one successful payment, a fixed ceiling.

The customer is identified by an account UUID held only in server configuration. Everyone else gets
the same authentic quotation and a VietQR preview that no bank can pay.
"""

from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.models import ServiceOrder, User
from app.modules.demo_planning.schemas import DemoDTO
from app.modules.service_commerce.order_state import payment_state, transfers_by_order
from app.modules.service_commerce.sepay_config import commercial_account

# Hard ceiling set by the Product Owner. Deliberately not configurable.
MAX_CONTROLLED_PAYMENT_VND = 299_999

PaymentAccessReason = Literal[
    "eligible",
    "preview_account",
    "payments_paused",
    "account_unverified",
    "over_limit",
    "already_paid",
    "payment_in_review",
    "order_in_progress",
]

MESSAGES: dict[PaymentAccessReason, str] = {
    "eligible": "Tài khoản này được thanh toán phí dịch vụ ADORA bằng chuyển khoản VietQR.",
    "preview_account": (
        "ADORA đang trong giai đoạn trình diễn và chưa thu tiền từ tài khoản này. "
        "Báo giá là thật; mã VietQR chỉ là bản xem trước."
    ),
    "payments_paused": (
        "ADORA đang tạm dừng nhận thanh toán mới. Bạn vẫn xem được báo giá và các đơn đã tạo."
    ),
    "account_unverified": "Hãy xác minh email của tài khoản trước khi thanh toán.",
    "over_limit": (
        "Phí dịch vụ của hành trình này vượt mức thanh toán tối đa 299.999 ₫ "
        "nên ADORA không tạo đơn. Phí không được giảm hay chia nhỏ để vừa mức này."
    ),
    "already_paid": "Tài khoản này đã có một đơn thanh toán thành công và không tạo thêm đơn mới.",
    "payment_in_review": (
        "ADORA đang đối soát một khoản chuyển của bạn. Hãy chờ kết quả trước khi tạo đơn mới."
    ),
    "order_in_progress": (
        "Bạn đang có một đơn chờ thanh toán. Hãy mở đơn đó hoặc chờ đơn hết hạn."
    ),
}


class PaymentAccess(DemoDTO):
    """What this customer may do with a quotation. Decided here, never by the browser."""

    mode: Literal["payable", "preview"]
    reason: PaymentAccessReason
    message_vi: str
    order_id: UUID | None = None


def access(reason: PaymentAccessReason, order_id: UUID | None = None) -> PaymentAccess:
    return PaymentAccess(
        mode="payable" if reason == "eligible" else "preview",
        reason=reason,
        message_vi=MESSAGES[reason],
        order_id=order_id,
    )


async def commercial_orders(db: AsyncSession, owner: UUID) -> list[ServiceOrder]:
    return list(
        (
            await db.scalars(
                select(ServiceOrder)
                .where(
                    ServiceOrder.user_id == owner,
                    ServiceOrder.payment_mode == "sepay_commercial",
                )
                .order_by(ServiceOrder.created_at.desc(), ServiceOrder.id)
            )
        ).all()
    )


async def payment_access(
    db: AsyncSession, customer: User, settings: Settings, charge_vnd: int | None
) -> PaymentAccess:
    """Evaluate every rule for a NEW payable order. Callers that create one hold the user lock."""
    if (
        settings.controlled_payment_customer_id is None
        or customer.id != settings.controlled_payment_customer_id
    ):
        return access("preview_account")
    if customer.status != "active" or customer.email_verified_at is None:
        return access("account_unverified")
    orders = await commercial_orders(db, customer.id)
    evidence = await transfers_by_order(db, orders)
    states = [(order, payment_state(order, evidence[order.id])) for order in orders]
    for order, _ in states:
        # A refunded payment was still the one successful payment this policy allows.
        if order.status == "paid":
            return access("already_paid", order.id)
    for wanted, reason in (
        ("manual_review", "payment_in_review"),
        ("pending", "order_in_progress"),
    ):
        for order, state in states:
            if state == wanted:
                return access(reason, order.id)  # type: ignore[arg-type]
    if commercial_account(settings) is None:
        return access("payments_paused")
    if charge_vnd is not None and charge_vnd > MAX_CONTROLLED_PAYMENT_VND:
        return access("over_limit")
    return access("eligible")


async def settlement_blocker(
    db: AsyncSession, order: ServiceOrder, *, authorized_customer: UUID | None = None
) -> str | None:
    """Why this order may not become paid, checked again at the moment money is matched.

    Callers hold the customer's row lock, so two transfers cannot both become the one payment.
    """
    if order.payment_mode != "sepay_commercial":
        return None
    if order.charge_amount is None or order.charge_amount > MAX_CONTROLLED_PAYMENT_VND:
        return "over_limit"
    if authorized_customer is not None and order.user_id != authorized_customer:
        return "customer_not_authorized"
    other = await db.scalar(
        select(ServiceOrder.id)
        .where(
            ServiceOrder.user_id == order.user_id,
            ServiceOrder.payment_mode == "sepay_commercial",
            ServiceOrder.status == "paid",
            ServiceOrder.id != order.id,
        )
        .limit(1)
    )
    return "already_paid" if other is not None else None


async def lock_customer(db: AsyncSession, owner: UUID) -> None:
    await db.execute(select(User.id).where(User.id == owner).with_for_update(key_share=True))
