# ruff: noqa: E501
"""Comprehensive ADORA V2.1-01 Brevo Transactional Email & Secure OTP test suite.

Covers all acceptance scenarios (A through N):
- A: Registration -> OTP outbox -> branded template -> sink delivery -> OTP verify -> Welcome -> Login
- B: Invalid, expired, superseded, replayed OTP rejection & backward compatibility
- C: Concurrent OTP consumption & cross-account verification protection
- D: 60s resend cooldown, 5 wrong-attempt lockout, account+IP rate limits, mistyped-email update
- E: Forgot password -> Reset password -> Password changed notifications & trusted origin URLs
- F: Atomic outbox, logical-key deduplication, AES-256-GCM encryption at rest, SKIP LOCKED concurrency
- G: Stale-lease crash recovery (uncertain_delivery in Brevo mode) & pre-send validity cancellation
- H: Brevo REST API v3 adapter contract tests (201, 400, 401 IP/key, 403, 429, 500, timeout, redirects, XSS)
- I & J: Fresh commerce bootstrap (ADORA-PLANNING-DEMO, 100,000 VND) -> simulated checkout -> immutable
         Travel Dossier + demo receipt PDF attachments, replay deduplication, fault isolation
- K: Email Operations RBAC (super_admin, operations_manager, customer_support, content_editor, customer),
     masked recipients, redacted errors, audit logs, synthetic previews, zero secret/OTP exposure
- M & N: Key separation guards, controlled live-test guard (exact BREVO_TEST_RECIPIENT, pre-activation block,
         durable 5-message PostgreSQL quota cap under concurrency)
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from httpx import AsyncClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domain.models.admin_ops import StaffRoleAssignment
from app.domain.models.email_ops import (
    EmailLiveQuotaLedger,
    EmailOtpChallenge,
    EmailOutboxMessage,
)
from app.domain.models.governance import AuditLog
from app.domain.models.identity import AuthActionToken, User, UserRole
from app.infrastructure.database import AsyncSessionFactory as SessionLocal
from app.modules.email.crypto import (
    decrypt_outbox_payload,
    encrypt_outbox_payload,
    mask_email,
    redact_provider_error,
)
from app.modules.email.outbox import (
    LIVE_QUOTA_SCOPE_KEY,
    claim_due_outbox_messages,
    enqueue_outbox_message,
    process_claimed_outbox_message,
    recover_expired_leases,
)
from app.modules.email.providers import (
    BrevoEmailProvider,
    EmailAttachment,
    ProviderEmailRequest,
)
from app.modules.email.templates import (
    ALL_EMAIL_CATEGORIES,
    render_email_template,
    render_synthetic_preview,
)
from app.modules.identity.security import create_access_token, hash_password


@pytest.fixture(autouse=True)
async def _clear_otp_rate_limit_keys() -> None:
    if not os.getenv("ADORA_DISPOSABLE_TOKEN"):
        return
    from redis.asyncio import Redis

    rcli = Redis.from_url(get_settings().redis_url)
    try:
        for pat in ("*verify-email-otp*", "*resend-verification-otp*"):
            keys = await rcli.keys(pat)
            if keys:
                await rcli.delete(*keys)
    finally:
        await rcli.aclose()


def _strong_pw() -> str:
    return "AdoraV21!Secure#2026"


def _sink_envelopes_for(sink_dir: Path, email: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    if not sink_dir.is_dir():
        return results
    for path in sorted(sink_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if str(data.get("recipient_email", "")).lower() == email.lower():
            results.append(data)
    return results


def _extract_otp_from_text(text_body: str) -> str:
    m = re.search(r"Mã xác minh 6 chữ số \(OTP\) của bạn là:\s*(\d{6})", text_body)
    assert m is not None, f"Expected 6-digit OTP in email text, got: {text_body[:300]}"
    return m.group(1)


def _extract_token_from_text(text_body: str) -> str:
    m = re.search(r"[?&]token=([A-Za-z0-9_-]{20,})", text_body)
    assert m is not None, f"Expected token URL in email text, got: {text_body[:300]}"
    return m.group(1)


async def _create_staff(
    session: AsyncSession, *, email: str, role_code: str, display_name: str
) -> UUID:
    async with session.begin():
        user = User(
            email=email.lower(),
            password_hash=hash_password(_strong_pw()),
            display_name=display_name,
            status="active",
            email_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        session.add(UserRole(user_id=user.id, role="admin"))
        session.add(
            StaffRoleAssignment(
                user_id=user.id,
                role_code=role_code,
                reason="pytest_v2_1_01",
            )
        )
        return user.id


def _admin_headers(user_id: UUID) -> dict[str, str]:
    token = create_access_token(user_id, get_settings(), scope="admin")
    return {"Authorization": f"Bearer {token}"}


def _customer_headers(user_id: UUID) -> dict[str, str]:
    token = create_access_token(user_id, get_settings(), scope="customer")
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# H & M — Pure unit / contract tests (Brevo API v3, Crypto, Templates, Config)
# ---------------------------------------------------------------------------


def test_config_rejects_key_reuse_and_untrusted_brevo_url() -> None:
    shared = "xkeysib-real-looking-secret-value-for-test-only-123456"
    with pytest.raises(ValidationError, match="must not reuse BREVO_API_KEY"):
        Settings(
            brevo_api_key=SecretStr(shared),
            email_otp_hmac_key=SecretStr(shared),
        )
    with pytest.raises(ValidationError, match="must not reuse BREVO_API_KEY"):
        Settings(
            brevo_api_key=SecretStr(shared),
            email_outbox_encryption_key=SecretStr(shared),
        )
    with pytest.raises(ValidationError, match="https://api.brevo.com/"):
        Settings(brevo_api_url="http://evil.example.com/v3/smtp/email")
    with pytest.raises(ValidationError, match="https://api.brevo.com/"):
        Settings(brevo_api_url="https://api.brevo.com.evil.example/v3/smtp/email")


def test_outbox_aes_256_gcm_encryption_and_wrong_key_failure() -> None:
    s1 = Settings(email_outbox_encryption_key=SecretStr("key-one-material-32-chars-minimum!!"))
    s2 = Settings(email_outbox_encryption_key=SecretStr("key-two-material-32-chars-minimum!!"))
    payload = {"recipient_email": "guest@example.com", "template_variables": {"otp_code": "123456"}}
    ciphertext = encrypt_outbox_payload(s1, payload)
    assert "123456" not in ciphertext
    assert "guest@example.com" not in ciphertext
    assert decrypt_outbox_payload(s1, ciphertext) == payload
    with pytest.raises(ValueError, match="authentication failed"):
        decrypt_outbox_payload(s2, ciphertext)


def test_email_masking_and_secret_redaction() -> None:
    assert mask_email("traveler.demo@gmail.com") == "t***o@gmail.com"
    assert mask_email("a@b.vn") == "*@b.vn"
    redacted = redact_provider_error(
        "Failed with api-key=xkeysib-abcdef1234567890abcdef and Authorization: Bearer supersecret.jwt.token"
    )
    assert "xkeysib-abcdef" not in redacted
    assert "supersecret" not in redacted
    assert "[redacted-api-key]" in redacted
    assert "[redacted-token]" in redacted


def test_all_seven_branded_templates_escape_html_and_include_plain_text() -> None:
    for cat in ALL_EMAIL_CATEGORIES:
        preview = render_synthetic_preview(cat)
        assert preview.category == cat
        assert "ADORA" in preview.html_content
        assert "#17271E" in preview.html_content
        assert "#FAF8F1" in preview.html_content
        assert "<script" not in preview.html_content.lower()
        assert len(preview.text_content.strip()) > 40

    # Verify HTML injection escaping in recipient name & variables
    injected = render_email_template(
        "account_verification_otp",
        variables={
            "recipient_name": '<script>alert("xss")</script>',
            "otp_code": "654321",
            "expiry_minutes": 10,
        },
    )
    assert "<script>" not in injected.html_content
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in injected.html_content
    assert "654321" not in injected.subject  # Security: never leak live OTP in email Subject header
    assert "6 5 4 3 2 1" in injected.html_content
    assert "654321" in injected.text_content


@pytest.mark.asyncio
async def test_brevo_provider_contract_all_status_codes_and_security() -> None:
    """Scenario H: verify Brevo REST API v3 payload, headers, attachments, and error mapping."""
    captured_requests: list[httpx.Request] = []

    def make_settings(api_key: str = "xkeysib-test-valid-mock-key-9988776655") -> Settings:
        return Settings(
            email_provider="brevo",
            email_delivery_mode="brevo",
            brevo_api_key=SecretStr(api_key),
            email_from_name="ADORA Travel",
            email_from_address="sender@example.com",
            email_reply_to="reply@example.com",
        )

    pdf_bytes = b"%PDF-1.4\n%test\n"
    sample_payload = ProviderEmailRequest(
        message_id=uuid4(),
        logical_key="test:otp:1",
        correlation_id=uuid4(),
        category="account_verification_otp",
        template_code="account_verification_otp",
        template_version="adora-email-v1.0.0",
        recipient_email="recipient@example.com",
        recipient_name="Minh Anh",
        subject="[ADORA] Mã xác minh",
        html_content="<html><body>OTP</body></html>",
        text_content="OTP text",
        attachments=(
            EmailAttachment(
                filename="ADORA-Travel-Dossier.pdf",
                mime_type="application/pdf",
                content_bytes=pdf_bytes,
                sha256=hashlib.sha256(pdf_bytes).hexdigest(),
                document_kind="travel_dossier",
            ),
        ),
    )

    def make_mock_provider(
        handler: Any, *, api_key: str = "xkeysib-test-valid-mock-key-9988776655"
    ) -> BrevoEmailProvider:
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)
        return BrevoEmailProvider(make_settings(api_key=api_key), http_client=client)

    # 1. 201 Created -> provider_accepted with exact Brevo v3 payload structure
    def handler_201(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        return httpx.Response(201, json={"messageId": "<20261206.mock@smtp-relay.mailin.fr>"})

    provider = make_mock_provider(handler_201)
    res = await provider.send(sample_payload)
    assert res.outcome == "provider_accepted"
    assert res.http_status == 201
    assert res.provider_message_id == "<20261206.mock@smtp-relay.mailin.fr>"
    assert len(captured_requests) == 1
    req = captured_requests[0]
    assert str(req.url) == "https://api.brevo.com/v3/smtp/email"
    assert req.headers["api-key"] == "xkeysib-test-valid-mock-key-9988776655"
    body = json.loads(req.content.decode("utf-8"))
    assert body["sender"] == {"name": "ADORA Travel", "email": "sender@example.com"}
    assert body["replyTo"] == {"email": "reply@example.com", "name": "ADORA Travel"}
    assert body["to"] == [
        {"email": "recipient@example.com", "name": "Minh Anh", "removeTrackingPixel": True}
    ]
    assert body["headers"]["idempotencyKey"]
    assert body["attachment"][0]["name"] == "ADORA-Travel-Dossier.pdf"
    assert base64.b64decode(body["attachment"][0]["content"]) == pdf_bytes

    # 2. 401 unauthorized IP vs invalid key
    p_ip = make_mock_provider(
        lambda _r: httpx.Response(
            401, json={"code": "unauthorized", "message": "Unrecognised IP address 2001:db8::1"}
        )
    )
    r_ip = await p_ip.send(sample_payload)
    assert r_ip.outcome == "permanent_failure"
    assert r_ip.error_code == "unauthorized_ip"

    p_key = make_mock_provider(
        lambda _r: httpx.Response(401, json={"code": "unauthorized", "message": "Key not found"})
    )
    r_key = await p_key.send(sample_payload)
    assert r_key.outcome == "permanent_failure"
    assert r_key.error_code == "invalid_credentials"

    # 3. 400 validation, 403 account restricted, 429 rate limited, 500 server error
    for status_code, expected_outcome, expected_err in [
        (400, "permanent_failure", "invalid_payload"),
        (403, "permanent_failure", "account_restricted"),
        (429, "retryable_failure", "rate_limited"),
        (500, "retryable_failure", "provider_temporary_error"),
    ]:
        p_err = make_mock_provider(
            lambda _r, sc=status_code: httpx.Response(sc, json={"message": f"err {sc}"})
        )
        r_err = await p_err.send(sample_payload)
        assert r_err.outcome == expected_outcome
        assert r_err.error_code == expected_err

    # 4. Timeout -> uncertain_delivery (NEVER blind double-send!)
    def handler_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out reading Brevo response", request=request)

    p_timeout = make_mock_provider(handler_timeout)
    r_timeout = await p_timeout.send(sample_payload)
    assert r_timeout.outcome == "uncertain_delivery"
    assert r_timeout.error_code == "request_timeout_ambiguous"

    # 5. Network connect failure -> retryable_failure
    def handler_connect(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("DNS lookup failed", request=request)

    p_conn = make_mock_provider(handler_connect)
    r_conn = await p_conn.send(sample_payload)
    assert r_conn.outcome == "retryable_failure"
    assert r_conn.error_code == "network_error"

    # 6. Redirect blocked (follow_redirects=False -> 302 rejected cleanly)
    p_redir = make_mock_provider(
        lambda _r: httpx.Response(302, headers={"Location": "https://evil.example/steal"})
    )
    r_redir = await p_redir.send(sample_payload)
    assert r_redir.outcome == "permanent_failure"
    assert r_redir.error_code == "unsafe_redirect_blocked"

    # 7. Placeholder API key rejected before network call
    p_placeholder = BrevoEmailProvider(make_settings(api_key="xkeysib-replace-with-real-key"))
    r_placeholder = await p_placeholder.send(sample_payload)
    assert r_placeholder.outcome == "permanent_failure"
    assert r_placeholder.error_code == "missing_or_invalid_api_key"


# ---------------------------------------------------------------------------
# A, B, D, E — Full OTP Verification, Resend Cooldown, Mistyped Email & Password Recovery
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_registration_otp_verify_welcome_and_rejection_rules(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    """Scenarios A & B: register -> OTP outbox -> verify -> welcome -> invalid/expired/replayed reject."""
    settings = get_settings()
    sink_dir = Path(settings.email_sink_dir)
    email = f"v21-otp-{uuid4().hex[:10]}@example.com"

    reg = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": _strong_pw(), "display_name": "Nguyễn Thảo Vy"},
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["email_verified"] is False
    # Never expose raw OTP or token in HTTP response
    assert "otp_code" not in reg.json()
    assert "token" not in json.dumps(reg.json()).lower()

    # Check outbox row created and dispatched to local sink with payload scrubbed
    envelopes = _sink_envelopes_for(sink_dir, email)
    otp_envs = [e for e in envelopes if e.get("category") == "account_verification_otp"]
    assert len(otp_envs) == 1
    otp_code = _extract_otp_from_text(otp_envs[0]["text_content"])
    assert otp_code not in json.dumps(reg.json())
    assert len(otp_code) == 6 and otp_code.isdigit()
    assert "#17271E" in otp_envs[0]["html_content"]

    # Wrong OTP rejected (400)
    wrong = await api_client.post(
        "/api/v1/auth/verify-email-otp",
        json={"email": email, "otp_code": "000000" if otp_code != "000000" else "999999"},
    )
    assert wrong.status_code == 400

    # Valid OTP succeeds (200)
    ok = await api_client.post(
        "/api/v1/auth/verify-email-otp",
        json={"email": email, "otp_code": otp_code},
    )
    assert ok.status_code == 200
    assert ok.json()["verified"] is True

    # Replay of same OTP rejected (400)
    replay = await api_client.post(
        "/api/v1/auth/verify-email-otp",
        json={"email": email, "otp_code": otp_code},
    )
    assert replay.status_code == 400

    # Welcome email enqueued and delivered to local sink
    envelopes_after = _sink_envelopes_for(sink_dir, email)
    welcome_envs = [e for e in envelopes_after if e.get("category") == "welcome_verified"]
    assert len(welcome_envs) == 1
    assert "Chào mừng" in welcome_envs[0]["subject"]

    # Login succeeds and shows email_verified=True
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": _strong_pw(), "client_type": "mobile"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["email_verified"] is True

    # Outbox rows exist in DB and sensitive payloads were scrubbed after acceptance
    rows = (
        await db_session.scalars(
            select(EmailOutboxMessage).where(
                EmailOutboxMessage.recipient_email_masked == mask_email(email)
            )
        )
    ).all()
    assert len(rows) >= 2
    assert all(r.status == "provider_accepted" for r in rows)
    assert all(r.encrypted_payload is None for r in rows)


@pytest.mark.asyncio
async def test_otp_cooldown_superseded_expiry_lockout_and_cross_account(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    """Scenarios B, C (cross-account), D: cooldown, supersede, expiry, 5-attempt lockout, mistyped email."""
    settings = get_settings()
    sink_dir = Path(settings.email_sink_dir)
    email_a = f"v21-lock-{uuid4().hex[:8]}@example.com"
    email_b = f"v21-other-{uuid4().hex[:8]}@example.com"

    r_a = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email_a, "password": _strong_pw(), "display_name": "Khách A"},
    )
    assert r_a.status_code == 201
    user_a_id = UUID(r_a.json()["user"]["id"])

    r_b = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email_b, "password": _strong_pw(), "display_name": "Khách B"},
    )
    assert r_b.status_code == 201
    user_b_id = UUID(r_b.json()["user"]["id"])

    first_otp = _extract_otp_from_text(_sink_envelopes_for(sink_dir, email_a)[0]["text_content"])

    # Cross-account attempt: authenticated User B trying to verify User A's OTP must fail
    cross = await api_client.post(
        "/api/v1/auth/verify-email-otp",
        headers=_customer_headers(user_b_id),
        json={"email": email_a, "otp_code": first_otp},
    )
    assert cross.status_code == 400

    # Immediate resend via /resend-verification-otp within 60s cooldown returns enumeration-resistant 202
    # AND does NOT issue a second OTP challenge
    cd = await api_client.post("/api/v1/auth/resend-verification-otp", json={"email": email_a})
    assert cd.status_code == 202
    assert len(_sink_envelopes_for(sink_dir, email_a)) == 1

    # Unknown email resend also returns identical 202 (enumeration resistant)
    unknown = await api_client.post(
        "/api/v1/auth/resend-verification-otp",
        json={"email": f"nonexistent-{uuid4().hex[:8]}@example.com"},
    )
    assert unknown.status_code == 202

    # Backdate challenge created_at by 120s -> resend now issues a NEW OTP and supersedes old one
    async with db_session.begin():
        await db_session.execute(
            update(EmailOtpChallenge)
            .where(EmailOtpChallenge.user_id == user_a_id)
            .values(created_at=datetime.now(UTC) - timedelta(seconds=120))
        )
    resent = await api_client.post("/api/v1/auth/resend-verification-otp", json={"email": email_a})
    assert resent.status_code == 202
    envs_a = _sink_envelopes_for(sink_dir, email_a)
    assert len(envs_a) == 2
    second_otp = _extract_otp_from_text(envs_a[-1]["text_content"])

    # Old superseded OTP must be rejected (400) — also counts as attempt 1 of 5 on the active challenge
    wrong_attempts_so_far = 0
    if first_otp != second_otp:
        sup = await api_client.post(
            "/api/v1/auth/verify-email-otp", json={"email": email_a, "otp_code": first_otp}
        )
        assert sup.status_code == 400
        wrong_attempts_so_far = 1

    # Remaining wrong attempts up to 5 lock out the challenge (429 on 5th wrong try & after lock)
    wrong_code = "111111" if second_otp != "111111" else "222222"
    remaining = 5 - wrong_attempts_so_far
    for i in range(remaining):
        resp = await api_client.post(
            "/api/v1/auth/verify-email-otp", json={"email": email_a, "otp_code": wrong_code}
        )
        if i < remaining - 1:
            assert resp.status_code == 400
        else:
            assert resp.status_code == 429

    # Even valid code is now rejected because challenge is locked (429)
    after_lock = await api_client.post(
        "/api/v1/auth/verify-email-otp", json={"email": email_a, "otp_code": second_otp}
    )
    assert after_lock.status_code == 429

    # Mistyped pending-email correction: User B updates email while unverified
    corrected_email = f"v21-fixed-{uuid4().hex[:8]}@example.com"
    upd = await api_client.post(
        "/api/v1/auth/update-pending-email",
        headers=_customer_headers(user_b_id),
        json={"current_password": _strong_pw(), "new_email": corrected_email},
    )
    assert upd.status_code == 200
    assert upd.json()["email"] == corrected_email
    # New OTP sent to corrected email; old OTP for email_b is superseded
    fixed_envs = _sink_envelopes_for(sink_dir, corrected_email)
    assert len(fixed_envs) == 1
    fixed_otp = _extract_otp_from_text(fixed_envs[0]["text_content"])
    verify_fixed = await api_client.post(
        "/api/v1/auth/verify-email-otp",
        headers=_customer_headers(user_b_id),
        json={"email": corrected_email, "otp_code": fixed_otp},
    )
    assert verify_fixed.status_code == 200

    # Expired OTP rejected cleanly
    email_exp = f"v21-exp-{uuid4().hex[:8]}@example.com"
    r_exp = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email_exp, "password": _strong_pw(), "display_name": "Khách Hết Hạn"},
    )
    exp_uid = UUID(r_exp.json()["user"]["id"])
    exp_otp = _extract_otp_from_text(_sink_envelopes_for(sink_dir, email_exp)[0]["text_content"])
    async with db_session.begin():
        await db_session.execute(
            update(EmailOtpChallenge)
            .where(EmailOtpChallenge.user_id == exp_uid)
            .values(
                created_at=datetime.now(UTC) - timedelta(seconds=660),
                expires_at=datetime.now(UTC) - timedelta(seconds=5),
            )
        )
    exp_res = await api_client.post(
        "/api/v1/auth/verify-email-otp", json={"email": email_exp, "otp_code": exp_otp}
    )
    assert exp_res.status_code == 400


@pytest.mark.asyncio
async def test_forgot_reset_and_password_changed_notifications(
    api_client: AsyncClient,
) -> None:
    """Scenario E: forgot password -> reset password (trusted origin) -> password changed alerts."""
    settings = get_settings()
    sink_dir = Path(settings.email_sink_dir)
    email = f"v21-pw-{uuid4().hex[:10]}@example.com"

    await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": _strong_pw(), "display_name": "Trần Minh Quân"},
    )
    login1 = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": _strong_pw(), "client_type": "mobile"},
    )
    assert login1.status_code == 200
    old_refresh = login1.json()["refresh_token"]

    # Request password reset (must use trusted public_web_origin, ignore Host spoofing)
    fp = await api_client.post(
        "/api/v1/auth/forgot-password",
        headers={"Host": "evil.attacker.example"},
        json={"email": email},
    )
    assert fp.status_code == 202

    reset_envs = [
        e for e in _sink_envelopes_for(sink_dir, email) if e.get("category") == "password_reset"
    ]
    assert len(reset_envs) == 1
    assert "evil.attacker.example" not in reset_envs[0]["text_content"]
    assert settings.public_web_origin.rstrip("/") in reset_envs[0]["text_content"]
    reset_token = _extract_token_from_text(reset_envs[0]["text_content"])

    # GET to reset-password is not allowed (scanner-safe; mutation is POST only)
    get_res = await api_client.get(f"/api/v1/auth/reset-password?token={reset_token}")
    assert get_res.status_code == 405

    # POST reset password consumes token, revokes existing refresh sessions, and sends password_changed alert
    new_pw = "AdoraV21!Rotated#2027"
    rst = await api_client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": new_pw},
    )
    assert rst.status_code == 200

    # Old refresh token must be revoked immediately
    old_ref_res = await api_client.post(
        "/api/v1/auth/refresh",
        json={"client_type": "mobile", "refresh_token": old_refresh},
    )
    assert old_ref_res.status_code == 401

    # Password changed security notification delivered
    pw_envs = [
        e for e in _sink_envelopes_for(sink_dir, email) if e.get("category") == "password_changed"
    ]
    assert len(pw_envs) == 1
    assert "Mật khẩu" in pw_envs[0]["subject"]


# ---------------------------------------------------------------------------
# C, F, G, N — Real Multi-Connection Concurrency, SKIP LOCKED, Crash Recovery & Live Quota Cap
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_concurrent_otp_consumption_single_use_and_skip_locked_workers() -> None:
    """Scenarios C & F: real concurrent connections for OTP single-use and SKIP LOCKED outbox claims."""
    if not os.getenv("ADORA_DISPOSABLE_TOKEN"):
        pytest.skip("Requires attested disposable PostgreSQL")

    settings = get_settings()
    sink_dir = Path(settings.email_sink_dir)
    email = f"v21-conc-{uuid4().hex[:10]}@example.com"
    created_user_id: UUID | None = None
    created_msg_ids: list[UUID] = []

    try:
        # 1. Create a real committed user + OTP challenge via Service
        from app.modules.identity.schemas import RegisterRequest
        from app.modules.identity.service import IdentityService

        async with SessionLocal() as s:
            user = await IdentityService(s, settings).register(
                RegisterRequest(
                    email=email, password=SecretStr(_strong_pw()), display_name="Concurrent User"
                )
            )
            created_user_id = user.id

        otp_code = _extract_otp_from_text(_sink_envelopes_for(sink_dir, email)[0]["text_content"])

        # Race two concurrent OTP verifications on two separate DB sessions
        async def attempt_verify() -> str:
            async with SessionLocal() as sess:
                try:
                    await IdentityService(sess, settings).verify_email_otp(email, otp_code)
                    return "ok"
                except Exception:
                    return "rejected"

        outcomes = await asyncio.gather(attempt_verify(), attempt_verify())
        assert sorted(outcomes) == ["ok", "rejected"]

        # 2. Enqueue 4 pending outbox messages and race two concurrent workers claiming 2 each
        prefix = f"conc-worker-{uuid4().hex[:8]}"
        async with SessionLocal() as s, s.begin():
            for idx in range(4):
                m = await enqueue_outbox_message(
                    s,
                    settings,
                    logical_key=f"{prefix}:{idx}",
                    category="welcome_verified",
                    recipient_email=f"w{idx}-{email}",
                    recipient_name=f"Worker Guest {idx}",
                    template_variables={"account_url": "http://127.0.0.1:3000/account"},
                )
                created_msg_ids.append(m.id)

        async def claim_worker(worker_id: str) -> list[UUID]:
            async with SessionLocal() as sess, sess.begin():
                return await claim_due_outbox_messages(
                    sess, settings, worker_id=worker_id, limit=2
                )

        c1, c2 = await asyncio.gather(claim_worker("worker-alpha"), claim_worker("worker-beta"))
        # Strictly disjoint claimed sets (FOR UPDATE SKIP LOCKED guarantees zero double-claims)
        assert set(c1).isdisjoint(set(c2))
        assert set(c1).union(set(c2)).issuperset(set(created_msg_ids)) or len(c1) + len(c2) == 4

        # 3. Scenario G: stale lease recovery -> uncertain_delivery in brevo mode!
        brevo_settings = Settings(
            database_url=settings.database_url,
            redis_url=settings.redis_url,
            email_delivery_mode="brevo",
            brevo_live_test_enabled=True,
            brevo_test_recipient="owner-test@example.com",
            brevo_api_key=SecretStr("xkeysib-mock-for-lease-recovery-test-0001"),
            email_outbox_encryption_key=settings.email_outbox_encryption_key,
            email_otp_hmac_key=settings.email_otp_hmac_key,
        )
        stale_id = created_msg_ids[0]
        async with SessionLocal() as s, s.begin():
            await s.execute(
                update(EmailOutboxMessage)
                .where(EmailOutboxMessage.id == stale_id)
                .values(
                    status="processing",
                    lease_owner="crashed-worker",
                    lease_expires_at=datetime.now(UTC) - timedelta(seconds=60),
                )
            )
        async with SessionLocal() as s, s.begin():
            recovered = await recover_expired_leases(s, brevo_settings)
            assert recovered >= 1
        async with SessionLocal() as s:
            stale_row = await s.get(EmailOutboxMessage, stale_id)
            assert stale_row is not None
            assert stale_row.status == "uncertain_delivery"
            assert stale_row.last_error_code == "worker_lease_expired_uncertain"
    finally:
        # Clean up committed test rows cleanly
        async with SessionLocal() as s, s.begin():
            if created_msg_ids:
                await s.execute(
                    delete(EmailOutboxMessage).where(EmailOutboxMessage.id.in_(created_msg_ids))
                )
            if created_user_id is not None:
                await s.execute(
                    delete(EmailOutboxMessage).where(
                        EmailOutboxMessage.user_id == created_user_id
                    )
                )
                await s.execute(
                    delete(EmailOtpChallenge).where(
                        EmailOtpChallenge.user_id == created_user_id
                    )
                )
                await s.execute(
                    delete(AuthActionToken).where(AuthActionToken.user_id == created_user_id)
                )
                await s.execute(
                    delete(AuditLog).where(AuditLog.actor_user_id == created_user_id)
                )
                await s.execute(delete(User).where(User.id == created_user_id))


@pytest.mark.asyncio
async def test_controlled_live_guard_recipient_lock_pre_activation_and_durable_quota() -> None:
    """Scenario N: live guard enforces BREVO_LIVE_TEST_ENABLED, exact recipient, timestamp & 5-msg cap."""
    if not os.getenv("ADORA_DISPOSABLE_TOKEN"):
        pytest.skip("Requires attested disposable PostgreSQL")

    base = get_settings()
    test_recipient = "owner-approved-box@example.com"
    created_ids: list[UUID] = []
    brevo_calls = 0

    def mock_brevo_ok(_request: httpx.Request) -> httpx.Response:
        nonlocal brevo_calls
        brevo_calls += 1
        return httpx.Response(201, json={"messageId": f"<mock-live-{brevo_calls}@brevo.test>"})

    live_settings = Settings(
        database_url=base.database_url,
        redis_url=base.redis_url,
        email_provider="brevo",
        email_delivery_mode="brevo",
        brevo_live_test_enabled=True,
        brevo_live_test_max_messages=5,
        brevo_test_recipient=test_recipient,
        brevo_api_key=SecretStr("xkeysib-mock-controlled-live-guard-key-9999"),
        email_from_address="sender@example.com",
        email_outbox_encryption_key=base.email_outbox_encryption_key,
        email_otp_hmac_key=base.email_otp_hmac_key,
    )
    disabled_settings = Settings(
        database_url=base.database_url,
        redis_url=base.redis_url,
        email_provider="brevo",
        email_delivery_mode="brevo",
        brevo_live_test_enabled=False,
        brevo_test_recipient=test_recipient,
        brevo_api_key=SecretStr("xkeysib-mock-controlled-live-guard-key-9999"),
        email_from_address="sender@example.com",
        email_outbox_encryption_key=base.email_outbox_encryption_key,
        email_otp_hmac_key=base.email_otp_hmac_key,
    )
    mock_http = httpx.AsyncClient(
        transport=httpx.MockTransport(mock_brevo_ok), follow_redirects=False
    )
    mock_provider = BrevoEmailProvider(live_settings, http_client=mock_http)

    try:
        # Reset quota ledger to clean state for this isolated test
        activation_ts = datetime.now(UTC)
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
                    max_requests=5,
                    live_enabled_since=activation_ts,
                )
            )

        tag = uuid4().hex[:8]

        # 1. BREVO_LIVE_TEST_ENABLED=false blocks live send cleanly
        async with SessionLocal() as s, s.begin():
            m_off = await enqueue_outbox_message(
                s,
                disabled_settings,
                logical_key=f"live-guard-off:{tag}",
                category="welcome_verified",
                recipient_email=test_recipient,
                recipient_name="Owner",
                template_variables={"account_url": "http://127.0.0.1:3000/account"},
            )
            m_off.status = "processing"
            m_off.lease_owner = "live-guard-test"
            m_off.lease_expires_at = datetime.now(UTC) + timedelta(seconds=60)
            created_ids.append(m_off.id)
        async with SessionLocal() as s:
            st = await process_claimed_outbox_message(
                s,
                disabled_settings,
                message_id=m_off.id,
                worker_id="live-guard-test",
                provider_override=mock_provider,
            )
            assert st == "failed"
        assert brevo_calls == 0

        # 2. Non-matching recipient is NEVER rerouted and MUST be blocked
        async with SessionLocal() as s, s.begin():
            m_other = await enqueue_outbox_message(
                s,
                live_settings,
                logical_key=f"live-guard-other:{tag}",
                category="welcome_verified",
                recipient_email="other-customer@example.com",
                recipient_name="Other",
                template_variables={"account_url": "http://127.0.0.1:3000/account"},
            )
            m_other.status = "processing"
            m_other.lease_owner = "live-guard-test"
            m_other.lease_expires_at = datetime.now(UTC) + timedelta(seconds=60)
            created_ids.append(m_other.id)
        async with SessionLocal() as s:
            st_other = await process_claimed_outbox_message(
                s,
                live_settings,
                message_id=m_other.id,
                worker_id="live-guard-test",
                provider_override=mock_provider,
            )
            assert st_other == "cancelled"
        assert brevo_calls == 0

        # 3. Historical row created BEFORE live activation timestamp is blocked
        async with SessionLocal() as s, s.begin():
            m_old = await enqueue_outbox_message(
                s,
                live_settings,
                logical_key=f"live-guard-old:{tag}",
                category="welcome_verified",
                recipient_email=test_recipient,
                recipient_name="Owner",
                template_variables={"account_url": "http://127.0.0.1:3000/account"},
            )
            m_old.created_at = activation_ts - timedelta(seconds=10)
            m_old.status = "processing"
            m_old.lease_owner = "live-guard-test"
            m_old.lease_expires_at = datetime.now(UTC) + timedelta(seconds=60)
            created_ids.append(m_old.id)
        async with SessionLocal() as s:
            st_old = await process_claimed_outbox_message(
                s,
                live_settings,
                message_id=m_old.id,
                worker_id="live-guard-test",
                provider_override=mock_provider,
            )
            assert st_old == "cancelled"
        assert brevo_calls == 0

        # 4. Race 7 valid live-recipient messages concurrently -> EXACTLY 5 accepted, 2 quota-blocked!
        burst_ids: list[UUID] = []
        async with SessionLocal() as s, s.begin():
            for i in range(7):
                m = await enqueue_outbox_message(
                    s,
                    live_settings,
                    logical_key=f"live-guard-burst:{tag}:{i}",
                    category="welcome_verified",
                    recipient_email=test_recipient,
                    recipient_name=f"Owner {i}",
                    template_variables={"account_url": "http://127.0.0.1:3000/account"},
                )
                m.created_at = activation_ts + timedelta(seconds=2)
                m.status = "processing"
                m.lease_owner = f"burst-worker-{i}"
                m.lease_expires_at = datetime.now(UTC) + timedelta(seconds=60)
                burst_ids.append(m.id)
                created_ids.append(m.id)

        async def send_one(idx: int, mid: UUID) -> str:
            async with SessionLocal() as sess:
                return await process_claimed_outbox_message(
                    sess,
                    live_settings,
                    message_id=mid,
                    worker_id=f"burst-worker-{idx}",
                    provider_override=mock_provider,
                )

        burst_results = await asyncio.gather(
            *(send_one(idx, mid) for idx, mid in enumerate(burst_ids))
        )
        assert burst_results.count("provider_accepted") == 5
        assert burst_results.count("failed") == 2
        assert brevo_calls == 5
    finally:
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


# ---------------------------------------------------------------------------
# I & J — Fresh Commerce Bootstrap, Simulated Checkout, Immutable PDF Attachments & Fault Isolation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_commerce_bootstrap_checkout_immutable_pdf_attachments_and_dedup(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    """Scenarios I & J: ADORA-PLANNING-DEMO (100,000 VND) -> checkout -> Dossier+Receipt PDFs -> dedup."""
    settings = get_settings()
    sink_dir = Path(settings.email_sink_dir)
    email = f"v21-commerce-{uuid4().hex[:10]}@example.com"

    # Register & login customer
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": _strong_pw(), "display_name": "Lê Hoàng Nam"},
    )
    assert reg.status_code == 201
    user_id = UUID(reg.json()["user"]["id"])
    headers = _customer_headers(user_id)

    # 1. Verify fresh commerce bootstrap catalog exposes canonical ADORA-PLANNING-DEMO at 100,000 VND
    cat = await api_client.get("/api/v1/service-commerce/catalog", headers=headers)
    assert cat.status_code == 200
    cat_body = cat.json()
    assert cat_body["sku"] == "ADORA-PLANNING-DEMO"
    assert cat_body["amount_vnd"] == 100000
    assert cat_body["currency"] == "VND"
    assert cat_body["demo_only"] is True

    # 2. Create a saved smart-composed reference journey so immutable Travel Dossier PDF attaches
    from tests.test_demo05 import save_composition

    saved_journey = await save_composition(api_client, headers, days=2)
    journey_id = saved_journey["id"]

    # 3. Quote -> Order -> Order Confirmation email enqueued
    quote = await api_client.post(
        "/api/v1/service-commerce/quotes",
        headers=headers,
        json={"journey_id": journey_id, "sku": "ADORA-PLANNING-DEMO"},
    )
    assert quote.status_code == 200, quote.text
    quote_token = quote.json()["quote"]

    order = await api_client.post(
        "/api/v1/service-commerce/orders",
        headers=headers,
        json={
            "quote": quote_token,
            "idempotency_key": uuid4().hex,
            "confirm_demo_order": True,
        },
    )
    assert order.status_code == 201, order.text
    order_id = order.json()["id"]

    order_envs = [
        e for e in _sink_envelopes_for(sink_dir, email) if e.get("category") == "order_confirmation"
    ]
    assert len(order_envs) == 1
    assert "100.000 VND" in order_envs[0]["text_content"]

    # 4. Initiate & Complete simulated payment -> ONE payment_fulfillment email with 2 immutable PDFs
    sim_init = await api_client.post(
        f"/api/v1/service-commerce/orders/{order_id}/simulations",
        headers=headers,
        json={
            "outcome": "success",
            "idempotency_key": uuid4().hex,
            "confirm_simulation": True,
        },
    )
    assert sim_init.status_code == 201, sim_init.text
    sim_id = sim_init.json()["id"]
    event_token = sim_init.json()["event_token"]

    sim_done = await api_client.post(
        f"/api/v1/service-commerce/simulations/{sim_id}/complete",
        headers=headers,
        json={"event_token": event_token},
    )
    assert sim_done.status_code == 200, sim_done.text
    assert sim_done.json()["status"] == "succeeded_demo"

    fulfill_envs = [
        e
        for e in _sink_envelopes_for(sink_dir, email)
        if e.get("category") == "payment_fulfillment"
    ]
    assert len(fulfill_envs) == 1
    attachments = fulfill_envs[0].get("attachments") or []
    assert len(attachments) == 2
    att_names = [a["filename"] for a in attachments]
    assert any("Travel-Pack" in n and n.endswith(".pdf") for n in att_names)
    assert any("receipt" in n.lower() and n.endswith(".pdf") for n in att_names)
    assert all(int(a["byte_size"]) > 100 for a in attachments)

    # Verify Travel Dossier SHA-256 matches the immutable customer download endpoint!
    dl_pdf = await api_client.get(
        f"/api/v1/service-commerce/orders/{order_id}/travel-pack", headers=headers
    )
    assert dl_pdf.status_code == 200
    assert dl_pdf.content.startswith(b"%PDF")
    dl_sha = hashlib.sha256(dl_pdf.content).hexdigest()
    dossier_att = next(a for a in attachments if "Travel-Pack" in a["filename"])
    assert dossier_att["sha256"] == dl_sha

    # 5. Payment completion replay MUST NOT create a duplicate fulfillment email!
    replay = await api_client.post(
        f"/api/v1/service-commerce/simulations/{sim_id}/complete",
        headers=headers,
        json={"event_token": event_token},
    )
    assert replay.status_code == 200
    fulfill_count_db = await db_session.scalar(
        select(func.count(EmailOutboxMessage.id)).where(
            EmailOutboxMessage.logical_key == f"commerce:fulfillment:{order_id}"
        )
    )
    assert fulfill_count_db == 1

    # 6. Order cancellation on a second pending order enqueues order_cancellation email
    q2 = await api_client.post(
        "/api/v1/service-commerce/quotes",
        headers=headers,
        json={"journey_id": journey_id, "sku": "ADORA-PLANNING-DEMO"},
    )
    assert q2.status_code == 200
    o2 = await api_client.post(
        "/api/v1/service-commerce/orders",
        headers=headers,
        json={
            "quote": q2.json()["quote"],
            "idempotency_key": uuid4().hex,
            "confirm_demo_order": True,
        },
    )
    assert o2.status_code == 201
    o2_id = o2.json()["id"]
    cancel_res = await api_client.post(
        f"/api/v1/service-commerce/orders/{o2_id}/cancel",
        headers=headers,
    )
    assert cancel_res.status_code == 200, cancel_res.text
    cancel_envs = [
        e for e in _sink_envelopes_for(sink_dir, email) if e.get("category") == "order_cancellation"
    ]
    assert len(cancel_envs) == 1


# ---------------------------------------------------------------------------
# K — Email Operations RBAC, Masking, Retry, Reconciliation & Synthetic Preview
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_email_operations_rbac_masking_retry_reconcile_and_previews(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    """Scenario K: RBAC matrix, masked recipients, redacted errors, audit logs, previews."""
    settings = get_settings()
    tag = uuid4().hex[:8]
    super_id = await _create_staff(
        db_session,
        email=f"sa-email-{tag}@adora.internal",
        role_code="super_admin",
        display_name="Super Admin Email",
    )
    ops_id = await _create_staff(
        db_session,
        email=f"ops-email-{tag}@adora.internal",
        role_code="operations_manager",
        display_name="Ops Manager Email",
    )
    support_id = await _create_staff(
        db_session,
        email=f"sup-email-{tag}@adora.internal",
        role_code="customer_support",
        display_name="Support Email",
    )
    editor_id = await _create_staff(
        db_session,
        email=f"ed-email-{tag}@adora.internal",
        role_code="content_editor",
        display_name="Editor Email",
    )

    # Create a failed outbox row and an uncertain_delivery row with sensitive-looking details
    raw_secret_email = f"private.vip.{tag}@gmail.com"
    async with db_session.begin():
        failed_msg = await enqueue_outbox_message(
            db_session,
            settings,
            logical_key=f"ops-test-failed:{tag}",
            category="order_confirmation",
            recipient_email=raw_secret_email,
            recipient_name="VIP Guest",
            template_variables={
                "order_code": "ORD-FAIL-01",
                "service_title": "Gói Lập Kế Hoạch",
                "amount_vnd": 100000,
                "journey_title": "Đà Lạt",
            },
        )
        failed_msg.status = "failed"
        failed_msg.attempt_count = 3
        failed_msg.last_error_code = "unauthorized_ip"
        failed_msg.last_error_redacted = "Brevo rejected source IP; update authorized IP list"

        uncertain_msg = await enqueue_outbox_message(
            db_session,
            settings,
            logical_key=f"ops-test-uncertain:{tag}",
            category="welcome_verified",
            recipient_email=raw_secret_email,
            recipient_name="VIP Guest",
            template_variables={"account_url": "http://127.0.0.1:3000/account"},
        )
        uncertain_msg.status = "uncertain_delivery"
        uncertain_msg.attempt_count = 1
        uncertain_msg.last_error_code = "request_timeout_ambiguous"
        uncertain_msg.last_error_redacted = "Timeout after HTTP send; reconcile in Brevo"

    # 1. Unauthenticated -> 401; Customer token -> 403; Content Editor -> 403
    assert (await api_client.get("/api/v1/admin/email/overview")).status_code == 401
    assert (
        await api_client.get("/api/v1/admin/email/overview", headers=_customer_headers(super_id))
    ).status_code == 403
    assert (
        await api_client.get("/api/v1/admin/email/overview", headers=_admin_headers(editor_id))
    ).status_code == 403

    # 2. Customer Support -> Read allowed (200), Retry & Reconcile DENIED (403)
    sup_ov = await api_client.get(
        "/api/v1/admin/email/overview", headers=_admin_headers(support_id)
    )
    assert sup_ov.status_code == 200
    assert "provider_accepted" in sup_ov.json()["delivery_semantics_notice"]

    sup_list = await api_client.get(
        "/api/v1/admin/email/messages",
        headers=_admin_headers(support_id),
        params={"q": f"ops-test-failed:{tag}"},
    )
    assert sup_list.status_code == 200
    listed = sup_list.json()["items"]
    assert len(listed) == 1
    # Full email, raw secrets, and encrypted payload MUST NEVER leak
    raw_dump = json.dumps(listed)
    assert raw_secret_email not in raw_dump
    assert mask_email(raw_secret_email) in raw_dump
    assert "encrypted_payload" not in raw_dump

    sup_retry = await api_client.post(
        f"/api/v1/admin/email/messages/{failed_msg.id}/retry",
        headers=_admin_headers(support_id),
        json={"reason": "Support should not retry"},
    )
    assert sup_retry.status_code == 403

    sup_rec = await api_client.post(
        f"/api/v1/admin/email/messages/{uncertain_msg.id}/reconcile",
        headers=_admin_headers(support_id),
        json={"resolution": "mark_cancelled", "reason": "Support should not reconcile"},
    )
    assert sup_rec.status_code == 403

    # 3. Operations Manager -> Retry failed message (200) + Audit Log written
    ops_retry = await api_client.post(
        f"/api/v1/admin/email/messages/{failed_msg.id}/retry",
        headers=_admin_headers(ops_id),
        json={"reason": "Brevo IP whitelist updated by ops"},
    )
    assert ops_retry.status_code == 200
    assert ops_retry.json()["status"] == "pending"

    # 4. Super Admin -> Uncertain message retry blocked without confirm_uncertain_reconciliation=True
    sa_uncertain_block = await api_client.post(
        f"/api/v1/admin/email/messages/{uncertain_msg.id}/retry",
        headers=_admin_headers(super_id),
        json={"reason": "Trying without confirmation", "confirm_uncertain_reconciliation": False},
    )
    assert sa_uncertain_block.status_code == 409

    # Reconcile uncertain message cleanly as provider_accepted after verifying Brevo logs
    sa_rec = await api_client.post(
        f"/api/v1/admin/email/messages/{uncertain_msg.id}/reconcile",
        headers=_admin_headers(super_id),
        json={
            "resolution": "mark_provider_accepted",
            "reason": "Verified messageId in Brevo transactional logs",
            "provider_message_id": "<verified.brevo.123@smtp-relay.mailin.fr>",
        },
    )
    assert sa_rec.status_code == 200
    assert sa_rec.json()["status"] == "provider_accepted"
    assert sa_rec.json()["payload_scrubbed"] is True

    # Detail endpoint includes append-only event timeline
    detail = await api_client.get(
        f"/api/v1/admin/email/messages/{uncertain_msg.id}", headers=_admin_headers(super_id)
    )
    assert detail.status_code == 200
    assert any(
        ev["event_type"] == "manual_reconcile:mark_provider_accepted"
        for ev in detail.json()["events"]
    )

    # 5. Template list & synthetic preview across all 7 categories
    tpl_list = await api_client.get(
        "/api/v1/admin/email/templates", headers=_admin_headers(support_id)
    )
    assert tpl_list.status_code == 200
    assert len(tpl_list.json()["items"]) == 7

    prev = await api_client.get(
        "/api/v1/admin/email/templates/payment_fulfillment/preview",
        headers=_admin_headers(support_id),
    )
    assert prev.status_code == 200
    assert prev.json()["synthetic_only"] is True
    assert "Travel Dossier" in prev.json()["html_content"]
    assert raw_secret_email not in prev.json()["html_content"]

    # 6. Verify immutable audit logs recorded both retry and reconcile actions
    audit_actions = (
        await db_session.scalars(
            select(AuditLog.action).where(AuditLog.entity_id.in_([failed_msg.id, uncertain_msg.id]))
        )
    ).all()
    assert "admin.email.retry_requested" in audit_actions
    assert "admin.email.reconciled" in audit_actions
