"""Comprehensive PostgreSQL + Redis integration tests for ADORA V2-03
Customer Identity Lifecycle & Personal Account APIs.
"""

from __future__ import annotations

import json
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.config import get_settings
from app.domain.models.email_ops import EmailOtpChallenge
from app.domain.models.identity import AuthActionToken, User
from app.modules.identity.security import hash_action_token, hash_refresh_token
from tests.verified_accounts import mark_email_verified


def _unique_email(tag: str) -> str:
    return f"v203-{tag}-{uuid4().hex[:10]}@example.com"


def _extract_token_from_sink(sink_dir: Path, recipient_email: str, purpose: str) -> str:
    matches: list[tuple[str, dict[str, object]]] = []
    for path in sorted(sink_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("recipient_email") == recipient_email and payload.get("purpose") == purpose:
            matches.append((path.name, payload))
    assert matches, f"No {purpose} email envelope found for {recipient_email}"
    latest = matches[-1][1]
    action_url = str(latest["action_url"])
    qs = parse_qs(urlparse(action_url).query)
    token = qs.get("token", [""])[0]
    assert token, "Action URL missing token parameter"
    return token


async def _end_cooldown(
    connection: AsyncConnection,
    email: str,
    model: type[AuthActionToken] | type[EmailOtpChallenge],
) -> None:
    """Age earlier requests past the resend cooldown instead of waiting for it."""
    user_id = select(User.id).where(User.email == email).scalar_subquery()
    await connection.execute(
        update(model)
        .where(model.user_id == user_id)
        .values(created_at=datetime.now(UTC) - timedelta(minutes=2))
    )


@pytest.mark.asyncio
async def test_email_verification_lifecycle_and_single_use_enforcement(
    api_client: httpx.AsyncClient,
    database_connection: AsyncConnection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with tempfile.TemporaryDirectory(prefix="adora-v203-sink-") as tmp_dir:
        sink = Path(tmp_dir)
        monkeypatch.setenv("ADORA_EMAIL_DELIVERY_MODE", "local_sink")
        monkeypatch.setenv("ADORA_EMAIL_SINK_DIR", str(sink))
        get_settings.cache_clear()
        try:
            email = _unique_email("verify")
            reg = await api_client.post(
                "/api/v1/auth/register",
                json={
                    "email": email,
                    "password": "AdoraVerifyPass9!",
                    "display_name": "Minh Anh",
                },
            )
            assert reg.status_code == 201
            assert reg.json()["user"]["email_verified"] is False
            assert reg.json()["verification_dispatched"] is True

            first_token = _extract_token_from_sink(sink, email, "email_verification")

            # An immediate repeat gets the same answer but sends nothing new
            early = await api_client.post(
                "/api/v1/auth/resend-verification",
                json={"email": email},
            )
            assert early.status_code == 202
            assert _extract_token_from_sink(sink, email, "email_verification") == first_token

            # After the cooldown, resending revokes the older token and issues a fresh one
            await _end_cooldown(database_connection, email, EmailOtpChallenge)
            resend = await api_client.post(
                "/api/v1/auth/resend-verification",
                json={"email": email},
            )
            assert resend.status_code == 202
            assert resend.json() == early.json()
            second_token = _extract_token_from_sink(sink, email, "email_verification")
            assert second_token != first_token

            # Unknown email returns identical 202 (enumeration resistant)
            resend_unknown = await api_client.post(
                "/api/v1/auth/resend-verification",
                json={"email": _unique_email("ghost")},
            )
            assert resend_unknown.status_code == 202
            assert resend_unknown.json()["message"] == resend.json()["message"]

            # Old revoked token rejected
            old_verify = await api_client.post(
                "/api/v1/auth/verify-email",
                json={"token": first_token},
            )
            assert old_verify.status_code == 400

            # Latest token succeeds once
            ok_verify = await api_client.post(
                "/api/v1/auth/verify-email",
                json={"token": second_token},
            )
            assert ok_verify.status_code == 200
            assert ok_verify.json()["verified"] is True

            # Single-use replay rejected
            replay = await api_client.post(
                "/api/v1/auth/verify-email",
                json={"token": second_token},
            )
            assert replay.status_code == 400

            # Login confirms verified flag persisted
            login = await api_client.post(
                "/api/v1/auth/login",
                json={
                    "email": email,
                    "password": "AdoraVerifyPass9!",
                    "client_type": "mobile",
                },
            )
            assert login.status_code == 200
            assert login.json()["user"]["email_verified"] is True
        finally:
            get_settings.cache_clear()


@pytest.mark.asyncio
async def test_forgot_and_reset_password_revokes_all_sessions_and_access_tokens_immediately(
    api_client: httpx.AsyncClient,
    database_connection: AsyncConnection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with tempfile.TemporaryDirectory(prefix="adora-v203-reset-") as tmp_dir:
        sink = Path(tmp_dir)
        monkeypatch.setenv("ADORA_EMAIL_DELIVERY_MODE", "local_sink")
        monkeypatch.setenv("ADORA_EMAIL_SINK_DIR", str(sink))
        get_settings.cache_clear()
        try:
            email = _unique_email("reset")
            reg = await api_client.post(
                "/api/v1/auth/register",
                json={
                    "email": email,
                    "password": "InitialSecret9!",
                    "display_name": "Reset Tester",
                },
            )
            assert reg.status_code == 201

            login = await api_client.post(
                "/api/v1/auth/login",
                json={
                    "email": email,
                    "password": "InitialSecret9!",
                    "client_type": "mobile",
                },
            )
            assert login.status_code == 200
            old_access = login.json()["access_token"]
            old_refresh = login.json()["refresh_token"]

            # Forgot password generic response for both known & unknown emails
            known_req = await api_client.post(
                "/api/v1/auth/forgot-password",
                json={"email": email},
            )
            unknown_req = await api_client.post(
                "/api/v1/auth/forgot-password",
                json={"email": _unique_email("nobody")},
            )
            assert known_req.status_code == unknown_req.status_code == 202
            assert known_req.json()["message"] == unknown_req.json()["message"]

            reset_token = _extract_token_from_sink(sink, email, "password_reset")

            # An immediate repeat gets the same answer but sends nothing new
            early_req = await api_client.post(
                "/api/v1/auth/forgot-password",
                json={"email": email},
            )
            assert early_req.status_code == 202
            assert early_req.json() == known_req.json()
            assert _extract_token_from_sink(sink, email, "password_reset") == reset_token

            # Verify expired token rejection on a synthetic second request first
            await _end_cooldown(database_connection, email, AuthActionToken)
            expired_req = await api_client.post(
                "/api/v1/auth/forgot-password",
                json={"email": email},
            )
            assert expired_req.status_code == 202
            fresh_token = _extract_token_from_sink(sink, email, "password_reset")
            assert fresh_token != reset_token

            # Expire fresh token manually to verify expiry enforcement, then request one more
            now = datetime.now(UTC)
            await database_connection.execute(
                update(AuthActionToken)
                .where(AuthActionToken.token_hash == hash_action_token(fresh_token))
                .values(created_at=now - timedelta(hours=2), expires_at=now - timedelta(hours=1))
            )
            expired_resp = await api_client.post(
                "/api/v1/auth/reset-password",
                json={"token": fresh_token, "new_password": "UpdatedSecret9!"},
            )
            assert expired_resp.status_code == 400

            # Request valid token and complete reset
            valid_req = await api_client.post(
                "/api/v1/auth/forgot-password",
                json={"email": email},
            )
            assert valid_req.status_code == 202
            valid_token = _extract_token_from_sink(sink, email, "password_reset")

            reset_resp = await api_client.post(
                "/api/v1/auth/reset-password",
                json={"token": valid_token, "new_password": "UpdatedSecret9!"},
            )
            assert reset_resp.status_code == 200
            assert "access_token" not in reset_resp.json()

            # Replay of consumed token rejected
            replay = await api_client.post(
                "/api/v1/auth/reset-password",
                json={"token": valid_token, "new_password": "AnotherSecret9!"},
            )
            assert replay.status_code == 400

            # Prior access token IMMEDIATELY invalidated (tokens_valid_after)
            old_me = await api_client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {old_access}"},
            )
            assert old_me.status_code == 401

            # Prior refresh token revoked
            old_ref = await api_client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": old_refresh, "client_type": "mobile"},
            )
            assert old_ref.status_code == 401

            # Old password fails; new password succeeds
            bad_login = await api_client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "InitialSecret9!", "client_type": "mobile"},
            )
            assert bad_login.status_code == 401

            good_login = await api_client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "UpdatedSecret9!", "client_type": "mobile"},
            )
            assert good_login.status_code == 200
            new_me = await api_client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {good_login.json()['access_token']}"},
            )
            assert new_me.status_code == 200
        finally:
            get_settings.cache_clear()


@pytest.mark.asyncio
async def test_profile_sessions_change_password_and_cross_account_isolation(
    api_client: httpx.AsyncClient,
) -> None:
    email_a = _unique_email("acct-a")
    email_b = _unique_email("acct-b")
    for em, name in ((email_a, "Khách A"), (email_b, "Khách B")):
        r = await api_client.post(
            "/api/v1/auth/register",
            json={"email": em, "password": "StrongAccount9!", "display_name": name},
        )
        assert r.status_code == 201
    await mark_email_verified(email_a, email_b)

    login_a1 = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email_a, "password": "StrongAccount9!", "client_type": "mobile"},
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/131.0"},
    )
    login_a2 = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email_a, "password": "StrongAccount9!", "client_type": "mobile"},
        headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X) Safari/605.1"},
    )
    login_b = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email_b, "password": "StrongAccount9!", "client_type": "mobile"},
    )
    assert login_a1.status_code == login_a2.status_code == login_b.status_code == 200

    access_a1 = login_a1.json()["access_token"]
    refresh_a1 = login_a1.json()["refresh_token"]
    access_a2 = login_a2.json()["access_token"]
    refresh_a2 = login_a2.json()["refresh_token"]
    access_b = login_b.json()["access_token"]

    # Profile update & clear preferences
    patch_prof = await api_client.patch(
        "/api/v1/account/profile",
        headers={"Authorization": f"Bearer {access_a1}"},
        json={
            "display_name": "Lan Anh Cao Nguyên",
            "preferred_language": "vi",
            "travel_preferences": {
                "preferred_pace": "slow",
                "budget_tier": "comfortable",
                "interests": ["nature", "coffee"],
                "avoid_flight": True,
                "opt_in_concierge_defaults": False,
            },
            "ai_consent_default": True,
        },
    )
    assert patch_prof.status_code == 200
    assert patch_prof.json()["display_name"] == "Lan Anh Cao Nguyên"
    assert patch_prof.json()["travel_preferences"]["interests"] == ["nature", "coffee"]
    assert patch_prof.json()["ai_consent_default"] is True

    # Active sessions list marks current session accurately without leaking token_hash
    sessions_resp = await api_client.get(
        "/api/v1/account/sessions",
        headers={
            "Authorization": f"Bearer {access_a1}",
            "X-Adora-Current-Session-Hash": hash_refresh_token(refresh_a1),
        },
    )
    assert sessions_resp.status_code == 200
    assert "token_hash" not in sessions_resp.text
    sessions = sessions_resp.json()["sessions"]
    assert len(sessions) == 2
    assert sum(1 for s in sessions if s["is_current"]) == 1

    # Cross-account isolation: User B cannot revoke User A's session
    other_session_id = next(s["id"] for s in sessions if not s["is_current"])
    cross_revoke = await api_client.delete(
        f"/api/v1/account/sessions/{other_session_id}",
        headers={"Authorization": f"Bearer {access_b}"},
    )
    assert cross_revoke.status_code == 404

    # Revoke-others invalidates Session A2's refresh AND access token immediately
    revoke_others = await api_client.post(
        "/api/v1/account/sessions/revoke-others",
        headers={
            "Authorization": f"Bearer {access_a1}",
            "X-Adora-Current-Session-Hash": hash_refresh_token(refresh_a1),
        },
    )
    assert revoke_others.status_code == 200
    assert revoke_others.json()["revoked_count"] == 1
    fresh_access_a1 = revoke_others.json()["access_token"]

    # Session A2 access & refresh are both rejected
    a2_me = await api_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {access_a2}"}
    )
    assert a2_me.status_code == 401
    a2_ref = await api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_a2, "client_type": "mobile"}
    )
    assert a2_ref.status_code == 401

    # Change password rejects wrong current password and unchanged password
    wrong_pw = await api_client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {fresh_access_a1}"},
        json={
            "current_password": "WrongPassword9!",
            "new_password": "ChangedSecret9!",
            "client_type": "mobile",
        },
    )
    assert wrong_pw.status_code == 401

    same_pw = await api_client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {fresh_access_a1}"},
        json={
            "current_password": "StrongAccount9!",
            "new_password": "StrongAccount9!",
            "client_type": "mobile",
        },
    )
    assert same_pw.status_code == 422

    changed = await api_client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {fresh_access_a1}"},
        json={
            "current_password": "StrongAccount9!",
            "new_password": "ChangedSecret9!",
            "client_type": "mobile",
        },
    )
    assert changed.status_code == 200
    post_change_access = changed.json()["access_token"]
    # Old token invalidated, new token works
    old_after_change = await api_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {fresh_access_a1}"}
    )
    assert old_after_change.status_code == 401
    new_after_change = await api_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {post_change_access}"}
    )
    assert new_after_change.status_code == 200


@pytest.mark.asyncio
async def test_account_conversations_journeys_rename_and_delete_isolation(
    api_client: httpx.AsyncClient,
) -> None:
    email_a = _unique_email("conv-a")
    email_b = _unique_email("conv-b")
    for em, name in ((email_a, "Owner A"), (email_b, "Owner B")):
        await api_client.post(
            "/api/v1/auth/register",
            json={"email": em, "password": "StrongJourney9!", "display_name": name},
        )
    await mark_email_verified(email_a, email_b)
    tok_a = (
        await api_client.post(
            "/api/v1/auth/login",
            json={"email": email_a, "password": "StrongJourney9!", "client_type": "mobile"},
        )
    ).json()["access_token"]
    tok_b = (
        await api_client.post(
            "/api/v1/auth/login",
            json={"email": email_b, "password": "StrongJourney9!", "client_type": "mobile"},
        )
    ).json()["access_token"]

    # Create authenticated conversation with Da Lat 3-day itinerary
    conv = await api_client.post(
        "/api/v1/concierge/conversations",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={
            "ai_consent": False,
            "initial_message": "Đi Đà Lạt 3 ngày từ TP.HCM, nhịp đi thong thả, thích thiên nhiên.",
            "client_request_key": f"req-{uuid4().hex[:8]}",
        },
    )
    assert conv.status_code == 201
    conv_id = conv.json()["id"]

    # Rename conversation
    renamed = await api_client.patch(
        f"/api/v1/concierge/conversations/{conv_id}",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"title": "Đà Lạt Mùa Thông Riêng"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Đà Lạt Mùa Thông Riêng"

    # Cross-account rename blocked
    cross_rename = await api_client.patch(
        f"/api/v1/concierge/conversations/{conv_id}",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"title": "Stolen Title"},
    )
    assert cross_rename.status_code == 404

    # Save journey from conversation
    saved = await api_client.post(
        f"/api/v1/concierge/conversations/{conv_id}/save-journey",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"title": "Hành trình Đà Lạt Lưu V2-03", "confirm_save": True},
    )
    assert saved.status_code == 201
    journey_id = saved.json()["journey_id"]

    # Overview & collections reflect real counts
    overview = await api_client.get(
        "/api/v1/account/overview",
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert overview.status_code == 200
    assert overview.json()["counts"]["saved_journeys"] == 1
    assert overview.json()["counts"]["conversations"] == 1

    # Deleting conversation does NOT delete independently saved journey
    del_conv = await api_client.delete(
        f"/api/v1/concierge/conversations/{conv_id}",
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert del_conv.status_code == 204

    journeys = await api_client.get(
        "/api/v1/account/journeys?kind=saved",
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert journeys.status_code == 200
    assert journeys.json()["total"] == 1
    assert journeys.json()["items"][0]["id"] == journey_id

    # Rename saved journey
    ren_j = await api_client.patch(
        f"/api/v1/account/journeys/{journey_id}",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"title": "Đà Lạt Đã Đổi Tên"},
    )
    assert ren_j.status_code == 200
    assert ren_j.json()["title"] == "Đà Lạt Đã Đổi Tên"

    # Delete unordered saved journey succeeds cleanly
    del_j = await api_client.delete(
        f"/api/v1/account/journeys/{journey_id}",
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert del_j.status_code == 200
    assert del_j.json()["action"] == "deleted"

    # User B sees completely empty account
    overview_b = await api_client.get(
        "/api/v1/account/overview",
        headers={"Authorization": f"Bearer {tok_b}"},
    )
    assert overview_b.status_code == 200
    assert overview_b.json()["counts"]["saved_journeys"] == 0
    assert overview_b.json()["counts"]["conversations"] == 0
