"""Local development email delivery sink for verification and account recovery.

Writes structured JSON mail envelopes to a configured directory outside the Git
repository. Never exposes raw tokens over HTTP endpoints or standard logs.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from urllib.parse import quote
from uuid import uuid4

from app.core.config import REPOSITORY_ROOT, Settings

logger = logging.getLogger(__name__)

EmailPurpose = Literal["email_verification", "password_reset"]


@dataclass(frozen=True)
class DispatchedEmail:
    message_id: str
    purpose: EmailPurpose
    delivery_mode: str
    delivered: bool


def _safe_sink_directory(settings: Settings) -> Path | None:
    if settings.email_delivery_mode != "local_sink":
        return None
    if settings.email_sink_dir is None:
        return None
    resolved_sink = settings.email_sink_dir.resolve()
    resolved_repo = REPOSITORY_ROOT.resolve()
    if resolved_sink == resolved_repo or resolved_repo in resolved_sink.parents:
        logger.warning("Refusing to write email sink envelope inside repository root")
        return None
    return resolved_sink


def build_action_url(settings: Settings, purpose: EmailPurpose, raw_token: str) -> str:
    route = "/verify-email" if purpose == "email_verification" else "/reset-password"
    encoded = quote(raw_token, safe="")
    return f"{settings.public_web_origin.rstrip('/')}{route}?token={encoded}"


def dispatch_account_email(
    settings: Settings,
    *,
    purpose: EmailPurpose,
    recipient_email: str,
    recipient_name: str,
    raw_token: str,
    expires_at: datetime,
) -> DispatchedEmail:
    """Persist an out-of-band verification or password-reset envelope to local sink."""
    message_id = uuid4().hex
    sink_dir = _safe_sink_directory(settings)
    if sink_dir is None:
        return DispatchedEmail(
            message_id=message_id,
            purpose=purpose,
            delivery_mode=settings.email_delivery_mode,
            delivered=False,
        )

    now = datetime.now(UTC)
    action_url = build_action_url(settings, purpose, raw_token)
    if purpose == "email_verification":
        subject = "ADORA — Xác minh địa chỉ email thành viên"
        body_text = (
            f"Xin chào {recipient_name},\n\n"
            "Vui lòng mở liên kết một lần dưới đây để xác minh địa chỉ email thành viên ADORA "
            f"(hiệu lực đến {expires_at.isoformat()}):\n{action_url}\n\n"
            "Nếu bạn không yêu cầu đăng ký, hãy bỏ qua thư này."
        )
    else:
        subject = "ADORA — Khôi phục mật khẩu tài khoản"
        body_text = (
            f"Xin chào {recipient_name},\n\n"
            "Chúng tôi nhận được yêu cầu đặt lại mật khẩu tài khoản ADORA của bạn. "
            f"Liên kết chỉ dùng một lần và hết hạn lúc {expires_at.isoformat()}:\n{action_url}\n\n"
            "Nếu bạn không thực hiện yêu cầu này, tài khoản của bạn vẫn an toàn "
            "và bạn có thể bỏ qua thư này."
        )

    envelope = {
        "message_id": message_id,
        "delivery_mode": "local_sink",
        "purpose": purpose,
        "recipient_email": recipient_email,
        "recipient_name": recipient_name,
        "subject": subject,
        "action_url": action_url,
        "body_text": body_text,
        "token_hash_prefix": hashlib.sha256(raw_token.encode("utf-8")).hexdigest()[:12],
        "created_at_utc": now.isoformat(),
        "expires_at_utc": expires_at.isoformat(),
    }

    sink_dir.mkdir(parents=True, exist_ok=True)
    stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
    final_path = sink_dir / f"{stamp}_{purpose}_{message_id[:12]}.json"
    temp_path = sink_dir / f".{final_path.name}.tmp"
    temp_path.write_text(
        json.dumps(envelope, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temp_path, final_path)

    logger.info(
        "Dispatched local_sink account email",
        extra={
            "message_id": message_id,
            "purpose": purpose,
            "delivery_mode": "local_sink",
        },
    )
    return DispatchedEmail(
        message_id=message_id,
        purpose=purpose,
        delivery_mode="local_sink",
        delivered=True,
    )
