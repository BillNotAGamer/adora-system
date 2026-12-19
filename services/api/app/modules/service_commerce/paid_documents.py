"""Immutable document evidence for simulated and SePay service orders."""

import asyncio
import hashlib
import logging
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.models import ServiceBankTransfer, ServiceOrder, ServicePaymentEvent
from app.modules.media.storage import MediaStorageError, get_storage_backend
from app.modules.service_commerce.document_pdf import searchable_pdf
from app.modules.service_commerce.sepay import VIETNAM

logger = logging.getLogger(__name__)


async def archive_pdf(order_id: UUID, kind: str, content: bytes, sha256: str) -> None:
    settings = get_settings()
    if settings.document_storage_provider == "r2" and settings.r2_enabled:
        await get_storage_backend("r2", settings=settings).put_object(
            key=f"{settings.r2_private_prefix}documents/orders/{order_id}/{kind}-{sha256[:16]}.pdf",
            data=content,
            content_type="application/pdf",
            sha256=sha256,
            metadata={"order_id": str(order_id), "document_kind": kind},
        )


async def archive_receipt(order_id: UUID, pdf: bytes) -> None:
    """Attempt the optional R2 copy after the authoritative receipt has committed."""
    try:
        await archive_pdf(order_id, "vietqr-receipt", pdf, hashlib.sha256(pdf).hexdigest())
    except (MediaStorageError, OSError) as exc:
        logger.warning("VietQR receipt archive unavailable (%s)", type(exc).__name__)


def real_receipt_pdf(snapshot: dict[str, Any]) -> bytes:
    return searchable_pdf(
        "ADORA · Biên nhận VietQR",
        [
            ("title", "Biên nhận chuyển khoản VietQR"),
            ("body", "Thanh toán trình diễn bằng tiền thật"),
            ("heading", f"Đã nhận {snapshot['amount_vnd']:,}\u00a0₫".replace(",", ".")),
            ("body", f"Dịch vụ · {snapshot['service_name']}"),
            ("body", f"Mã đơn · {snapshot['order_id']}"),
            ("body", f"Mã giao dịch SePay · {snapshot['transaction_id']}"),
            ("body", f"Thời điểm ngân hàng · {snapshot['timestamp_display']}"),
            (
                "body",
                "Biên nhận này ghi số tiền thực nhận cho buổi trình diễn. "
                "Chi phí hành trình và đặt chỗ nhà cung cấp nằm ngoài giao dịch này.",
            ),
            ("body", "Chứng từ xác nhận nhận tiền. Không phải hóa đơn thuế."),
        ],
        f"sepay:{snapshot['transaction_id']}",
    )


async def paid_evidence(
    db: AsyncSession,
    order: ServiceOrder,
) -> tuple[dict[str, Any], bytes] | None:
    if order.status == "paid_demo":
        from app.modules.service_commerce.simulation import receipt_pdf

        event = await db.scalar(
            select(ServicePaymentEvent).where(
                ServicePaymentEvent.order_id == order.id,
                ServicePaymentEvent.status == "succeeded_demo",
            )
        )
        return (event.snapshot, receipt_pdf(event.snapshot)) if event else None
    if order.status != "paid":
        return None
    transfer = await db.scalar(
        select(ServiceBankTransfer)
        .where(
            ServiceBankTransfer.order_id == order.id, ServiceBankTransfer.disposition == "confirmed"
        )
        .with_for_update()
    )
    if transfer is None or transfer.amount_vnd != order.received_amount:
        return None
    snapshot = {
        "mode": order.payment_mode,
        "order_id": str(order.id),
        "transaction_id": str(transfer.provider_id),
        "journey_id": str(order.journey_id),
        "journey_revision": order.journey_revision,
        "service_name": order.service_snapshot["name"],
        "amount_vnd": transfer.amount_vnd,
        "timestamp": transfer.bank_timestamp.isoformat(),
        "timestamp_display": transfer.bank_timestamp.astimezone(VIETNAM).strftime(
            "%d/%m/%Y %H:%M:%S (UTC+7)"
        ),
    }
    if transfer.receipt_pdf is None:
        pdf = await asyncio.to_thread(real_receipt_pdf, snapshot)
        transfer.receipt_sha256 = hashlib.sha256(pdf).hexdigest()
        transfer.receipt_pdf = pdf
    if hashlib.sha256(transfer.receipt_pdf).hexdigest() != transfer.receipt_sha256:
        raise ValueError("Receipt integrity verification failed")
    return snapshot, transfer.receipt_pdf
