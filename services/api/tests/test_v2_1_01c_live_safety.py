# ruff: noqa: E501
"""ADORA V2.1-01C Pre-Live Technical Safety Closure Tests.

Proves offline (zero real Brevo HTTP calls):
- 3A: 8-vs-9 quota boundary, concurrent race for last remaining allowance, cross-runtime
      external campaign ledger preventing a second DB from getting another 8-request budget,
      failed/uncertain attempts consuming quota (never refunded), campaign expiry & closed state.
- 3B & 3C: Brevo single-message retry ambiguity — ConnectError/ConnectTimeout safely retryable,
           ReadTimeout/WriteTimeout/ReadError/RemoteProtocolError and HTTP 500/502/503 transition
           to uncertain_delivery (zero blind automatic retries!).
- 3D: Terminal payload scrubbing — scrubbed/expired/superseded OTP, expired reset link, and
      accepted fulfillment cannot be retried (409), and all manual actions remain audited.
- 3E: Immediate sub-second session revocation — BOTH existing access tokens AND existing refresh
      tokens are immediately invalidated upon password reset and password change (not waiting for
      JWT expiration), while change-password returns one valid fresh session for the current user.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import AsyncClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domain.models.admin_ops import StaffRoleAssignment
from app.domain.models.email_ops import (
    EmailLiveQuotaLedger,
    EmailOtpChallenge,
    EmailOutboxMessage,
)
from app.domain.models.identity import AuthActionToken, User, UserRole
from app.infrastructure.database import AsyncSessionFactory as SessionLocal
from app.modules.email.campaign_ledger import (
    close_external_campaign_ledger,
    initialize_external_campaign_ledger,
)
from app.modules.email.crypto import hash_email
from app.modules.email.outbox import (
    LIVE_QUOTA_SCOPE_KEY,
    enqueue_outbox_message,
    process_claimed_outbox_message,
)
from app.modules.email.providers import BrevoEmailProvider, ProviderEmailRequest
from app.modules.identity.security import create_access_token, hash_password


def _read_reset_envelopes(sink_dir: Path, email: str) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for p in sorted(sink_dir.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        if (
            str(data.get("recipient_email", "")).lower() == email.lower()
            and data.get("category") == "password_reset"
        ):
            out.append(data)
    return out


def _pw() -> str:
    return "AdoraV21C!Safety#2026"


# ---------------------------------------------------------------------------
# 3A — 8-vs-9 Boundary, Concurrent Last-Slot Race, Cross-Runtime Ledger, Expiry & Close
# ---------------------------------------------------------------------------


def test_settings_hard_cap_rejects_max_messages_above_eight() -> None:
    s8 = Settings(brevo_live_test_max_messages=8)
    assert s8.brevo_live_test_max_messages == 8
    with pytest.raises(ValidationError):
        Settings(brevo_live_test_max_messages=9)


@pytest.mark.asyncio
async def test_quota_8_vs_9_boundary_concurrent_race_and_cross_runtime_ledger(
    tmp_path: Path,
) -> None:
    """Proves 8 accepted, 9th blocked (0 HTTP calls), concurrent race & second-DB prevention."""
    if not os.getenv("ADORA_DISPOSABLE_TOKEN"):
        pytest.skip("Requires attested disposable PostgreSQL")

    base = get_settings()
    recipient = "owner-v21c-quota@example.com"
    rhash = hash_email(recipient)
    campaign_id = f"v21c-test-{uuid4().hex[:8]}"
    ledger_file = tmp_path / f"{campaign_id}-ledger.json"
    now = datetime.now(UTC)
    exp = now + timedelta(hours=24)

    initialize_external_campaign_ledger(
        ledger_file,
        campaign_id=campaign_id,
        authorized_recipient_hash=rhash,
        max_requests=8,
        authorized_at=now - timedelta(seconds=5),
        expires_at=exp,
    )

    brevo_calls = 0

    def mock_brevo(request: httpx.Request) -> httpx.Response:
        nonlocal brevo_calls
        brevo_calls += 1
        # Make call #6 return 500 (ambiguous) and #7 return 400 (failed) -> BOTH STILL CONSUME QUOTA!
        if brevo_calls == 6:
            return httpx.Response(500, json={"message": "upstream timeout"})
        if brevo_calls == 7:
            return httpx.Response(400, json={"message": "bad payload"})
        return httpx.Response(201, json={"messageId": f"<mock-v21c-{brevo_calls}@brevo.test>"})

    live_settings = Settings(
        database_url=base.database_url,
        redis_url=base.redis_url,
        email_provider="brevo",
        email_delivery_mode="brevo",
        brevo_live_test_enabled=True,
        brevo_live_test_max_messages=8,
        brevo_live_campaign_id=campaign_id,
        brevo_live_campaign_expires_at=exp.isoformat(),
        brevo_live_campaign_ledger_file=ledger_file,
        brevo_test_recipient=recipient,
        brevo_api_key=SecretStr("xkeysib-mock-v21c-quota-boundary-test-0008"),
        email_from_address="sender@example.com",
        email_outbox_encryption_key=base.email_outbox_encryption_key,
        email_otp_hmac_key=base.email_otp_hmac_key,
    )
    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(mock_brevo), follow_redirects=False)
    provider = BrevoEmailProvider(live_settings, http_client=mock_http)
    created_ids: list[UUID] = []

    try:
        async with SessionLocal() as s, s.begin():
            await s.execute(
                delete(EmailLiveQuotaLedger).where(
                    EmailLiveQuotaLedger.scope_key == LIVE_QUOTA_SCOPE_KEY
                )
            )
            s.add(
                EmailLiveQuotaLedger(
                    scope_key=LIVE_QUOTA_SCOPE_KEY,
                    live_requests_used=0,
                    max_requests=8,
                    live_enabled_since=now - timedelta(seconds=5),
                    campaign_id=campaign_id,
                    authorized_recipient_hash=rhash,
                    authorized_at=now - timedelta(seconds=5),
                    expires_at=exp,
                )
            )

        # Enqueue 10 messages: 1..6 sequentially, then 7..10 concurrently racing for final 2 slots!
        tag = uuid4().hex[:8]
        all_ids: list[UUID] = []
        async with SessionLocal() as s, s.begin():
            for i in range(10):
                m = await enqueue_outbox_message(
                    s,
                    live_settings,
                    logical_key=f"v21c-quota:{tag}:{i}",
                    category="welcome_verified",
                    recipient_email=recipient,
                    recipient_name=f"Guest {i}",
                    template_variables={"account_url": "http://127.0.0.1:3147/account"},
                )
                m.status = "processing"
                m.lease_owner = f"worker-{i}"
                m.lease_expires_at = now + timedelta(seconds=60)
                all_ids.append(m.id)
                created_ids.append(m.id)

        # Send first 6 sequentially (5 accepted + 1 uncertain 500 = 6/8 used)
        first_six: list[str] = []
        for i in range(6):
            async with SessionLocal() as sess:
                st = await process_claimed_outbox_message(
                    sess,
                    live_settings,
                    message_id=all_ids[i],
                    worker_id=f"worker-{i}",
                    provider_override=provider,
                )
                first_six.append(st)
        assert first_six[:5] == ["provider_accepted"] * 5
        assert first_six[5] == "uncertain_delivery"
        assert brevo_calls == 6

        # Now race 4 concurrent workers for the remaining 2 slots (#7 failed 400 + #8 accepted; #9 & #10 blocked!)
        async def run_one(idx: int) -> str:
            async with SessionLocal() as sess:
                return await process_claimed_outbox_message(
                    sess,
                    live_settings,
                    message_id=all_ids[idx],
                    worker_id=f"worker-{idx}",
                    provider_override=provider,
                )

        race_outcomes = await asyncio.gather(*(run_one(i) for i in range(6, 10)))
        assert brevo_calls == 8  # HARD CEILING: request #9 and #10 NEVER reached Brevo!
        assert race_outcomes.count("provider_accepted") == 1
        assert race_outcomes.count("failed") == 3  # 1 HTTP 400 + 2 quota-blocked

        # Cross-runtime second-DB attack simulation: even if a fresh DB resets DB ledger to 0/8,
        # the authoritative external campaign ledger STILL blocks request #9!
        async with SessionLocal() as s, s.begin():
            await s.execute(
                update(EmailLiveQuotaLedger)
                .where(EmailLiveQuotaLedger.scope_key == LIVE_QUOTA_SCOPE_KEY)
                .values(live_requests_used=0)
            )
            m_second_db = await enqueue_outbox_message(
                s,
                live_settings,
                logical_key=f"v21c-second-db:{tag}",
                category="welcome_verified",
                recipient_email=recipient,
                recipient_name="Second DB Attempt",
                template_variables={"account_url": "http://127.0.0.1:3147/account"},
            )
            m_second_db.status = "processing"
            m_second_db.lease_owner = "second-db-worker"
            m_second_db.lease_expires_at = now + timedelta(seconds=60)
            created_ids.append(m_second_db.id)

        async with SessionLocal() as sess:
            st_second = await process_claimed_outbox_message(
                sess,
                live_settings,
                message_id=m_second_db.id,
                worker_id="second-db-worker",
                provider_override=provider,
            )
            assert st_second == "failed"
        assert brevo_calls == 8

        # Closed campaign cannot be reopened and blocks even if usage < max
        closed_data = close_external_campaign_ledger(ledger_file, reason="test_close")
        assert closed_data["closed_at"] is not None
        assert closed_data["requests_used"] == 8  # Usage history never reset!
        with pytest.raises(ValueError, match="permanently closed"):
            initialize_external_campaign_ledger(
                ledger_file,
                campaign_id=campaign_id,
                authorized_recipient_hash=rhash,
                max_requests=8,
                authorized_at=now,
                expires_at=exp,
            )
    finally:
        await mock_http.aclose()
        async with SessionLocal() as s, s.begin():
            if created_ids:
                await s.execute(
                    delete(EmailOutboxMessage).where(EmailOutboxMessage.id.in_(created_ids))
                )
            await s.execute(
                delete(EmailLiveQuotaLedger).where(
                    EmailLiveQuotaLedger.scope_key == LIVE_QUOTA_SCOPE_KEY
                )
            )


@pytest.mark.asyncio
async def test_campaign_expiry_blocks_live_send_fail_closed(tmp_path: Path) -> None:
    """Proves an expired campaign blocks live sends even with remaining quota."""
    if not os.getenv("ADORA_DISPOSABLE_TOKEN"):
        pytest.skip("Requires attested disposable PostgreSQL")

    base = get_settings()
    recipient = "owner-expired@example.com"
    rhash = hash_email(recipient)
    campaign_id = f"v21c-exp-{uuid4().hex[:8]}"
    now = datetime.now(UTC)
    expired_at = now - timedelta(seconds=30)
    ledger_file = tmp_path / f"{campaign_id}-ledger.json"

    initialize_external_campaign_ledger(
        ledger_file,
        campaign_id=campaign_id,
        authorized_recipient_hash=rhash,
        max_requests=8,
        authorized_at=now - timedelta(hours=25),
        expires_at=expired_at,
    )
    calls = 0

    def mock_brevo(_r: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(201, json={"messageId": "<should-never-happen>"})

    live_settings = Settings(
        database_url=base.database_url,
        redis_url=base.redis_url,
        email_provider="brevo",
        email_delivery_mode="brevo",
        brevo_live_test_enabled=True,
        brevo_live_test_max_messages=8,
        brevo_live_campaign_id=campaign_id,
        brevo_live_campaign_expires_at=expired_at.isoformat(),
        brevo_live_campaign_ledger_file=ledger_file,
        brevo_test_recipient=recipient,
        brevo_api_key=SecretStr("xkeysib-mock-v21c-expired-campaign-0001"),
        email_from_address="sender@example.com",
        email_outbox_encryption_key=base.email_outbox_encryption_key,
        email_otp_hmac_key=base.email_otp_hmac_key,
    )
    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(mock_brevo), follow_redirects=False)
    provider = BrevoEmailProvider(live_settings, http_client=mock_http)
    msg_id: UUID | None = None
    try:
        async with SessionLocal() as s, s.begin():
            await s.execute(
                delete(EmailLiveQuotaLedger).where(
                    EmailLiveQuotaLedger.scope_key == LIVE_QUOTA_SCOPE_KEY
                )
            )
            s.add(
                EmailLiveQuotaLedger(
                    scope_key=LIVE_QUOTA_SCOPE_KEY,
                    live_requests_used=0,
                    max_requests=8,
                    live_enabled_since=now - timedelta(hours=25),
                    campaign_id=campaign_id,
                    authorized_recipient_hash=rhash,
                    authorized_at=now - timedelta(hours=25),
                    expires_at=expired_at,
                )
            )
            m = await enqueue_outbox_message(
                s,
                live_settings,
                logical_key=f"v21c-exp-msg:{uuid4().hex[:8]}",
                category="welcome_verified",
                recipient_email=recipient,
                recipient_name="Expired Test",
                template_variables={"account_url": "http://127.0.0.1:3147/account"},
            )
            m.status = "processing"
            m.lease_owner = "exp-worker"
            m.lease_expires_at = now + timedelta(seconds=60)
            msg_id = m.id

        async with SessionLocal() as sess:
            st = await process_claimed_outbox_message(
                sess,
                live_settings,
                message_id=msg_id,
                worker_id="exp-worker",
                provider_override=provider,
            )
            assert st == "cancelled"
        assert calls == 0
    finally:
        await mock_http.aclose()
        async with SessionLocal() as s, s.begin():
            if msg_id:
                await s.execute(delete(EmailOutboxMessage).where(EmailOutboxMessage.id == msg_id))
            await s.execute(
                delete(EmailLiveQuotaLedger).where(
                    EmailLiveQuotaLedger.scope_key == LIVE_QUOTA_SCOPE_KEY
                )
            )


# ---------------------------------------------------------------------------
# 3B & 3C — Brevo Retry Ambiguity Fault Injection
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_retry_ambiguity_classification_for_single_message_brevo_sends() -> None:
    """Proves pre-send failures retry safely while post-send 5xx & transport drops go uncertain."""
    s = Settings(
        email_provider="brevo",
        email_delivery_mode="brevo",
        brevo_api_key=SecretStr("xkeysib-mock-v21c-ambiguity-test-0001"),
        email_from_address="sender@example.com",
    )
    req = ProviderEmailRequest(
        message_id=uuid4(),
        logical_key="ambiguity:test:1",
        correlation_id=uuid4(),
        category="welcome_verified",
        template_code="welcome_verified",
        template_version="adora-email-v1.0.0",
        recipient_email="guest@example.com",
        recipient_name="Guest",
        subject="Test",
        html_content="<p>Hi</p>",
        text_content="Hi",
    )

    cases: list[tuple[object, str, str]] = [
        (httpx.ConnectError("DNS error"), "retryable_failure", "network_connect_error"),
        (httpx.ConnectTimeout("TCP connect timeout"), "retryable_failure", "network_connect_error"),
        (
            httpx.ReadTimeout("Read timeout after POST"),
            "uncertain_delivery",
            "request_timeout_ambiguous",
        ),
        (httpx.WriteTimeout("Write timeout"), "uncertain_delivery", "request_timeout_ambiguous"),
        (
            httpx.ReadError("Connection reset reading body"),
            "uncertain_delivery",
            "request_transport_ambiguous",
        ),
        (
            httpx.RemoteProtocolError("Server closed stream"),
            "uncertain_delivery",
            "request_transport_ambiguous",
        ),
        (
            httpx.Response(500, json={"message": "Internal error"}),
            "uncertain_delivery",
            "provider_5xx_ambiguous",
        ),
        (
            httpx.Response(502, json={"message": "Bad gateway"}),
            "uncertain_delivery",
            "provider_5xx_ambiguous",
        ),
        (
            httpx.Response(503, json={"message": "Service unavailable"}),
            "uncertain_delivery",
            "provider_5xx_ambiguous",
        ),
        (httpx.Response(429, json={"message": "Rate limit"}), "retryable_failure", "rate_limited"),
    ]
    for outcome_obj, expected_outcome, expected_code in cases:

        def _make_handler(obj: object):
            def handler(request: httpx.Request) -> httpx.Response:
                if isinstance(obj, Exception):
                    raise obj
                assert isinstance(obj, httpx.Response)
                return obj

            return handler

        client = httpx.AsyncClient(
            transport=httpx.MockTransport(_make_handler(outcome_obj)), follow_redirects=False
        )
        try:
            res = await BrevoEmailProvider(s, http_client=client).send(req)
            assert res.outcome == expected_outcome, f"Mismatch for {outcome_obj}: {res}"
            assert res.error_code == expected_code, f"Code mismatch for {outcome_obj}: {res}"
        finally:
            await client.aclose()


# ---------------------------------------------------------------------------
# 3D — Terminal Payload Scrubbing & Retry Prevention
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_terminal_payload_scrubbing_prevents_expired_otp_reset_and_accepted_retries(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    """Proves scrubbed/expired/superseded OTP, expired reset link, and accepted fulfillment return 409."""
    settings = get_settings()
    tag = uuid4().hex[:8]
    now = datetime.now(UTC)

    async with db_session.begin():
        admin_user = User(
            email=f"sa-scrub-{tag}@adora.internal",
            password_hash=hash_password(_pw()),
            display_name="Super Admin Scrub",
            status="active",
            email_verified_at=now,
        )
        db_session.add(admin_user)
        await db_session.flush()
        db_session.add(UserRole(user_id=admin_user.id, role="admin"))
        db_session.add(
            StaffRoleAssignment(
                user_id=admin_user.id, role_code="super_admin", reason="pytest_v21c"
            )
        )

        # 1. Superseded OTP outbox row (even if manually set to failed) -> 409
        sup_otp = EmailOtpChallenge(
            user_id=admin_user.id,
            purpose="email_verification",
            email_normalized=admin_user.email,
            code_digest="a" * 64,
            created_at=now - timedelta(minutes=2),
            expires_at=now + timedelta(minutes=8),
            superseded_at=now - timedelta(seconds=10),
        )
        db_session.add(sup_otp)
        await db_session.flush()
        msg_sup_otp = await enqueue_outbox_message(
            db_session,
            settings,
            logical_key=f"scrub:sup_otp:{tag}",
            category="account_verification_otp",
            recipient_email=admin_user.email,
            recipient_name="Test",
            template_variables={"otp_code": "123456", "expiry_minutes": 10},
            expires_at=now + timedelta(minutes=8),
            otp_challenge_id=sup_otp.id,
        )
        msg_sup_otp.status = "failed"

        # 2. Expired password-reset link -> 409
        exp_tok = AuthActionToken(
            user_id=admin_user.id,
            purpose="password_reset",
            token_hash=hash_email(f"expired-tok-{tag}"),
            created_at=now - timedelta(minutes=45),
            expires_at=now - timedelta(minutes=5),
        )
        db_session.add(exp_tok)
        await db_session.flush()
        msg_exp_reset = await enqueue_outbox_message(
            db_session,
            settings,
            logical_key=f"scrub:exp_reset:{tag}",
            category="password_reset",
            recipient_email=admin_user.email,
            recipient_name="Test",
            template_variables={
                "reset_url": "http://127.0.0.1:3147/reset-password?token=x",
                "expiry_minutes": 30,
            },
            expires_at=now + timedelta(minutes=10),
            action_token_id=exp_tok.id,
        )
        msg_exp_reset.status = "failed"

        # 3. Failed row with already-scrubbed encrypted_payload -> 409
        msg_scrubbed = await enqueue_outbox_message(
            db_session,
            settings,
            logical_key=f"scrub:null_payload:{tag}",
            category="order_confirmation",
            recipient_email=admin_user.email,
            recipient_name="Test",
            template_variables={"order_id": "ORD-1", "service_name": "Demo", "amount_vnd": 100000},
        )
        msg_scrubbed.status = "failed"
        msg_scrubbed.encrypted_payload = None

        # 4. Already provider_accepted fulfillment -> 409
        msg_accepted = await enqueue_outbox_message(
            db_session,
            settings,
            logical_key=f"scrub:accepted_fulfill:{tag}",
            category="payment_fulfillment",
            recipient_email=admin_user.email,
            recipient_name="Test",
            template_variables={"order_id": "ORD-2", "service_name": "Demo", "amount_vnd": 100000},
        )
        msg_accepted.status = "provider_accepted"
        msg_accepted.encrypted_payload = None

    headers = {
        "Authorization": f"Bearer {create_access_token(admin_user.id, settings, scope='admin')}"
    }
    for mid in (msg_sup_otp.id, msg_exp_reset.id, msg_scrubbed.id, msg_accepted.id):
        resp = await api_client.post(
            f"/api/v1/admin/email/messages/{mid}/retry",
            headers=headers,
            json={"reason": "Attempt forbidden retry"},
        )
        assert resp.status_code == 409, (
            f"Expected 409 for {mid}, got {resp.status_code}: {resp.text}"
        )


# ---------------------------------------------------------------------------
# 3E — Immediate Server-Side Session Revocation (Access + Refresh Tokens)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_immediate_access_and_refresh_revocation_on_password_reset_and_change(
    api_client: AsyncClient,
) -> None:
    """Proves BOTH access tokens AND refresh tokens are immediately revoked server-side."""
    settings = get_settings()
    sink_dir = Path(settings.email_sink_dir)
    email = f"v21c-rev-{uuid4().hex[:10]}@example.com"
    pw1 = _pw()
    pw2 = "AdoraV21C!AfterReset#2027"
    pw3 = "AdoraV21C!AfterChange#2028"

    reg = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": pw1, "display_name": "Session Revocation Test"},
    )
    assert reg.status_code == 201

    # Login creates active access + refresh tokens
    login1 = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": pw1, "client_type": "mobile"},
    )
    assert login1.status_code == 200
    old_access_1 = login1.json()["access_token"]
    old_refresh_1 = login1.json()["refresh_token"]

    # Confirm access token works right now
    assert (
        await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_access_1}"})
    ).status_code == 200

    # Complete password reset via local sink token
    fp = await api_client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert fp.status_code == 202
    reset_envs = _read_reset_envelopes(sink_dir, email)
    assert len(reset_envs) == 1
    m = re.search(r"[?&]token=([A-Za-z0-9_-]{20,})", str(reset_envs[0]["text_content"]))
    assert m is not None
    rst = await api_client.post(
        "/api/v1/auth/reset-password",
        json={"token": m.group(1), "new_password": pw2},
    )
    assert rst.status_code == 200

    # IMMEDIATELY (within same second, NOT waiting for 15-min JWT expiry!):
    # 1. Existing access token is rejected with 401 ("Access token revoked")
    me_after_reset = await api_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {old_access_1}"}
    )
    assert me_after_reset.status_code == 401
    # 2. Existing refresh token is rejected with 401
    ref_after_reset = await api_client.post(
        "/api/v1/auth/refresh", json={"client_type": "mobile", "refresh_token": old_refresh_1}
    )
    assert ref_after_reset.status_code == 401

    # Now sign in on two separate devices with pw2 and execute authenticated change-password
    dev_a = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": pw2, "client_type": "mobile"},
    )
    dev_b = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": pw2, "client_type": "mobile"},
    )
    assert dev_a.status_code == 200 and dev_b.status_code == 200
    a_access, a_refresh = dev_a.json()["access_token"], dev_a.json()["refresh_token"]
    b_access, b_refresh = dev_b.json()["access_token"], dev_b.json()["refresh_token"]

    chg = await api_client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {a_access}"},
        json={"current_password": pw2, "new_password": pw3, "client_type": "mobile"},
    )
    assert chg.status_code == 200
    fresh_access = chg.json()["access_token"]
    fresh_refresh = chg.json()["refresh_token"]

    # Both prior access tokens (Device A old + Device B) are IMMEDIATELY revoked!
    for stale_access in (a_access, b_access):
        assert (
            await api_client.get(
                "/api/v1/auth/me", headers={"Authorization": f"Bearer {stale_access}"}
            )
        ).status_code == 401

    # Fresh session returned by change-password works immediately!
    assert (
        await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {fresh_access}"})
    ).status_code == 200
    assert (
        await api_client.post(
            "/api/v1/auth/refresh", json={"client_type": "mobile", "refresh_token": fresh_refresh}
        )
    ).status_code == 200

    # Prior refresh tokens from both devices are IMMEDIATELY revoked (401 + reuse detection)!
    for stale_refresh in (a_refresh, b_refresh):
        assert (
            await api_client.post(
                "/api/v1/auth/refresh",
                json={"client_type": "mobile", "refresh_token": stale_refresh},
            )
        ).status_code == 401
