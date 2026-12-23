"""Registration is complete only after the emailed OTP is entered."""

from __future__ import annotations

import json
import tempfile
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domain.models.email_ops import EmailOtpChallenge, EmailOutboxMessage
from app.domain.models.identity import User
from app.modules.identity import router as identity_router
from app.modules.identity.verification import (
    VerificationTicket,
    open_ticket,
    seal_ticket,
    verification_delivery_ready,
)

TICKET = "X-Adora-Verification-Ticket"
MODE = "X-Adora-Email-Delivery-Mode"
FIRST_PASSWORD = "FirstPassword42!"
SECOND_PASSWORD = "SecondPassword42!"


@pytest.fixture
def sink(monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    with tempfile.TemporaryDirectory(prefix="adora-register-sink-") as folder:
        monkeypatch.setenv("ADORA_EMAIL_DELIVERY_MODE", "local_sink")
        monkeypatch.setenv("ADORA_EMAIL_SINK_DIR", folder)
        get_settings.cache_clear()
        yield Path(folder)
    get_settings.cache_clear()


def new_email() -> str:
    return f"register-{uuid4().hex[:12]}@example.com"


def codes(sink: Path, email: str) -> list[str]:
    found = []
    for path in sorted(sink.glob("*.json"), key=lambda item: item.stat().st_mtime_ns):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("recipient_email") == email and payload.get("otp_code"):
            found.append(str(payload["otp_code"]))
    return found


async def register(
    client: httpx.AsyncClient, email: str, password: str = FIRST_PASSWORD
) -> httpx.Response:
    return await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "Minh Anh"},
    )


async def login(client: httpx.AsyncClient, email: str, password: str) -> httpx.Response:
    return await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "client_type": "mobile"},
    )


async def progress(client: httpx.AsyncClient, ticket: str) -> dict[str, object]:
    response = await client.get("/api/v1/auth/verification-status", headers={TICKET: ticket})
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


async def end_cooldown(session: AsyncSession, email: str) -> None:
    user_id = await session.scalar(select(User.id).where(User.email == email))
    await session.execute(
        update(EmailOtpChallenge)
        .where(EmailOtpChallenge.user_id == user_id)
        .values(created_at=datetime.now(UTC) - timedelta(seconds=61))
    )
    await session.commit()


@pytest.mark.asyncio
async def test_unverified_account_opens_only_after_the_code_is_entered(
    api_client: httpx.AsyncClient, sink: Path
) -> None:
    email = new_email()
    created = await register(api_client, email)
    assert created.status_code == 201
    assert (await progress(api_client, created.headers[TICKET]))["status"] == "accepted"

    signed = await login(api_client, email, FIRST_PASSWORD)
    assert signed.json()["user"]["email_verified"] is False
    auth = {"Authorization": f"Bearer {signed.json()['access_token']}"}
    protected = (
        "/api/v1/account/profile",
        "/api/v1/reference-journeys",
        "/api/v1/service-commerce/catalog",
    )
    for path in protected:
        assert (await api_client.get(path, headers=auth)).status_code == 403, path
    # Identity self-service stays available, and the concierge treats the visitor as a guest.
    assert (await api_client.get("/api/v1/auth/me", headers=auth)).status_code == 200
    guest = await api_client.get("/api/v1/concierge/conversations", headers=auth)
    assert guest.status_code == 200 and guest.json() == []

    code = codes(sink, email)[-1]
    wrong = "000000" if code != "000000" else "111111"
    rejected = await api_client.post(
        "/api/v1/auth/verify-email-otp", json={"email": email, "otp_code": wrong}
    )
    assert rejected.status_code == 400
    verified = await api_client.post(
        "/api/v1/auth/verify-email-otp", json={"email": email, "otp_code": code}
    )
    assert verified.status_code == 200
    assert (await progress(api_client, created.headers[TICKET]))["status"] == "verified"
    # The first registration's session and password are untouched by verification.
    for path in protected:
        assert (await api_client.get(path, headers=auth)).status_code == 200, path


@pytest.mark.asyncio
async def test_registering_a_pending_address_again_sends_a_new_code_without_a_duplicate(
    api_client: httpx.AsyncClient, db_session: AsyncSession, sink: Path
) -> None:
    email = new_email()
    await register(api_client, email)
    early = await register(api_client, email, SECOND_PASSWORD)
    assert early.status_code == 409
    assert len(codes(sink, email)) == 1  # the cooldown still applies

    await end_cooldown(db_session, email)
    again = await register(api_client, email, SECOND_PASSWORD)
    assert again.status_code == 409
    assert again.headers[MODE] == "local_sink"
    assert len(codes(sink, email)) == 2
    assert (await progress(api_client, again.headers[TICKET]))["status"] == "accepted"
    count = await db_session.scalar(select(func.count(User.id)).where(User.email == email))
    assert count == 1

    # An unauthenticated request alone never changes the stored password.
    assert (await login(api_client, email, SECOND_PASSWORD)).status_code == 401
    old = await login(api_client, email, FIRST_PASSWORD)
    assert old.status_code == 200

    old_code, new_code = codes(sink, email)
    stale = await api_client.post(
        "/api/v1/auth/verify-email-otp", json={"email": email, "otp_code": old_code}
    )
    assert stale.status_code == 400
    # A resend keeps following the same registration.
    resent = await api_client.post(
        "/api/v1/auth/resend-verification-otp",
        json={"email": email},
        headers={TICKET: again.headers[TICKET]},
    )
    assert resent.status_code == 202
    verified = await api_client.post(
        "/api/v1/auth/verify-email-otp",
        json={"email": email, "otp_code": new_code},
        headers={TICKET: resent.headers[TICKET]},
    )
    assert verified.status_code == 200
    stale_auth = {"Authorization": f"Bearer {old.json()['access_token']}"}
    assert (await api_client.get("/api/v1/auth/me", headers=stale_auth)).status_code == 401
    assert (await login(api_client, email, FIRST_PASSWORD)).status_code == 401
    signed = await login(api_client, email, SECOND_PASSWORD)
    assert signed.json()["user"]["email_verified"] is True


@pytest.mark.asyncio
async def test_verified_account_is_untouched_and_not_disclosed(
    api_client: httpx.AsyncClient, sink: Path
) -> None:
    email = new_email()
    await register(api_client, email)
    await api_client.post(
        "/api/v1/auth/verify-email-otp",
        json={"email": email, "otp_code": codes(sink, email)[-1]},
    )
    again = await register(api_client, email, SECOND_PASSWORD)
    assert again.status_code == 409
    assert (await progress(api_client, again.headers[TICKET]))["status"] == "queued"
    assert len(codes(sink, email)) == 1
    assert (await login(api_client, email, FIRST_PASSWORD)).status_code == 200
    assert (await login(api_client, email, SECOND_PASSWORD)).status_code == 401

    unknown = await api_client.post(
        "/api/v1/auth/resend-verification-otp", json={"email": new_email()}
    )
    assert unknown.status_code == 202
    assert (await progress(api_client, unknown.headers[TICKET]))["status"] == "queued"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("delivery", "age", "expected"),
    [
        ("pending", 5, "queued"),
        ("pending", 120, "failed"),
        ("retry_scheduled", 5, "failed"),
        ("failed", 5, "failed"),
        ("provider_accepted", 5, "accepted"),
        ("provider_accepted", 700, "expired"),
    ],
)
async def test_progress_reports_real_delivery_state(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
    sink: Path,
    delivery: str,
    age: int,
    expected: str,
) -> None:
    ticket = (await register(api_client, new_email())).headers[TICKET]
    opened = open_ticket(get_settings(), ticket)
    assert opened is not None
    await db_session.execute(
        update(EmailOutboxMessage)
        .where(EmailOutboxMessage.otp_challenge_id == opened.challenge_id)
        .values(status=delivery)
    )
    await db_session.execute(
        update(EmailOtpChallenge)
        .where(EmailOtpChallenge.id == opened.challenge_id)
        .values(created_at=datetime.now(UTC) - timedelta(seconds=age))
    )
    await db_session.commit()
    body = await progress(api_client, ticket)
    assert body["status"] == expected
    assert (body["resend_after_seconds"] == 0) is (age > 61)


@pytest.mark.asyncio
async def test_registration_stops_when_real_delivery_is_unavailable(
    api_client: httpx.AsyncClient,
    db_session: AsyncSession,
    sink: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(identity_router, "verification_delivery_ready", lambda _settings: False)
    email = new_email()
    assert (await register(api_client, email)).status_code == 503
    assert await db_session.scalar(select(User.id).where(User.email == email)) is None
    resend = await api_client.post("/api/v1/auth/resend-verification-otp", json={"email": email})
    assert resend.status_code == 503


def test_deployed_environments_require_operational_delivery() -> None:
    base = get_settings()

    def ready(**values: object) -> bool:
        return verification_delivery_ready(base.model_copy(update=values))

    live = {"environment": "production", "email_delivery_mode": "brevo"}
    assert ready(**live, email_operational_enabled=True)
    assert not ready(**live, email_operational_enabled=False)
    assert not ready(environment="production", email_delivery_mode="local_sink")
    assert ready(environment="test", email_delivery_mode="local_sink")


def test_ticket_is_sealed_and_expires() -> None:
    settings: Settings = get_settings()
    now = datetime.now(UTC)
    raw = seal_ticket(settings, VerificationTicket(uuid4(), uuid4(), now, "hash-value", "Minh"))
    assert "hash-value" not in raw
    assert open_ticket(settings, raw) is not None
    assert open_ticket(settings, raw[:-4] + "AAAA") is None
    assert open_ticket(settings, "not-a-ticket") is None
    old = VerificationTicket(uuid4(), uuid4(), now - timedelta(hours=25))
    assert open_ticket(settings, seal_ticket(settings, old)) is None
