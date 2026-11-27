"""The customer demo is restricted to an attested local disposable database."""

import hmac
import os

from fastapi import Header, HTTPException

from app.core.config import get_settings
from app.infrastructure.database import engine
from app.infrastructure.database_safety import attest_disposable, validate_local_target


async def local_customer_target() -> None:
    settings = get_settings()
    if settings.environment not in {"development", "test"} or not settings.demo_reference_enabled:
        raise HTTPException(404, "Local customer demo disabled")
    try:
        validate_local_target(settings.database_url)
        async with engine.connect() as connection:
            await connection.run_sync(attest_disposable)
    except Exception:
        raise HTTPException(503, "Attested local identity store unavailable") from None


async def runtime_proof(x_adora_local_attestation: str = Header(default="")) -> dict[str, bool]:
    token = os.environ.get("ADORA_DISPOSABLE_TOKEN", "")
    if not token or not hmac.compare_digest(token, x_adora_local_attestation):
        raise HTTPException(403, "Local runtime proof required")
    await local_customer_target()
    return {"local_disposable": True}
