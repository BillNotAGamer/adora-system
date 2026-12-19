"""Regression tests for ADORA CLOUD-01C-R3 Brevo operational vs test-mode separation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.modules.email.outbox import _check_operational_brevo_guard
from app.modules.email.providers import ProviderSendResult


def _base_settings(**overrides: object) -> Settings:
    data: dict[str, object] = {
        "environment": "production",
        "auth_cookie_secure": True,
        "jwt_signing_key": SecretStr("x" * 40),
        "email_otp_hmac_key": SecretStr("o" * 40),
        "email_outbox_encryption_key": SecretStr("e" * 40),
        "brevo_api_key": SecretStr("b" * 40),
        "email_provider": "brevo",
        "email_delivery_mode": "brevo",
        "email_operational_enabled": True,
        "brevo_live_test_enabled": False,
        "brevo_test_recipient": None,
        "brevo_live_test_max_messages": 1,
        "email_from_address": "sender@example.com",
    }
    data.update(overrides)
    return Settings(**data)


@pytest.mark.parametrize(
    ("overrides", "profile"),
    [
        ({}, "operational"),
        ({"email_operational_enabled": False}, "brevo"),
        (
            {"email_operational_enabled": False, "brevo_live_test_enabled": True},
            "controlled_live_test",
        ),
        ({"email_delivery_mode": "disabled"}, "disabled"),
        ({"environment": "test", "email_delivery_mode": "local_sink"}, "local_sink"),
    ],
)
def test_operations_studio_reports_the_configured_delivery_state(
    overrides: dict[str, object], profile: str
) -> None:
    settings = Settings.model_construct(**{**_base_settings().model_dump(), **overrides})
    assert settings.email_delivery_profile == profile


def test_operational_mode_rejects_naive_operational_since() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        _base_settings(email_operational_since="2026-12-19T00:00:00")


def test_operational_guard_allows_any_recipient_without_test_flags() -> None:
    settings = _base_settings(
        email_operational_enabled=True,
        brevo_live_test_enabled=False,
        brevo_test_recipient=None,
        brevo_live_test_max_messages=1,
        email_operational_since="2026-12-18T00:00:00+00:00",
    )
    msg = SimpleNamespace(
        id=uuid4(),
        provider_name="brevo",
        created_at=datetime(2026, 12, 19, 1, 0, tzinfo=UTC),
    )
    status, code, detail = _check_operational_brevo_guard(settings, msg=msg)  # type: ignore[arg-type]
    assert (status, code, detail) == (None, None, None)


def test_operational_guard_blocks_missing_or_placeholder_api_key() -> None:
    for bad_key in (None, SecretStr(""), SecretStr("replace_with_real_key")):
        settings = _base_settings(brevo_api_key=bad_key)
        msg = SimpleNamespace(id=uuid4(), provider_name=None, created_at=datetime.now(UTC))
        status, code, _ = _check_operational_brevo_guard(settings, msg=msg)  # type: ignore[arg-type]
        assert status == "failed"
        assert code == "brevo_api_key_missing"


def test_operational_guard_blocks_historical_and_prior_local_sink_replay() -> None:
    cutoff = datetime(2026, 12, 19, 0, 0, tzinfo=UTC)
    settings = _base_settings(email_operational_since=cutoff.isoformat())

    old_msg = SimpleNamespace(
        id=uuid4(),
        provider_name=None,
        created_at=cutoff - timedelta(seconds=1),
    )
    status, code, _ = _check_operational_brevo_guard(settings, msg=old_msg)  # type: ignore[arg-type]
    assert status == "cancelled"
    assert code == "historical_message_blocked_in_operational_mode"

    sink_msg = SimpleNamespace(
        id=uuid4(),
        provider_name="local_sink",
        created_at=cutoff + timedelta(minutes=5),
    )
    status2, code2, _ = _check_operational_brevo_guard(settings, msg=sink_msg)  # type: ignore[arg-type]
    assert status2 == "cancelled"
    assert code2 == "historical_message_blocked_in_operational_mode"


@pytest.mark.asyncio
async def test_operational_mode_delivers_multiple_recipients_without_test_quota(
    tmp_path: Path,
) -> None:
    """In operational mode, >8 emails to distinct recipients bypass test quota/allowlist."""
    import os

    if not os.getenv("ADORA_DISPOSABLE_TOKEN"):
        pytest.skip("Requires disposable PostgreSQL test DB")

    from sqlalchemy import delete, select

    from app.domain.models.email_ops import EmailLiveQuotaLedger, EmailOutboxMessage
    from app.infrastructure.database import AsyncSessionFactory as SessionLocal
    from app.modules.email.outbox import (
        LIVE_QUOTA_SCOPE_KEY,
        claim_due_outbox_messages,
        enqueue_outbox_message,
        process_claimed_outbox_message,
    )

    tag = uuid4().hex[:8]
    sink_dir = tmp_path / "never-used-sink"
    op_settings = _base_settings(
        email_sink_dir=sink_dir,
        email_operational_since=(datetime.now(UTC) - timedelta(seconds=5)).isoformat(),
    )
    sent_recipients: list[str] = []

    class _FakeBrevo:
        provider_name = "brevo"

        async def send(self, req: object) -> ProviderSendResult:
            sent_recipients.append(req.recipient_email)  # type: ignore[attr-defined]
            return ProviderSendResult(
                outcome="provider_accepted",
                provider_name="brevo",
                provider_message_id=f"<op-{len(sent_recipients)}@smtp-relay.mailin.fr>",
                http_status=201,
            )

    created_ids = []
    try:
        async with SessionLocal() as s, s.begin():
            for i in range(10):
                m = await enqueue_outbox_message(
                    s,
                    op_settings,
                    logical_key=f"op-multi:{tag}:{i}",
                    category="welcome_verified",
                    recipient_email=f"customer{i}.{tag}@example.org",
                    recipient_name=f"Khách {i}",
                    template_variables={
                        "account_url": "https://adora-system-five.vercel.app/account"
                    },
                )
                created_ids.append(m.id)
            # Duplicate logical_key must deduplicate cleanly
            dup = await enqueue_outbox_message(
                s,
                op_settings,
                logical_key=f"op-multi:{tag}:0",
                category="welcome_verified",
                recipient_email=f"customer0.{tag}@example.org",
                recipient_name="Khách 0",
                template_variables={"account_url": "https://adora-system-five.vercel.app/account"},
            )
            assert dup.id == created_ids[0]

        async with SessionLocal() as s, s.begin():
            claimed = await claim_due_outbox_messages(
                s, op_settings, worker_id=f"op-worker-{tag}", limit=20
            )
        for mid in claimed:
            if mid not in created_ids:
                continue
            async with SessionLocal() as s:
                outcome = await process_claimed_outbox_message(
                    s,
                    op_settings,
                    message_id=mid,
                    worker_id=f"op-worker-{tag}",
                    provider_override=_FakeBrevo(),
                )
                assert outcome == "provider_accepted"

        assert len(sent_recipients) == 10
        assert len(set(sent_recipients)) == 10
        assert not sink_dir.exists()

        # Verify EmailLiveQuotaLedger was NOT touched by operational mode
        async with SessionLocal() as s:
            ledger = await s.get(EmailLiveQuotaLedger, LIVE_QUOTA_SCOPE_KEY)
            assert ledger is None

        # Verify kill switch (email_delivery_mode=disabled) cancels without calling provider
        kill_settings = _base_settings(
            email_delivery_mode="disabled", email_operational_enabled=True
        )
        async with SessionLocal() as s, s.begin():
            km = await enqueue_outbox_message(
                s,
                kill_settings,
                logical_key=f"op-kill:{tag}",
                category="welcome_verified",
                recipient_email=f"kill.{tag}@example.org",
                recipient_name="Kill",
                template_variables={"account_url": "https://adora-system-five.vercel.app/account"},
            )
            km.status = "processing"
            km.lease_owner = f"kill-w-{tag}"
            km.lease_expires_at = datetime.now(UTC) + timedelta(seconds=60)
            created_ids.append(km.id)
        async with SessionLocal() as s:
            k_out = await process_claimed_outbox_message(
                s, kill_settings, message_id=km.id, worker_id=f"kill-w-{tag}"
            )
            assert k_out == "cancelled"

        # Verify provider error never silently falls back to local_sink
        class _FailBrevo:
            provider_name = "brevo"

            async def send(self, req: object) -> ProviderSendResult:
                del req
                return ProviderSendResult(
                    outcome="retryable_failure",
                    provider_name="brevo",
                    http_status=429,
                    error_code="rate_limited",
                    error_redacted="Brevo rate limited",
                )

        async with SessionLocal() as s, s.begin():
            fm = await enqueue_outbox_message(
                s,
                op_settings,
                logical_key=f"op-fail:{tag}",
                category="welcome_verified",
                recipient_email=f"fail.{tag}@example.org",
                recipient_name="Fail",
                template_variables={"account_url": "https://adora-system-five.vercel.app/account"},
            )
            fm.status = "processing"
            fm.lease_owner = f"fail-w-{tag}"
            fm.lease_expires_at = datetime.now(UTC) + timedelta(seconds=60)
            created_ids.append(fm.id)
        async with SessionLocal() as s:
            f_out = await process_claimed_outbox_message(
                s,
                op_settings,
                message_id=fm.id,
                worker_id=f"fail-w-{tag}",
                provider_override=_FailBrevo(),
            )
            assert f_out == "retry_scheduled"
            refreshed = await s.scalar(
                select(EmailOutboxMessage).where(EmailOutboxMessage.id == fm.id)
            )
            assert refreshed is not None
            assert refreshed.provider_name == "brevo"
            assert not sink_dir.exists()
    finally:
        async with SessionLocal() as s, s.begin():
            if created_ids:
                await s.execute(
                    delete(EmailOutboxMessage).where(EmailOutboxMessage.id.in_(created_ids))
                )
