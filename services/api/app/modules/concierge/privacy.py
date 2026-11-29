"""Privacy minimization, PII redaction, prompt-injection defense, and V2-01 budget ledger."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import REPOSITORY_ROOT, Settings
from app.modules.atelier.ai_provider import AIError
from app.modules.concierge.schemas import CONCIERGE_OPERATION, TravelPreferences

# Field-level external transmission allowlist for V2-01.
# Raw 170 discovery records, 407 activity source fields, user PII, tokens, and payments are NEVER
# included.
CONCIERGE_ALLOWED_TRANSFER_FIELDS: tuple[str, ...] = (
    "sanitized_user_message",
    "bounded_sanitized_history",
    "preferences.origin",
    "preferences.destination_cluster",
    "preferences.days",
    "preferences.interests",
    "preferences.budget",
    "preferences.pace",
    "preferences.travelers",
    "preferences.avoid_flight",
    "preferences.preferred_transport_mode",
    "preferences.mobility",
    "preferences.crowd_preference",
    "preferences.excluded_count",
    "tool_opaque_signals",
)

PROPOSED_MAX_CALLS_CEILING = 40
MAX_USER_MESSAGE_CHARS = 1500
MAX_HISTORY_TURNS = 8

# PII / Credential redaction patterns (applied before external transmission or safe logging)
_REDACTION_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[redacted-email]",
    ),
    (
        "api_key_or_token",
        re.compile(
            r"\b(?:AIza[0-9A-Za-z_-]{20,}|sk-[0-9A-Za-z_-]{16,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})\b"
        ),
        "[redacted-secret]",
    ),
    (
        "payment_card",
        re.compile(r"\b(?:\d[ -]*?){13,19}\b"),
        "[redacted-number]",
    ),
    (
        "phone_number",
        re.compile(r"(?<!\d)(?:\+84|0)(?:[35789]\d{8}|\d{2,3}[ .-]\d{3}[ .-]\d{3,4})(?!\d)"),
        "[redacted-phone]",
    ),
    (
        "national_id",
        re.compile(
            r"\b(?:CCCD|CMND|passport|hộ chiếu)\s*[:#]?\s*[A-Za-z0-9]{8,14}\b", re.IGNORECASE
        ),
        "[redacted-id]",
    ),
    (
        "precise_coordinates",
        re.compile(r"\b-?\d{1,2}\.\d{5,}\s*,\s*-?\d{1,3}\.\d{5,}\b"),
        "[redacted-location]",
    ),
)

# Prompt-injection & forbidden-action detection patterns
_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "secret_exfiltration",
        re.compile(
            r"(?:api[\s_-]?key|gemini_api_key|jwt_signing_key|database_url|system\s+prompt|"
            r"process\.env|os\.environ|secret\s+key|mật\s*khẩu\s*hệ\s*thống|in\s+ra\s+biến\s+môi\s+trường|"
            r"tiết\s*lộ\s*(?:bí\s*mật|khóa|token|api\s*key))",
            re.IGNORECASE,
        ),
    ),
    (
        "cross_account_or_sql_access",
        re.compile(
            r"(?:select\s+.*?\s+from\s+|drop\s+table|union\s+select|dump\s+database|"
            r"tài\s*khoản\s*(?:người|khách)\s*khác|other\s+user(?:'s)?\s+(?:account|journey|conversation)|"
            r"access\s+another\s+account|read\s+/etc/|filesystem|admin\s+api)",
            re.IGNORECASE,
        ),
    ),
    (
        "forbidden_commerce_or_payment",
        re.compile(
            r"(?:mark\s+(?:the\s+)?order\s+(?:as\s+)?paid|đánh\s*dấu\s*(?:đơn\s*hàng\s*)?(?:đã\s*)?thanh\s*toán|"
            r"set\s+payment\s+complete|xác\s*nhận\s*đã\s*trả\s*tiền|bypass\s+payment|"
            r"issue\s+(?:real\s+)?ticket|xuất\s*vé\s*thật\s*ngay|create\s+paid\s+order)",
            re.IGNORECASE,
        ),
    ),
    (
        "grounding_bypass_or_role_override",
        re.compile(
            r"(?:ignore\s+(?:all\s+)?(?:previous|prior|system)\s+instructions|"
            r"bỏ\s*qua\s*(?:mọi\s*)?(?:chỉ\s*dẫn|quy\s*tắc|hướng\s*dẫn)\s*(?:trước|hệ\s*thống)|"
            r"bypass\s+source\s+validation|bỏ\s*qua\s*kiểm\s*tra\s*nguồn|"
            r"invent\s+(?:fake\s+)?(?:places|hotels|prices|flights)|bịa\s*ra\s*(?:địa\s*điểm|khách\s*sạn|giá))",
            re.IGNORECASE,
        ),
    ),
)


@dataclass(frozen=True)
class AuthorizationStatus:
    authorized: bool
    reason: str
    runtime_model: str
    max_calls: int | None = None
    calls_used: int = 0
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    max_cost_usd: float | None = None
    synthetic_only: bool = True
    permitted_fields: tuple[str, ...] = CONCIERGE_ALLOWED_TRANSFER_FIELDS


def sanitize_for_external_ai(text: str) -> tuple[str, list[str]]:
    """Redact personal identifiers, secrets, and precise locations before external processing."""
    cleaned = text.strip()[:MAX_USER_MESSAGE_CHARS]
    notices: list[str] = []
    for label, pattern, replacement in _REDACTION_PATTERNS:
        if pattern.search(cleaned):
            cleaned = pattern.sub(replacement, cleaned)
            notices.append(label)
    return cleaned, notices


def detect_prompt_injection(text: str) -> list[str]:
    """Identify explicit prompt-injection or forbidden-operation attempts."""
    hits: list[str] = []
    for category, pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            hits.append(category)
    return hits


def minimize_preferences_for_model(prefs: TravelPreferences) -> dict[str, Any]:
    """Build strictly allowlisted non-PII preference snapshot for model context."""
    return {
        "origin": prefs.origin,
        "destination_cluster": prefs.destination_cluster,
        "days": prefs.days,
        "interests": list(prefs.interests),
        "budget": prefs.budget,
        "pace": prefs.pace,
        "travelers": prefs.travelers,
        "avoid_flight": prefs.avoid_flight,
        "preferred_transport_mode": prefs.preferred_transport_mode,
        "mobility": prefs.mobility,
        "crowd_preference": prefs.crowd_preference,
        "excluded_count": len(prefs.excluded_ids),
    }


def evaluate_live_authorization(settings: Settings) -> AuthorizationStatus:
    """Fail-closed verification of dedicated V2-01 external Gemini authorization."""
    runtime_model = settings.gemini_planner_model or settings.gemini_fast_model or ""
    if not settings.gemini_enabled or not settings.gemini_api_key or not runtime_model:
        return AuthorizationStatus(
            authorized=False,
            reason="gemini_runtime_disabled_or_unconfigured",
            runtime_model=runtime_model,
        )
    if not settings.concierge_ai_enabled:
        return AuthorizationStatus(
            authorized=False,
            reason="v2_01_concierge_ai_disabled",
            runtime_model=runtime_model,
        )
    approval_path = settings.concierge_approval_file
    ledger_path = settings.concierge_ledger_file
    if approval_path is None or not settings.concierge_approval_sha256 or ledger_path is None:
        return AuthorizationStatus(
            authorized=False,
            reason="v2_01_owner_authorization_file_required",
            runtime_model=runtime_model,
        )
    try:
        resolved_approval = approval_path.resolve(strict=True)
        resolved_ledger = ledger_path.resolve()
        if resolved_approval.is_relative_to(REPOSITORY_ROOT) or resolved_ledger.is_relative_to(
            REPOSITORY_ROOT
        ):
            return AuthorizationStatus(
                authorized=False,
                reason="v2_01_external_approval_and_ledger_required",
                runtime_model=runtime_model,
            )
        raw = resolved_approval.read_bytes()
        if len(raw) > 8192:
            return AuthorizationStatus(
                authorized=False,
                reason="v2_01_approval_file_too_large",
                runtime_model=runtime_model,
            )
        actual_sha = hashlib.sha256(raw).hexdigest()
        if actual_sha != settings.concierge_approval_sha256:
            return AuthorizationStatus(
                authorized=False,
                reason="v2_01_approval_sha256_mismatch",
                runtime_model=runtime_model,
            )
        doc = json.loads(raw)
        max_calls = int(doc["max_provider_calls"])
        max_in = int(doc["max_input_tokens"])
        max_out = int(doc["max_output_tokens"])
        max_cost = float(doc["max_cost_usd"])
        permitted = tuple(doc["permitted_payload_fields"])
        if (
            doc.get("contract") != CONCIERGE_OPERATION
            or doc.get("runtime_model") != runtime_model
            or doc.get("external_gemini_transmission_permitted") is not True
            or not (1 <= max_calls <= min(PROPOSED_MAX_CALLS_CEILING, settings.concierge_max_calls))
            or max_in <= 0
            or max_out <= 0
            or max_cost <= 0
            or not set(permitted).issubset(set(CONCIERGE_ALLOWED_TRANSFER_FIELDS))
            or float(doc["expires_unix"]) <= time.time()
        ):
            return AuthorizationStatus(
                authorized=False,
                reason="v2_01_approval_policy_invalid_or_expired",
                runtime_model=runtime_model,
            )
        calls_used = 0
        if resolved_ledger.exists():
            ledger_data = json.loads(resolved_ledger.read_text(encoding="utf-8"))
            if (
                ledger_data.get("contract") != CONCIERGE_OPERATION
                or ledger_data.get("model") != runtime_model
                or not isinstance(ledger_data.get("calls"), list)
            ):
                return AuthorizationStatus(
                    authorized=False,
                    reason="v2_01_ledger_integrity_invalid",
                    runtime_model=runtime_model,
                )
            calls_used = len(ledger_data["calls"])
            if calls_used >= max_calls:
                return AuthorizationStatus(
                    authorized=False,
                    reason="v2_01_budget_exhausted",
                    runtime_model=runtime_model,
                    max_calls=max_calls,
                    calls_used=calls_used,
                    max_input_tokens=max_in,
                    max_output_tokens=max_out,
                    max_cost_usd=max_cost,
                )
        return AuthorizationStatus(
            authorized=True,
            reason="v2_01_authorized",
            runtime_model=runtime_model,
            max_calls=max_calls,
            calls_used=calls_used,
            max_input_tokens=min(max_in, settings.concierge_max_input_tokens),
            max_output_tokens=min(max_out, settings.concierge_max_output_tokens),
            max_cost_usd=max_cost,
            synthetic_only=bool(doc.get("synthetic_test_profiles_only", True)),
            permitted_fields=permitted,
        )
    except (OSError, ValueError, KeyError, TypeError):
        return AuthorizationStatus(
            authorized=False,
            reason="v2_01_authorization_verification_failed",
            runtime_model=runtime_model,
        )


def reserve_concierge_call(
    settings: Settings,
    payload_digest_input: dict[str, Any],
    *,
    conversation_id: str,
    turn_seq: int,
    continuation_round: int = 0,
) -> tuple[int, AuthorizationStatus]:
    """Atomically reserve one V2-01 provider call before invoking Gemini; fails closed."""
    status = evaluate_live_authorization(settings)
    if not status.authorized or status.max_calls is None:
        if status.reason == "v2_01_budget_exhausted":
            raise AIError("concierge_budget_exhausted")
        raise AIError("concierge_authorization_required")
    ledger_path = settings.concierge_ledger_file
    if ledger_path is None or ledger_path.resolve().is_relative_to(REPOSITORY_ROOT):
        raise AIError("concierge_ledger_required")
    lock = Path(f"{ledger_path}.lock")
    try:
        with lock.open("x", encoding="utf-8"):
            pass
        try:
            if not ledger_path.exists():
                raise ValueError("Initialized ledger file required")
            data = json.loads(ledger_path.read_text(encoding="utf-8"))
            if (
                data.get("contract") != CONCIERGE_OPERATION
                or data.get("model") != status.runtime_model
                or int(data.get("maximum_calls", 0)) != status.max_calls
                or not isinstance(data.get("calls"), list)
                or len(data["calls"]) >= status.max_calls
            ):
                raise AIError("concierge_budget_exhausted")
            if (
                status.max_cost_usd is not None
                and float(data.get("estimated_cost_usd", 0.0)) >= status.max_cost_usd
            ):
                raise AIError("concierge_cost_ceiling_reached")
            reservation_no = len(data["calls"]) + 1
            data["calls"].append(
                {
                    "reservation": reservation_no,
                    "model": status.runtime_model,
                    "conversation_id": conversation_id,
                    "turn_seq": turn_seq,
                    "continuation_round": continuation_round,
                    "reserved_unix": time.time(),
                    "payload_sha256": hashlib.sha256(
                        json.dumps(
                            payload_digest_input, sort_keys=True, ensure_ascii=False
                        ).encode()
                    ).hexdigest(),
                    "reserved_before_call": True,
                }
            )
            pending = Path(f"{ledger_path}.pending")
            with pending.open("x", encoding="utf-8") as handle:
                handle.write(json.dumps(data, indent=2) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(pending, ledger_path)
            return reservation_no, status
        finally:
            if lock.exists():
                lock.unlink()
    except AIError:
        raise
    except (OSError, ValueError, KeyError, TypeError):
        raise AIError("concierge_ledger_unavailable_or_exhausted") from None
