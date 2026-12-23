"""Commercial checkout policy for new orders and bank settlement."""

from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.domain.models import ServiceOrder, User
from app.modules.demo_planning.schemas import DemoDTO
from app.modules.service_commerce.order_state import payment_state, transfers_by_order
from app.modules.service_commerce.sepay_config import commercial_account

# Keep the existing per-order ceiling for commercial transfers.
MAX_COMMERCIAL_PAYMENT_VND = 299_999

# Retain legacy reason codes in the wire contract for clients during a rolling release.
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
    "preview_account": "Chưa thể tạo đơn thanh toán. Hãy làm mới báo giá hoặc thử lại sau.",
    "payments_paused": (
        "ADORA đang tạm dừng nhận thanh toán mới. Bạn vẫn xem được báo giá và các đơn đã tạo."
    ),
    "account_unverified": "Hãy xác minh email của tài khoản trước khi thanh toán.",
    "over_limit": (
        "Phí dịch vụ của hành trình này vượt mức thanh toán tối đa 299.999 ₫ "
        "nên ADORA không tạo đơn. Phí không được giảm hay chia nhỏ để vừa mức này."
    ),
    "already_paid": "Đơn hiện có đã được thanh toán. Bạn có thể xem lại đơn trong tài khoản.",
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
                    ServiceOrder.status.in_(("pending_payment", "manual_review")),
                )
                .order_by(ServiceOrder.created_at.desc(), ServiceOrder.id)
            )
        ).all()
    )


async def payment_access(
    db: AsyncSession, customer: User, settings: Settings, charge_vnd: int | None
) -> PaymentAccess:
    """Evaluate every rule for a NEW payable order. Callers that create one hold the user lock."""
    if customer.status != "active" or customer.email_verified_at is None:
        return access("account_unverified")
    orders = await commercial_orders(db, customer.id)
    evidence = await transfers_by_order(db, orders)
    states = [(order, payment_state(order, evidence[order.id])) for order in orders]
    for wanted, reason in (
        ("manual_review", "payment_in_review"),
        ("pending", "order_in_progress"),
    ):
        for order, state in states:
            if state == wanted:
                return access(reason, order.id)  # type: ignore[arg-type]
    if commercial_account(settings) is None:
        return access("payments_paused")
    if charge_vnd is not None and charge_vnd > MAX_COMMERCIAL_PAYMENT_VND:
        return access("over_limit")
    return access("eligible")


def settlement_blocker(order: ServiceOrder) -> str | None:
    """Apply the existing per-order ceiling at settlement, including staff reconciliation."""
    if order.payment_mode == "sepay_commercial" and (
        order.charge_amount is None or order.charge_amount > MAX_COMMERCIAL_PAYMENT_VND
    ):
        return "over_limit"
    return None


async def lock_customer(db: AsyncSession, owner: UUID) -> None:
    await db.execute(select(User.id).where(User.id == owner).with_for_update(key_share=True))
