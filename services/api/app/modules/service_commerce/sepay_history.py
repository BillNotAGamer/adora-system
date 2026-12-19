"""Read-only comparison of SePay's own transaction history with the ADORA ledger.

Uses SePay API v2 (`GET /v2/transactions`, Bearer token), which needs a token the owner creates in
their SePay account. The history API numbers transactions differently from webhooks, so a missing
transfer is reported rather than inserted: staff resend its webhook from SePay, and the normal
authenticated path records it once.
"""

from datetime import datetime
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from app.core.config import Settings
from app.modules.service_commerce.sepay import VIETNAM

HISTORY_URL = "https://userapi.sepay.vn/v2/transactions"
PAGE_SIZE = 100
MAX_PAGES = 5


class HistoryUnavailable(RuntimeError):
    pass


class HistoryTransaction(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(max_length=100)
    transaction_date: str = Field(max_length=40)
    account_number: str = Field(max_length=34)
    amount_in: int = Field(ge=0)
    transaction_content: str | None = Field(default="", max_length=4096)
    reference_number: str | None = Field(default=None, max_length=160)
    webhook_success: int | None = None


_rows = TypeAdapter(list[HistoryTransaction])


async def incoming_history(
    settings: Settings,
    start: datetime,
    end: datetime,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[list[HistoryTransaction], bool]:
    """Incoming transfers on the configured account, and whether the whole window was read."""
    token = settings.sepay_api_token.get_secret_value()
    if not token:
        raise HistoryUnavailable("token_missing")
    found: list[HistoryTransaction] = []
    async with httpx.AsyncClient(timeout=10, follow_redirects=False, transport=transport) as client:
        for page in range(1, MAX_PAGES + 1):
            try:
                response = await client.get(
                    HISTORY_URL,
                    params={
                        "transfer_type": "in",
                        "transaction_date_from": _vietnam(start),
                        "transaction_date_to": _vietnam(end),
                        "per_page": PAGE_SIZE,
                        "page": page,
                    },
                    headers={"Authorization": f"Bearer {token}"},
                )
                if response.status_code != 200:
                    raise HistoryUnavailable(f"http_{response.status_code}")
                document: dict[str, Any] = response.json()
                rows = _rows.validate_python(document["data"])
                more = bool(document["meta"]["pagination"]["has_more"])
            except (httpx.HTTPError, ValidationError, ValueError, KeyError, TypeError) as exc:
                raise HistoryUnavailable(type(exc).__name__) from None
            found += [row for row in rows if row.account_number == settings.sepay_account_number]
            if not more:
                return found, True
    return found, False


def _vietnam(value: datetime) -> str:
    return value.astimezone(VIETNAM).strftime("%Y-%m-%d %H:%M:%S")
