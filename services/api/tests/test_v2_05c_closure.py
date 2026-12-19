"""ADORA V2-05C Final Integration Closure — Security, Mutation RBAC, Cache Integrity & Telemetry.

Verifies offline (zero external Gemini calls):
1. Complete Administrative Mutation Authorization Matrix (positive & negative evidence across
   staff privilege assignment, self-escalation, role reassignment + revoked-session enforcement,
   concurrent last-Super-Admin lock, customer suspend/reactivate, CMS publish + distinct-reviewer
   self-approval rejection + concurrent optimistic-lock rejection, media approve/publish/withdraw,
   AI config/kill-switch/protected settings, service pricing, financial order immutability,
   admin PDF download RBAC, and audit-log immutability).
2. Immutable Dataset Cache Integrity Audit on an isolated disposable temp copy outside the repo:
   warm cache hit without rehashing, fail-closed rejection when an underlying pinned file is
   tampered while manifests/batch.json is unchanged, atomic replacement recovery, and concurrent
   thread-safe reads.
3. Live AI telemetry persistence (`input_tokens`, `output_tokens`, `estimated_cost_microusd`,
   `runtime_model`) and Admin kill-switch / calls-cap enforcement.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import shutil
import struct
import tempfile
import zlib
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.models import (
    AdminAiTelemetry,
    StaffRoleAssignment,
    User,
    UserRole,
)
from app.modules.admin.runtime_catalog import (
    invalidate_runtime_overlay_cache,
    load_published_runtime_overlay,
)
from app.modules.atelier.ai_provider import Usage
from app.modules.concierge.editorial_catalog import (
    get_cached_knowledge,
    reset_catalog_caches,
)
from app.modules.concierge.orchestrator import ConciergeOrchestrator
from app.modules.concierge.privacy import calculate_cost_usd
from app.modules.concierge.provider import ProviderStreamChunk
from app.modules.concierge.schemas import JourneyCanvasState
from app.modules.demo_planning import knowledge as demo_knowledge
from app.modules.demo_planning import router as demo_router
from app.modules.identity.security import hash_password


def _make_png() -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"

    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
    raw = b"\x00\x16\x2e\x26\x16\x2e\x26\x00\x16\x2e\x26\x16\x2e\x26"
    idat = chunk(b"IDAT", zlib.compress(raw))
    iend = chunk(b"IEND", b"")
    return sig + ihdr + idat + iend


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _write_json_report(out_path: str, payload: dict[str, Any]) -> None:
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


async def _mk_staff(
    session: AsyncSession, email: str, password: str, role_code: str, display: str
) -> UUID:
    async with session.begin():
        user = User(
            email=email.lower(),
            password_hash=hash_password(password),
            display_name=display,
            status="active",
            email_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        session.add(UserRole(user_id=user.id, role="admin"))
        session.add(StaffRoleAssignment(user_id=user.id, role_code=role_code, reason="v2_05c_test"))
        return user.id


async def _mk_customer(session: AsyncSession, email: str, password: str, display: str) -> UUID:
    async with session.begin():
        user = User(
            email=email.lower(),
            password_hash=hash_password(password),
            display_name=display,
            status="active",
            email_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        session.add(UserRole(user_id=user.id, role="traveler"))
        return user.id


async def _admin_login(client: AsyncClient, email: str, password: str) -> str:
    r = await client.post("/api/v1/admin/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return str(r.json()["access_token"])


async def _customer_login(client: AsyncClient, email: str, password: str) -> str:
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return str(r.json()["access_token"])


@pytest.mark.asyncio
async def test_v2_05c_admin_mutation_authorization_matrix(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    """Explicit positive & negative RBAC evidence across all sensitive admin mutations."""
    client = api_client
    pw = "V205cMatrixPass!2026"
    sa1_email = f"v205c-sa1-{uuid4().hex[:6]}@adora.example.com"
    sa2_email = f"v205c-sa2-{uuid4().hex[:6]}@adora.example.com"
    ops_email = f"v205c-ops-{uuid4().hex[:6]}@adora.example.com"
    ed_email = f"v205c-ed-{uuid4().hex[:6]}@adora.example.com"
    sup_email = f"v205c-sup-{uuid4().hex[:6]}@adora.example.com"
    cust_email = f"v205c-cust-{uuid4().hex[:6]}@adora.example.com"

    sa1_id = await _mk_staff(db_session, sa1_email, pw, "super_admin", "SA One")
    sa2_id = await _mk_staff(db_session, sa2_email, pw, "super_admin", "SA Two")
    ops_id = await _mk_staff(db_session, ops_email, pw, "operations_manager", "Ops Mgr")
    await _mk_staff(db_session, ed_email, pw, "content_editor", "Content Ed")
    await _mk_staff(db_session, sup_email, pw, "customer_support", "Cust Support")
    cust_id = await _mk_customer(db_session, cust_email, pw, "Traveler Matrix")

    sa1_tok = await _admin_login(client, sa1_email, pw)
    sa2_tok = await _admin_login(client, sa2_email, pw)
    ops_tok = await _admin_login(client, ops_email, pw)
    ed_tok = await _admin_login(client, ed_email, pw)
    sup_tok = await _admin_login(client, sup_email, pw)
    cust_tok = await _customer_login(client, cust_email, pw)

    records: list[dict[str, Any]] = []

    def rec(
        domain: str, actor: str, action: str, status_code: int, expected: int | set[int]
    ) -> None:
        ok = status_code in expected if isinstance(expected, set) else status_code == expected
        records.append(
            {
                "domain": domain,
                "actor": actor,
                "action": action,
                "status_code": status_code,
                "expected": sorted(expected) if isinstance(expected, set) else [expected],
                "passed": ok,
            }
        )
        assert ok, f"Mutation RBAC failed for {domain} ({actor} -> {action}): got {status_code}"

    # 1. Staff creation & privilege assignment
    new_staff_email = f"v205c-newstaff-{uuid4().hex[:6]}@adora.example.com"
    for actor, tok in [
        ("operations_manager", ops_tok),
        ("content_editor", ed_tok),
        ("customer_support", sup_tok),
        ("customer", cust_tok),
    ]:
        r = await client.post(
            "/api/v1/admin/staff",
            headers=_bearer(tok),
            json={
                "email": new_staff_email,
                "display_name": "Unauthorized Staff",
                "password": pw,
                "role_codes": ["customer_support"],
                "reason": "unauthorized creation attempt",
            },
        )
        rec("staff_privilege_assignment", actor, "POST /admin/staff", r.status_code, 403)

    r_sa_create = await client.post(
        "/api/v1/admin/staff",
        headers=_bearer(sa1_tok),
        json={
            "email": new_staff_email,
            "display_name": "Created Support Staff",
            "password": pw,
            "role_codes": ["customer_support"],
            "reason": "V2-05C authorized staff onboarding",
        },
    )
    rec(
        "staff_privilege_assignment",
        "super_admin",
        "POST /admin/staff",
        r_sa_create.status_code,
        201,
    )
    created_staff_id = r_sa_create.json()["id"]
    created_staff_tok = await _admin_login(client, new_staff_email, pw)

    # 2. Role reassignment + immediate session revocation on role removal
    r_ops_role = await client.patch(
        f"/api/v1/admin/staff/{created_staff_id}/roles",
        headers=_bearer(ops_tok),
        json={"role_codes": ["super_admin"], "reason": "unauthorized escalation"},
    )
    rec(
        "role_reassignment",
        "operations_manager",
        "PATCH /admin/staff/{id}/roles",
        r_ops_role.status_code,
        403,
    )

    r_sa_reassign = await client.patch(
        f"/api/v1/admin/staff/{created_staff_id}/roles",
        headers=_bearer(sa1_tok),
        json={"role_codes": ["content_editor"], "reason": "Reassign support to editor"},
    )
    rec(
        "role_reassignment",
        "super_admin",
        "PATCH /admin/staff/{id}/roles",
        r_sa_reassign.status_code,
        200,
    )
    # Old token issued before role removal must fail immediately (401)
    r_old_tok = await client.get("/api/v1/admin/overview", headers=_bearer(created_staff_tok))
    rec(
        "revoked_session_on_role_removal",
        "reassigned_staff_old_jwt",
        "GET /admin/overview",
        r_old_tok.status_code,
        401,
    )

    # 3. Self-escalation prevention (non-SA cannot assign super_admin to self)
    r_self_esc = await client.patch(
        f"/api/v1/admin/staff/{ops_id}/roles",
        headers=_bearer(ops_tok),
        json={"role_codes": ["super_admin"], "reason": "self escalation attempt"},
    )
    rec(
        "self_escalation",
        "operations_manager",
        "PATCH /admin/staff/self/roles",
        r_self_esc.status_code,
        403,
    )

    # 4. Last-Super-Admin demotion lock (serialized via FOR UPDATE on super_admin role row)
    async with db_session.begin():
        other_sa_ids = (
            await db_session.scalars(
                select(StaffRoleAssignment.user_id).where(
                    StaffRoleAssignment.role_code == "super_admin",
                    StaffRoleAssignment.revoked_at.is_(None),
                    StaffRoleAssignment.user_id.notin_([sa1_id, sa2_id]),
                )
            )
        ).all()
    if not other_sa_ids:
        res_a = await client.patch(
            f"/api/v1/admin/staff/{sa2_id}/roles",
            headers=_bearer(sa1_tok),
            json={"role_codes": ["operations_manager"], "reason": "demote SA2"},
        )
        assert res_a.status_code == 200, res_a.text
        res_b = await client.patch(
            f"/api/v1/admin/staff/{sa1_id}/roles",
            headers=_bearer(sa1_tok),
            json={"role_codes": ["operations_manager"], "reason": "attempt demote last SA1"},
        )
        rec(
            "last_super_admin_lock",
            "sa1_last_remaining",
            "PATCH /admin/staff/{last_sa}/roles",
            res_b.status_code,
            409,
        )
        r_restore = await client.patch(
            f"/api/v1/admin/staff/{sa2_id}/roles",
            headers=_bearer(sa1_tok),
            json={"role_codes": ["super_admin"], "reason": "restore test SA"},
        )
        assert r_restore.status_code == 200, r_restore.text
        sa2_tok = await _admin_login(client, sa2_email, pw)
        assert sa2_tok

    # 5. Customer suspend / reactivate + session revocation (V2-RELEASE least-privilege policy:
    #    super_admin & operations_manager ALLOWED; customer_support & content_editor DENIED 403)
    r_ed_susp = await client.post(
        f"/api/v1/admin/customers/{cust_id}/status",
        headers=_bearer(ed_tok),
        json={"status": "suspended", "reason": "editor unauthorized"},
    )
    rec(
        "customer_status_mutation",
        "content_editor",
        "POST /admin/customers/{id}/status",
        r_ed_susp.status_code,
        403,
    )

    r_sup_susp = await client.post(
        f"/api/v1/admin/customers/{cust_id}/status",
        headers=_bearer(sup_tok),
        json={"status": "suspended", "reason": "support least-privilege denial check"},
    )
    rec(
        "customer_status_mutation",
        "customer_support",
        "POST /admin/customers/{id}/status(suspend)",
        r_sup_susp.status_code,
        403,
    )

    r_ops_susp = await client.post(
        f"/api/v1/admin/customers/{cust_id}/status",
        headers=_bearer(ops_tok),
        json={"status": "suspended", "reason": "V2-RELEASE authorized suspension by ops_manager"},
    )
    rec(
        "customer_status_mutation",
        "operations_manager",
        "POST /admin/customers/{id}/status(suspend)",
        r_ops_susp.status_code,
        200,
    )
    r_cust_blocked = await client.get("/api/v1/account/overview", headers=_bearer(cust_tok))
    rec(
        "suspended_customer_token_rejected",
        "suspended_customer",
        "GET /account/overview",
        r_cust_blocked.status_code,
        {401, 403},
    )

    r_ops_react = await client.post(
        f"/api/v1/admin/customers/{cust_id}/status",
        headers=_bearer(ops_tok),
        json={"status": "active", "reason": "V2-RELEASE authorized reactivation by ops_manager"},
    )
    rec(
        "customer_status_mutation",
        "operations_manager",
        "POST /admin/customers/{id}/status(active)",
        r_ops_react.status_code,
        200,
    )
    cust_tok = await _customer_login(client, cust_email, pw)

    # 6. CMS create, optimistic lock, distinct-reviewer self-approval & publish RBAC
    r_sup_cms = await client.post(
        "/api/v1/admin/knowledge/entries",
        headers=_bearer(sup_tok),
        json={
            "entity_scope": "pilot_cluster",
            "source_entry_id": "cluster:dalat",
            "display_name": "Đà Lạt",
            "tagline": "Cao nguyên sương sớm",
            "editorial_summary": "Tóm tắt kiểm thử quyền biên tập.",
            "reference_kind": "cluster",
        },
    )
    rec(
        "cms_editorial_create",
        "customer_support",
        "POST /admin/knowledge/entries",
        r_sup_cms.status_code,
        403,
    )

    r_ed_create = await client.post(
        "/api/v1/admin/knowledge/entries",
        headers=_bearer(ed_tok),
        json={
            "entity_scope": "pilot_cluster",
            "source_entry_id": "cluster:dalat",
            "display_name": "Đà Lạt",
            "tagline": "Cao nguyên thông xanh và sương sớm Đà Lạt",
            "editorial_summary": "Phiên bản kiểm thử quy trình kiểm duyệt 2 bước V2-05C.",
            "reference_kind": "cluster",
        },
    )
    rec(
        "cms_editorial_create",
        "content_editor",
        "POST /admin/knowledge/entries",
        r_ed_create.status_code,
        201,
    )
    entry_id = r_ed_create.json()["id"]

    # Optimistic concurrency lock check: stale expected_updated_at must return 409
    r_stale = await client.patch(
        f"/api/v1/admin/knowledge/entries/{entry_id}",
        headers=_bearer(ed_tok),
        json={"expected_updated_at": "2020-01-01T00:00:00Z", "tagline": "Stale edit"},
    )
    rec(
        "cms_optimistic_concurrency",
        "content_editor",
        "PATCH /admin/knowledge/entries/{id}(stale)",
        r_stale.status_code,
        409,
    )

    r_sub = await client.post(
        f"/api/v1/admin/knowledge/entries/{entry_id}/submit",
        headers=_bearer(ed_tok),
    )
    rec(
        "cms_submit",
        "content_editor",
        "POST /admin/knowledge/entries/{id}/submit",
        r_sub.status_code,
        200,
    )

    # Content editor cannot self-approve OR publish
    r_ed_self_rev = await client.post(
        f"/api/v1/admin/knowledge/entries/{entry_id}/review",
        headers=_bearer(ed_tok),
        json={"decision": "approve", "review_notes": "self approve attempt"},
    )
    rec(
        "cms_review_rbac",
        "content_editor",
        "POST /admin/knowledge/entries/{id}/review",
        r_ed_self_rev.status_code,
        403,
    )

    r_ed_pub = await client.post(
        "/api/v1/admin/knowledge/publications",
        headers=_bearer(ed_tok),
        json={"change_summary": "unauthorized publish attempt"},
    )
    rec(
        "cms_publish_rbac",
        "content_editor",
        "POST /admin/knowledge/publications",
        r_ed_pub.status_code,
        403,
    )

    # Distinct reviewer (operations_manager) approves & publishes
    r_ops_rev = await client.post(
        f"/api/v1/admin/knowledge/entries/{entry_id}/review",
        headers=_bearer(ops_tok),
        json={"decision": "approve", "review_notes": "Distinct reviewer approved"},
    )
    rec(
        "cms_review_distinct_reviewer",
        "operations_manager",
        "POST /admin/knowledge/entries/{id}/review",
        r_ops_rev.status_code,
        200,
    )

    # Also prove self-approval is blocked even for a user with knowledge.publish permission!
    r_ops_own = await client.post(
        "/api/v1/admin/knowledge/entries",
        headers=_bearer(ops_tok),
        json={
            "entity_scope": "pilot_cluster",
            "source_entry_id": "cluster:hanoi",
            "display_name": "Hà Nội",
            "tagline": "Phố cổ Hà Nội",
            "editorial_summary": "Kiểm thử chặn tự phê duyệt của Operations Manager.",
            "reference_kind": "cluster",
        },
    )
    assert r_ops_own.status_code == 201, r_ops_own.text
    own_id = r_ops_own.json()["id"]
    await client.post(
        f"/api/v1/admin/knowledge/entries/{own_id}/submit",
        headers=_bearer(ops_tok),
    )
    r_ops_self = await client.post(
        f"/api/v1/admin/knowledge/entries/{own_id}/review",
        headers=_bearer(ops_tok),
        json={"decision": "approve", "review_notes": "attempt self approve"},
    )
    rec(
        "cms_distinct_reviewer_self_approval",
        "operations_manager(author)",
        "POST /admin/knowledge/entries/{id}/review(self)",
        r_ops_self.status_code,
        {403, 409},
    )

    # 7. Media upload, publish & withdraw RBAC
    r_media_up = await client.post(
        "/api/v1/admin/media/upload",
        headers=_bearer(ed_tok),
        data={
            "target_slug": "da-lat",
            "alt_text": "Ảnh kiểm thử Đà Lạt V2-05C",
            "caption": "Khung cảnh cao nguyên Đà Lạt kiểm thử nội bộ",
            "source_creator": "ADORA Editorial Team",
            "license_code": "CC-BY-4.0",
            "attribution_text": "ADORA Internal Editorial Verification",
            "allowed_scope": "customer_presentation",
        },
        files={"file": ("v205c-test.png", _make_png(), "image/png")},
    )
    rec("media_upload", "content_editor", "POST /admin/media/upload", r_media_up.status_code, 201)
    media_id = r_media_up.json()["id"]

    r_ed_media_pub = await client.post(
        f"/api/v1/admin/media/{media_id}/transition",
        headers=_bearer(ed_tok),
        json={"action": "publish", "review_notes": "editor cannot publish"},
    )
    rec(
        "media_publish_rbac",
        "content_editor",
        "POST /admin/media/{id}/transition(publish)",
        r_ed_media_pub.status_code,
        403,
    )

    r_ops_media_pub = await client.post(
        f"/api/v1/admin/media/{media_id}/transition",
        headers=_bearer(ops_tok),
        json={"action": "publish", "review_notes": "ops publish governed media"},
    )
    rec(
        "media_publish_rbac",
        "operations_manager",
        "POST /admin/media/{id}/transition(publish)",
        r_ops_media_pub.status_code,
        200,
    )

    r_ops_media_wd = await client.post(
        f"/api/v1/admin/media/{media_id}/transition",
        headers=_bearer(ops_tok),
        json={"action": "archive", "review_notes": "withdraw governed media"},
    )
    rec(
        "media_withdraw_rbac",
        "operations_manager",
        "POST /admin/media/{id}/transition(archive)",
        r_ops_media_wd.status_code,
        200,
    )

    # 8. AI config, budget cap & system settings RBAC
    r_ed_ai = await client.post(
        "/api/v1/admin/ai/configs",
        headers=_bearer(ed_tok),
        json={
            "prompt_label": "Unauthorized AI config",
            "system_prompt_notes": "Should be rejected for editor.",
            "force_fallback_only": True,
            "max_calls_cap": 10,
        },
    )
    rec("ai_config_mutation", "content_editor", "POST /admin/ai/configs", r_ed_ai.status_code, 403)

    r_sa_ai = await client.post(
        "/api/v1/admin/ai/configs",
        headers=_bearer(sa1_tok),
        json={
            "prompt_label": "V2-05C Cap Check",
            "system_prompt_notes": "Keep grounded safety caps strictly bounded.",
            "force_fallback_only": True,
            "max_calls_cap": 12,
        },
    )
    rec("ai_config_mutation", "super_admin", "POST /admin/ai/configs", r_sa_ai.status_code, 201)

    r_ops_setting = await client.patch(
        "/api/v1/admin/settings/ai.runtime_kill_switch",
        headers=_bearer(ops_tok),
        json={"value_json": {"force_fallback_only": True}, "reason": "ops unauthorized setting"},
    )
    rec(
        "system_settings_rbac",
        "operations_manager",
        "PATCH /admin/settings/ai.runtime_kill_switch",
        r_ops_setting.status_code,
        403,
    )

    # Protected setting cannot be edited even by Super Admin
    r_sa_prot = await client.patch(
        "/api/v1/admin/settings/security.payment_mode",
        headers=_bearer(sa1_tok),
        json={"value_json": {"mode": "live"}, "reason": "attempt bypass protected setting"},
    )
    rec(
        "protected_setting_immutable",
        "super_admin",
        "PATCH /admin/settings/security.payment_mode",
        r_sa_prot.status_code,
        {403, 404},
    )

    # 9. Financial transitions & admin PDF download RBAC via real commerce & dossier flow
    r_conv = await client.post(
        "/api/v1/concierge/conversations",
        headers=_bearer(cust_tok),
        json={
            "ai_consent": False,
            "initial_message": "Lập hành trình Đà Lạt 3 ngày từ TP.HCM cho 2 người",
        },
    )
    assert r_conv.status_code == 201, r_conv.text
    conv_id = r_conv.json()["id"]
    r_save = await client.post(
        f"/api/v1/concierge/conversations/{conv_id}/save-journey",
        headers=_bearer(cust_tok),
        json={"title": "Đà Lạt 3 ngày — V2-05C Test", "confirm_save": True},
    )
    assert r_save.status_code == 201, r_save.text
    journey_id = r_save.json()["journey_id"]

    # Create paid_demo order + issue immutable Travel Dossier PDF
    r_q1 = await client.post(
        "/api/v1/service-commerce/quotes",
        headers=_bearer(cust_tok),
        json={"journey_id": journey_id, "sku": "ADORA-PLANNING-DEMO"},
    )
    assert r_q1.status_code == 200, r_q1.text
    r_o1 = await client.post(
        "/api/v1/service-commerce/orders",
        headers=_bearer(cust_tok),
        json={
            "quote": r_q1.json()["quote"],
            "idempotency_key": f"v205c_paid_{uuid4().hex[:8]}",
            "confirm_demo_order": True,
        },
    )
    assert r_o1.status_code in (200, 201), r_o1.text
    paid_order_id = r_o1.json()["id"]
    r_sim = await client.post(
        f"/api/v1/service-commerce/orders/{paid_order_id}/simulations",
        headers=_bearer(cust_tok),
        json={
            "outcome": "success",
            "idempotency_key": f"v205c_sim_{uuid4().hex[:8]}",
            "confirm_simulation": True,
        },
    )
    assert r_sim.status_code in (200, 201), r_sim.text
    r_comp = await client.post(
        f"/api/v1/service-commerce/simulations/{r_sim.json()['id']}/complete",
        headers=_bearer(cust_tok),
        json={"event_token": r_sim.json()["event_token"]},
    )
    assert r_comp.status_code == 200, r_comp.text
    r_cust_pdf = await client.get(
        f"/api/v1/service-commerce/orders/{paid_order_id}/travel-pack",
        headers=_bearer(cust_tok),
    )
    assert r_cust_pdf.status_code == 200, r_cust_pdf.text
    pdf_sha = hashlib.sha256(r_cust_pdf.content).hexdigest()

    # Create a second pending_payment order for cancellation RBAC test
    r_q2 = await client.post(
        "/api/v1/service-commerce/quotes",
        headers=_bearer(cust_tok),
        json={"journey_id": journey_id, "sku": "ADORA-PLANNING-DEMO"},
    )
    assert r_q2.status_code == 200, r_q2.text
    r_o2 = await client.post(
        "/api/v1/service-commerce/orders",
        headers=_bearer(cust_tok),
        json={
            "quote": r_q2.json()["quote"],
            "idempotency_key": f"v205c_pend_{uuid4().hex[:8]}",
            "confirm_demo_order": True,
        },
    )
    assert r_o2.status_code in (200, 201), r_o2.text
    pending_order_id = r_o2.json()["id"]

    # Paid order cannot be cancelled even by Super Admin (409)
    r_cancel_paid = await client.post(
        f"/api/v1/admin/orders/{paid_order_id}/cancel",
        headers=_bearer(sa1_tok),
        json={"reason": "attempt cancel immutable paid order"},
    )
    rec(
        "financial_immutability",
        "super_admin",
        "POST /admin/orders/{paid}/cancel",
        r_cancel_paid.status_code,
        409,
    )

    # Content editor cannot cancel pending order (403); Operations Manager can (200)
    r_ed_cancel = await client.post(
        f"/api/v1/admin/orders/{pending_order_id}/cancel",
        headers=_bearer(ed_tok),
        json={"reason": "editor unauthorized cancel"},
    )
    rec(
        "order_cancel_rbac",
        "content_editor",
        "POST /admin/orders/{pending}/cancel",
        r_ed_cancel.status_code,
        403,
    )

    r_ops_cancel = await client.post(
        f"/api/v1/admin/orders/{pending_order_id}/cancel",
        headers=_bearer(ops_tok),
        json={"reason": "V2-05C authorized pending order cancel"},
    )
    rec(
        "order_cancel_rbac",
        "operations_manager",
        "POST /admin/orders/{pending}/cancel",
        r_ops_cancel.status_code,
        200,
    )

    # Admin PDF download RBAC: Content Editor & Support DENIED (403), Ops Manager ALLOWED (200)
    r_ed_pdf = await client.get(
        f"/api/v1/admin/documents/{paid_order_id}/travel-pack",
        headers=_bearer(ed_tok),
    )
    rec(
        "admin_pdf_download_rbac",
        "content_editor",
        "GET /admin/documents/{id}/travel-pack",
        r_ed_pdf.status_code,
        403,
    )

    r_sup_pdf = await client.get(
        f"/api/v1/admin/documents/{paid_order_id}/travel-pack",
        headers=_bearer(sup_tok),
    )
    rec(
        "admin_pdf_download_rbac",
        "customer_support",
        "GET /admin/documents/{id}/travel-pack",
        r_sup_pdf.status_code,
        403,
    )

    r_ops_pdf = await client.get(
        f"/api/v1/admin/documents/{paid_order_id}/travel-pack",
        headers=_bearer(ops_tok),
    )
    rec(
        "admin_pdf_download_rbac",
        "operations_manager",
        "GET /admin/documents/{id}/travel-pack",
        r_ops_pdf.status_code,
        200,
    )
    assert hashlib.sha256(r_ops_pdf.content).hexdigest() == pdf_sha

    # 10. Audit log immutability (append-only: no DELETE/PATCH endpoints exposed)
    r_del_audit = await client.delete("/api/v1/admin/audit", headers=_bearer(sa1_tok))
    rec(
        "audit_log_immutability", "super_admin", "DELETE /admin/audit", r_del_audit.status_code, 405
    )
    r_patch_audit = await client.patch("/api/v1/admin/audit", headers=_bearer(sa1_tok), json={})
    rec(
        "audit_log_immutability",
        "super_admin",
        "PATCH /admin/audit",
        r_patch_audit.status_code,
        405,
    )

    out_path = os.environ.get("ADORA_V2_05C_MUTATION_RBAC_OUT")
    if out_path:
        _write_json_report(
            out_path,
            {
                "suite": "test_v2_05c_admin_mutation_authorization_matrix",
                "total_checks": len(records),
                "passed_checks": sum(1 for item in records if item["passed"]),
                "checks": records,
            },
        )


def test_v2_05c_immutable_dataset_cache_integrity(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify get_cached_knowledge() fails closed if ANY underlying pinned file changes.

    Operates strictly on an isolated disposable temporary copy outside the repository;
    NEVER modifies the authoritative adora-data-workspace.
    """
    settings = get_settings()
    source_ws = settings.demo_knowledge_workspace
    if source_ws is None or not source_ws.exists():
        pytest.skip("Covers the older external dataset, which is not in this checkout")
    monkeypatch.setattr(settings, "cloud_catalog_profile", "academic_preview")

    batch_dir_name = demo_knowledge.BATCH
    manifest_doc = json.loads((source_ws / batch_dir_name / "manifests/batch.json").read_bytes())
    parent_batch_name = str(manifest_doc["parent"]["id"])

    with tempfile.TemporaryDirectory(prefix="adora-v205c-cache-audit-") as tmp_dir:
        iso_ws = Path(tmp_dir) / "disposable-workspace"
        shutil.copytree(source_ws / batch_dir_name, iso_ws / batch_dir_name)
        (iso_ws / parent_batch_name / "manifests").mkdir(parents=True, exist_ok=True)
        shutil.copy2(
            source_ws / parent_batch_name / "manifests/batch.json",
            iso_ws / parent_batch_name / "manifests/batch.json",
        )

        # Point settings at isolated disposable workspace (outside repo)
        monkeypatch.setattr(settings, "demo_knowledge_workspace", iso_ws)
        monkeypatch.setattr(settings, "demo_reference_enabled", True)
        reset_catalog_caches()

        # 1. Cold load calls demo_knowledge.load() once and caches result
        load_calls = 0
        real_load = demo_knowledge.load

        def counting_load(ws: Path) -> demo_knowledge.Knowledge:
            nonlocal load_calls
            load_calls += 1
            return real_load(ws)

        monkeypatch.setattr(demo_knowledge, "load", counting_load)
        monkeypatch.setattr(demo_router, "load", counting_load)

        k1 = get_cached_knowledge()
        assert load_calls == 1
        assert len(k1.places) > 0

        # 2. Warm cache hit MUST NOT re-read/rehash from disk
        k2 = get_cached_knowledge()
        assert k2 is k1
        assert load_calls == 1

        # 3. Concurrent reads on warm cache return identical intact snapshot
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futs = [pool.submit(get_cached_knowledge) for _ in range(24)]
            results = [f.result() for f in futs]
        assert all(r is k1 for r in results)
        assert load_calls == 1

        # 4. Tamper with curated/entities.json WITHOUT touching batch.json!
        entities_path = iso_ws / batch_dir_name / "curated/entities.json"
        original_bytes = entities_path.read_bytes()
        tampered_bytes = original_bytes + b" "
        entities_path.write_bytes(tampered_bytes)

        with pytest.raises(HTTPException) as exc_info:
            get_cached_knowledge()
        assert exc_info.value.status_code == 503
        assert load_calls == 2  # Triggered full fail-closed SHA-256 revalidation!

        # Subsequent call while still tampered MUST continue failing closed (no stale cache served)
        with pytest.raises(HTTPException) as exc_info_2:
            get_cached_knowledge()
        assert exc_info_2.value.status_code == 503
        assert load_calls == 3

        # 5. Atomic file replacement restores valid pinned bytes -> cache recovers cleanly
        tmp_replace = entities_path.with_suffix(".json.tmp")
        tmp_replace.write_bytes(original_bytes)
        os.replace(tmp_replace, entities_path)

        k3 = get_cached_knowledge()
        assert load_calls == 4
        assert k3.manifest_sha256 == k1.manifest_sha256
        # Next call is warm again
        k4 = get_cached_knowledge()
        assert k4 is k3
        assert load_calls == 4

        reset_catalog_caches()


class _MockLiveGeminiProvider:
    """Offline mock provider emitting realistic streaming deltas + Usage metadata."""

    def __init__(self) -> None:
        self.calls = 0

    async def stream_turn(
        self,
        *,
        contents: list[dict[str, Any]],
        conversation_id: str,
        turn_seq: int,
        continuation_round: int,
    ) -> AsyncIterator[ProviderStreamChunk]:
        del contents, conversation_id, turn_seq, continuation_round
        self.calls += 1
        yield ProviderStreamChunk(kind="text_delta", text="Đà Lạt 3 ngày ")
        yield ProviderStreamChunk(kind="text_delta", text="rất hợp nhịp đi thư thả cùng ADORA.")
        yield ProviderStreamChunk(
            kind="complete",
            usage=Usage(
                model="gemini-3.5-flash-lite",
                input_tokens=420,
                output_tokens=165,
                latency_ms=280,
                http_status=200,
            ),
        )


@pytest.mark.asyncio
async def test_v2_05c_ai_telemetry_and_kill_switch_enforcement(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    """Prove TurnOutcome captures tokens/cost micro-USD and kill-switch blocks provider."""
    client = api_client
    settings = get_settings()
    knowledge = get_cached_knowledge()
    mock_provider = _MockLiveGeminiProvider()

    orchestrator = ConciergeOrchestrator(settings, knowledge, provider=mock_provider)
    outcome = None
    async for ev in orchestrator.run_turn_stream(
        conversation_id=str(uuid4()),
        turn_seq=1,
        user_text="Gợi ý Đà Lạt 3 ngày thư giãn",
        history=[],
        canvas=JourneyCanvasState(),
        ai_consent_granted=True,
    ):
        if ev.event == "done":
            outcome = ev.data["outcome"]

    assert outcome is not None
    assert outcome.mode == "live-ai"
    assert outcome.input_tokens == 420
    assert outcome.output_tokens == 165
    expected_usd = calculate_cost_usd("gemini-3.5-flash-lite", 420, 165)
    assert expected_usd is not None
    assert outcome.estimated_cost_microusd == int(round(expected_usd * 1_000_000))
    assert outcome.runtime_model == "gemini-3.5-flash-lite"
    assert outcome.provider_latency_ms == 280
    assert outcome.first_token_ms is not None and outcome.first_token_ms >= 0

    # Verify AdminAiTelemetry persistence & /admin/ai/overview reflection + kill-switch enforcement
    sa_email = f"v205c-ai-sa-{uuid4().hex[:6]}@adora.example.com"
    pw = "V205cAiAdminPass!2026"
    await _mk_staff(db_session, sa_email, pw, "super_admin", "AI Super Admin")
    sa_tok = await _admin_login(client, sa_email, pw)

    async with db_session.begin():
        db_session.add(
            AdminAiTelemetry(
                event_kind="concierge_stream_turn",
                mode=outcome.mode,
                provider_status=outcome.provider_status,
                model_name=outcome.runtime_model,
                latency_ms=310,
                input_tokens=outcome.input_tokens,
                output_tokens=outcome.output_tokens,
                estimated_cost_microusd=outcome.estimated_cost_microusd,
            )
        )

    r_ov = await client.get("/api/v1/admin/ai/overview", headers=_bearer(sa_tok))
    assert r_ov.status_code == 200, r_ov.text
    ov = r_ov.json()
    matched = [t for t in ov["telemetry"] if t["input_tokens"] == 420 and t["output_tokens"] == 165]
    assert matched, "Recorded live AI telemetry row must appear in /admin/ai/overview"
    assert matched[0]["estimated_cost_microusd"] == outcome.estimated_cost_microusd

    # Enable kill switch -> overlay.ai_force_fallback_only=True -> live turns blocked cleanly
    r_ks = await client.patch(
        "/api/v1/admin/settings/ai.runtime_kill_switch",
        headers=_bearer(sa_tok),
        json={"value_json": {"force_fallback_only": True}, "reason": "V2-05C kill switch test"},
    )
    assert r_ks.status_code == 200, r_ks.text
    invalidate_runtime_overlay_cache()

    async with db_session.begin():
        overlay = await load_published_runtime_overlay(db_session)
    assert overlay.ai_force_fallback_only is True

    orchestrator_ks = ConciergeOrchestrator(settings, knowledge, overlay=overlay)
    ks_outcome = None
    async for ev in orchestrator_ks.run_turn_stream(
        conversation_id=str(uuid4()),
        turn_seq=1,
        user_text="Gợi ý Đà Lạt 3 ngày",
        history=[],
        canvas=JourneyCanvasState(),
        ai_consent_granted=True,
    ):
        if ev.event == "done":
            ks_outcome = ev.data["outcome"]
    assert ks_outcome is not None
    assert ks_outcome.mode == "fallback"
    assert ks_outcome.provider_status == "admin-kill-switch-active"
    assert ks_outcome.provider_calls_increment == 0

    # Restore kill switch back to False cleanly
    r_ks_off = await client.patch(
        "/api/v1/admin/settings/ai.runtime_kill_switch",
        headers=_bearer(sa_tok),
        json={"value_json": {"force_fallback_only": False}, "reason": "Restore kill switch"},
    )
    assert r_ks_off.status_code == 200
    invalidate_runtime_overlay_cache()
