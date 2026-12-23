"""Visitor identity, abuse limits, durable refusals and guest retention."""

import asyncio
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.middleware import OriginAuthMiddleware, RequestContextMiddleware
from app.domain.models.atelier import AtelierMessage, AtelierSession
from app.domain.models.discovery_survey import DiscoverySurvey
from app.domain.models.email_ops import EmailOtpChallenge, EmailOutboxMessage
from app.domain.models.governance import AuditLog
from app.domain.models.identity import AuthActionToken, RefreshSession, User, UserRole
from app.domain.models.service_payment import ServiceBankTransfer
from app.infrastructure import rate_limit
from app.infrastructure.guest_retention import count_expired, purge_expired
from app.infrastructure.rate_limit import AuthRateLimiter, RateLimitExceeded, RateLimitUnavailable
from app.modules.admin.auth_router import CONCURRENT_REFRESH_SECONDS
from app.modules.identity import router as identity_router
from app.modules.identity import security
from app.modules.identity.security import hash_password, hash_refresh_token

SECRET = "ops-hardening-origin-secret-0123456789abcdef"
PASSWORD = "CorrectHorse9!Battery"


@pytest.fixture
def origin_app(monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    monkeypatch.setenv("ADORA_ORIGIN_AUTH_REQUIRED", "true")
    monkeypatch.setenv("ADORA_ORIGIN_AUTH_SECRET", SECRET)
    get_settings.cache_clear()
    application = FastAPI()
    application.add_middleware(OriginAuthMiddleware)
    application.add_middleware(RequestContextMiddleware)

    @application.get("/who")
    async def who(request: Request) -> dict[str, str]:
        assert request.client is not None
        return {"ip": request.client.host, "request_id": request.state.request_id}

    yield application
    monkeypatch.undo()
    get_settings.cache_clear()


async def _who(application: FastAPI, headers: dict[str, str]) -> httpx.Response:
    transport = httpx.ASGITransport(app=application, client=("10.9.9.9", 1))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/who", headers=headers)


async def test_client_ip_is_taken_only_from_the_authenticated_web_channel(
    origin_app: FastAPI,
) -> None:
    spoofed = {"X-Adora-Client-IP": "203.0.113.9", "X-Forwarded-For": "203.0.113.9"}
    assert (await _who(origin_app, spoofed)).status_code == 403
    assert (
        await _who(origin_app, {**spoofed, "X-Adora-Origin-Token": "x" * 44})
    ).status_code == 403

    token = {"X-Adora-Origin-Token": SECRET}
    assert (await _who(origin_app, {**token, **spoofed})).json()["ip"] == "203.0.113.9"
    # X-Forwarded-For alone is never believed, and an unusable value falls back to the peer.
    assert (await _who(origin_app, {**token, "X-Forwarded-For": "1.2.3.4"})).json()[
        "ip"
    ] == "10.9.9.9"
    assert (await _who(origin_app, {**token, "X-Adora-Client-IP": "not-an-ip"})).json()[
        "ip"
    ] == "10.9.9.9"
    # Addresses of one IPv6 subscriber share a single allowance.
    assert (
        await _who(origin_app, {**token, "X-Adora-Client-IP": "2001:db8:1:2:3:4:5:6"})
    ).json()["ip"] == "2001:db8:1:2::"


async def test_request_id_is_bounded(origin_app: FastAPI) -> None:
    token = {"X-Adora-Origin-Token": SECRET}
    kept = await _who(origin_app, {**token, "X-Request-ID": "web-123"})
    assert kept.json()["request_id"] == kept.headers["x-request-id"] == "web-123"
    replaced = await _who(origin_app, {**token, "X-Request-ID": "a b" * 200})
    assert len(replaced.headers["x-request-id"]) == 36


async def test_password_hashing_leaves_the_event_loop_responsive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    running = peak = 0

    def slow(password: str, password_hash: str) -> bool:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        time.sleep(0.1)
        running -= 1
        return True

    monkeypatch.setattr(security, "verify_password", slow)
    checks = asyncio.gather(*(security.verify_password_async("x", "hash") for _ in range(6)))
    ticks = 0
    while not checks.done():
        await asyncio.sleep(0.01)
        ticks += 1
    assert all(await checks)
    assert ticks >= 10, "other requests must keep running while passwords are checked"
    assert peak <= 2
    # An unknown account is checked too, and never succeeds.
    assert await security.verify_password_async("x", None) is False


class _FakeLimiter:
    calls: list[tuple[str, str, int, int | None]] = []
    failure: Exception | None = None

    def __init__(self, settings: object = None) -> None:
        pass

    async def consume(
        self, action: str, subject: str, limit: int, *, window_seconds: int | None = None
    ) -> None:
        self.calls.append((action, subject, limit, window_seconds))
        if self.failure is not None:
            raise self.failure


@pytest.mark.parametrize(
    ("failure", "status"),
    [(RateLimitExceeded(retry_after=7), 429), (RateLimitUnavailable("down"), 503)],
)
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/smart-travel/compose",
        "/api/v1/smart-travel/recommend",
        "/api/v1/demo-planning/preview",
        "/api/v1/discovery-surveys",
        f"/api/v1/discovery-surveys/{uuid4()}/confirm-and-compose",
    ],
)
async def test_expensive_anonymous_endpoints_are_limited_and_fail_closed(
    monkeypatch: pytest.MonkeyPatch, path: str, failure: Exception, status: int
) -> None:
    from app.main import app

    monkeypatch.setattr(_FakeLimiter, "failure", failure)
    monkeypatch.setattr(rate_limit, "AuthRateLimiter", _FakeLimiter)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(path, json={})
    assert response.status_code == status
    assert response.json()["error"]["details"]["message_vi"]


async def test_reading_is_not_counted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rate_limit, "AuthRateLimiter", _FakeLimiter)
    monkeypatch.setattr(_FakeLimiter, "failure", RateLimitExceeded(retry_after=1))
    request = Request({"type": "http", "method": "GET", "headers": [], "path": "/"})
    await rate_limit.limit_anonymous_compute(request)


async def test_limiter_accepts_a_daily_window() -> None:
    subject = uuid4().hex
    limiter = AuthRateLimiter()
    await limiter.consume("ops-test-day", subject, 1, window_seconds=86_400)
    with pytest.raises(RateLimitExceeded) as refused:
        await limiter.consume("ops-test-day", subject, 1, window_seconds=86_400)
    assert refused.value.retry_after > 80_000


async def _user(session: AsyncSession, *, verified: bool, staff: bool = False) -> User:
    user = User(
        email=f"{uuid4().hex}@example.com",
        password_hash=hash_password(PASSWORD),
        display_name="Ops Test",
        status="active",
        email_verified_at=datetime.now(UTC) if verified else None,
    )
    user.roles.append(UserRole(role="admin" if staff else "traveler"))
    session.add(user)
    await session.commit()
    return user


async def test_resend_cooldown_holds_on_every_path(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    user = await _user(db_session, verified=False)

    async def codes() -> int:
        return int(
            await db_session.scalar(
                select(func.count())
                .select_from(EmailOtpChallenge)
                .where(EmailOtpChallenge.user_id == user.id)
            )
            or 0
        )

    notices = set()
    for path in ("resend-verification", "resend-verification", "resend-verification-otp"):
        response = await api_client.post(f"/api/v1/auth/{path}", json={"email": user.email})
        assert response.status_code == 202
        if path == "resend-verification":
            notices.add(response.text)
    assert await codes() == 1
    unknown = await api_client.post(
        "/api/v1/auth/resend-verification", json={"email": f"{uuid4().hex}@example.com"}
    )
    assert unknown.status_code == 202
    assert notices == {unknown.text}, "the answer must not reveal whether an account exists"


async def test_password_reset_emails_have_a_cooldown(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    user = await _user(db_session, verified=True)
    for _ in range(3):
        response = await api_client.post(
            "/api/v1/auth/forgot-password", json={"email": user.email}
        )
        assert response.status_code == 202
    sent = await db_session.scalar(
        select(func.count())
        .select_from(AuthActionToken)
        .where(AuthActionToken.user_id == user.id, AuthActionToken.revoked_at.is_(None))
    )
    assert sent == 1


async def test_daily_email_ceiling_is_the_same_for_any_address(
    api_client: httpx.AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "identity_email_daily_per_address", 2)
    known = await _user(db_session, verified=False)
    for email in (known.email, f"{uuid4().hex}@example.com"):
        codes = [
            (
                await api_client.post("/api/v1/auth/resend-verification", json={"email": email})
            ).status_code
            for _ in range(3)
        ]
        assert codes == [202, 202, 429]


async def _events(session: AsyncSession, action: str, entity: object) -> list[AuditLog]:
    return list(
        (
            await session.scalars(
                select(AuditLog).where(AuditLog.action == action, AuditLog.entity_id == entity)
            )
        ).all()
    )


async def test_refused_admin_sign_in_is_recorded(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    staff = await _user(db_session, verified=True, staff=True)
    traveler = await _user(db_session, verified=True)
    wrong = await api_client.post(
        "/api/v1/admin/auth/login",
        json={"email": staff.email, "password": "not-the-password"},
        headers={"X-Request-ID": "ops-audit-1"},
    )
    assert wrong.status_code == 401
    [event] = await _events(db_session, "admin.login_failed", staff.id)
    assert event.event_metadata["request_id"] == "ops-audit-1"
    assert event.event_metadata["reason"] == "invalid_credentials"
    assert "not-the-password" not in str(event.event_metadata)

    refused = await api_client.post(
        "/api/v1/admin/auth/login", json={"email": traveler.email, "password": PASSWORD}
    )
    assert refused.status_code == 403
    [event] = await _events(db_session, "admin.login_rejected", traveler.id)
    assert event.event_metadata["reason"] == "not_authorized_staff"


@pytest.mark.parametrize("seconds_ago", [1, CONCURRENT_REFRESH_SECONDS + 30])
async def test_spent_admin_token_ends_sessions_only_when_replayed_later(
    api_client: httpx.AsyncClient, db_session: AsyncSession, seconds_ago: int
) -> None:
    staff = await _user(db_session, verified=True, staff=True)
    now = datetime.now(UTC)
    spent = RefreshSession(
        user_id=staff.id,
        token_hash=hash_refresh_token("spent-" + staff.email),
        expires_at=now + timedelta(days=1),
        revoked_at=now - timedelta(seconds=seconds_ago),
        session_scope="admin",
    )
    live = RefreshSession(
        user_id=staff.id,
        token_hash=hash_refresh_token("live-" + staff.email),
        expires_at=now + timedelta(days=1),
        session_scope="admin",
    )
    db_session.add_all([spent, live])
    await db_session.commit()
    response = await api_client.post(
        "/api/v1/admin/auth/refresh",
        json={"refresh_token": "spent-" + staff.email, "client_type": "api"},
    )
    assert response.status_code == 401
    await db_session.refresh(live)
    theft = seconds_ago > CONCURRENT_REFRESH_SECONDS
    assert (live.revoked_at is not None) is theft
    action = "admin.refresh_reuse_detected" if theft else "admin.refresh_concurrent"
    assert len(await _events(db_session, action, spent.id)) == 1


async def test_failed_password_change_is_recorded(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    user = await _user(db_session, verified=True)
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": PASSWORD, "client_type": "mobile"},
    )
    response = await api_client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "wrong-Password9!", "new_password": "AnotherHorse9!Battery"},
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert response.status_code == 401
    assert len(await _events(db_session, "identity.password_change_failed", user.id)) == 1


async def test_retention_removes_only_expired_guest_rows(db_session: AsyncSession) -> None:
    owner = await _user(db_session, verified=True)
    now = datetime.now(UTC)
    created = now - timedelta(days=30)
    baseline = await count_expired(db_session, now=now)
    await db_session.commit()

    def conversation(*, guest: bool, expires: datetime) -> AtelierSession:
        return AtelierSession(
            user_id=None if guest else owner.id,
            guest_token_hash=hash_refresh_token(uuid4().hex) if guest else None,
            phase="discovery",
            preferences={},
            created_at=created,
            updated_at=created,
            expires_at=expires,
        )

    old = now - timedelta(days=3)
    expired = conversation(guest=True, expires=old)
    kept = [
        conversation(guest=False, expires=old),
        conversation(guest=True, expires=now - timedelta(hours=2)),
        conversation(guest=True, expires=now + timedelta(days=1)),
        conversation(guest=True, expires=old),
    ]
    db_session.add_all([expired, *kept])
    await db_session.flush()
    db_session.add(
        AtelierMessage(
            session_id=expired.id,
            seq_no=1,
            role="user",
            content="xin chào",
            provenance="user_input",
            request_key=uuid4().hex,
        )
    )

    def survey(**values: object) -> DiscoverySurvey:
        guest = values.get("user_id") is None
        return DiscoverySurvey(
            guest_token_hash=hash_refresh_token(uuid4().hex) if guest else None,
            created_at=created,
            updated_at=created,
            **values,
        )

    gone = survey(expires_at=old, composed_conversation_id=expired.id)
    owned = survey(expires_at=old, user_id=owner.id, composed_conversation_id=kept[3].id)
    fresh = survey(expires_at=now + timedelta(days=1))
    db_session.add_all([gone, owned, fresh])
    await db_session.commit()
    identifiers = {
        "expired": (expired.id, gone.id),
        "kept": ({row.id for row in kept}, {owned.id, fresh.id}),
    }

    assert await count_expired(db_session, now=now) == {
        "surveys": baseline["surveys"] + 1,
        "conversations": baseline["conversations"] + 1,
    }
    await db_session.commit()
    await purge_expired(db_session, now=now, limit=1000)
    db_session.expire_all()
    assert await db_session.get(AtelierSession, identifiers["expired"][0]) is None
    assert await db_session.get(DiscoverySurvey, identifiers["expired"][1]) is None
    conversations, surveys = identifiers["kept"]
    for identifier in conversations:
        assert await db_session.get(AtelierSession, identifier) is not None
    for identifier in surveys:
        assert await db_session.get(DiscoverySurvey, identifier) is not None


async def test_attention_counts_recent_unreconciled_work(
    api_client: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    async def counts() -> dict[str, int]:
        response = await api_client.get("/api/v1/attention")
        assert response.status_code == 200
        body: dict[str, int] = response.json()
        assert set(body) == {"window_days", "transfers_not_confirmed", "emails_failed"}
        return body

    def transfer(provider_id: int, created: datetime) -> ServiceBankTransfer:
        return ServiceBankTransfer(
            provider_id=provider_id,
            amount_vnd=10_000,
            bank_timestamp=created,
            bank_reference="",
            receiving_account_sha256="0" * 64,
            fingerprint=uuid4().hex,
            disposition="unmatched",
            created_at=created,
        )

    def email(status: str) -> EmailOutboxMessage:
        return EmailOutboxMessage(
            logical_key=uuid4().hex,
            category="password_reset",
            template_code="password_reset",
            template_version="v1",
            recipient_email_masked="k***@example.com",
            recipient_email_hash="0" * 64,
            recipient_name="Khách",
            subject="ADORA",
            status=status,
        )

    before = await counts()
    now = datetime.now(UTC)
    first = 9_000_000_000 + uuid4().int % 1_000_000_000
    db_session.add_all([transfer(first, now), transfer(first + 1, now - timedelta(days=8))])
    db_session.add_all([email("failed"), email("uncertain_delivery"), email("delivered")])
    await db_session.commit()
    after = await counts()
    assert after["transfers_not_confirmed"] == before["transfers_not_confirmed"] + 1
    assert after["emails_failed"] == before["emails_failed"] + 2


def test_no_path_can_skip_the_cooldown() -> None:
    assert "enforce_cooldown" not in Path(identity_router.__file__).read_text(encoding="utf-8")
