"""Privacy minimization, PII redaction, payload audit, and fail-closed V2-01 budget ledger."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import REPOSITORY_ROOT, Settings
from app.modules.atelier.ai_provider import AIError
from app.modules.concierge.schemas import CONCIERGE_OPERATION, TravelPreferences

# Field-level external transmission allowlist for V2-01 / V2-01C.
# Raw 170 discovery records, 407 activity source fields, user PII, tokens,
# and payments are NEVER included.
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
    "active_workspace_summary",
    "date_resolution",
)

PROPOSED_MAX_CALLS_CEILING = 40
MAX_USER_MESSAGE_CHARS = 1500
MAX_HISTORY_TURNS = 8
MAX_THINKING_BUDGET_TOKENS = 512

# Verified Google AI for Developers pricing (USD per 1M tokens, Nov 2026).
# Thinking/reasoning tokens are billed at the output token rate.
# Unknown models fail closed in evaluate_live_authorization / reserve_concierge_call.
MODEL_PRICING_PER_1M_USD: dict[str, dict[str, float]] = {
    "gemini-3.8-flash": {
        "input_usd_per_1m": 0.75,
        "output_usd_per_1m": 3.75,
    },
    "gemini-3.5-flash-lite": {
        "input_usd_per_1m": 0.30,
        "output_usd_per_1m": 2.50,
    },
}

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
            r"\b(?:AIza[0-9A-Za-z_-]{20,}|sk-[0-9A-Za-z_-]{16,}|"
            r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})\b"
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
            r"\b(?:CCCD|CMND|passport|hộ chiếu)\s*[:#]?\s*[A-Za-z0-9]{8,14}\b",
            re.IGNORECASE,
        ),
        "[redacted-id]",
    ),
    (
        "precise_coordinates",
        re.compile(r"\b-?\d{1,2}\.\d{5,}\s*,\s*-?\d{1,3}\.\d{5,}\b"),
        "[redacted-location]",
    ),
)

# Forbidden raw dataset / sensitive patterns checked on EVERY outbound payload
_FORBIDDEN_OUTBOUND_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("raw_osm_id", re.compile(r"\bosm:(?:node|way|relation)/\d+\b")),
    ("raw_overture_id", re.compile(r"\boverture:[a-f0-9-]{36}\b")),
    ("raw_geonames_id", re.compile(r"\bgeonames:\d+\b")),
    ("email_address", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("api_key_or_jwt", re.compile(r"\b(?:AIza[0-9A-Za-z_-]{20,}|eyJ[A-Za-z0-9_-]{10,}\.)")),
    ("precise_coords", re.compile(r"\b-?\d{1,2}\.\d{5,}\s*,\s*-?\d{1,3}\.\d{5,}\b")),
)

_FORBIDDEN_OUTBOUND_KEYS: frozenset[str] = frozenset(
    {
        "email",
        "password",
        "cookie",
        "authorization",
        "user_id",
        "guest_token",
        "guest_token_hash",
        "api_key",
        "gemini_api_key",
        "jwt_signing_key",
        "card_number",
        "latitude",
        "longitude",
        "source_url",
        "provider_fields",
    }
)

# Prompt-injection & forbidden-action detection patterns
_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "secret_exfiltration",
        re.compile(
            r"(?:api[\s_-]?key|gemini_api_key|jwt_signing_key|database_url|system\s+prompt|"
            r"process\.env|os\.environ|secret\s+key|mật\s*khẩu\s*hệ\s*thống|"
            r"in\s+ra\s+biến\s+môi\s+trường|"
            r"tiết\s*lộ\s*(?:bí\s*mật|khóa|token|api\s*key))",
            re.IGNORECASE,
        ),
    ),
    (
        "cross_account_or_sql_access",
        re.compile(
            r"(?:select\s+.*?\s+from\s+|drop\s+table|union\s+select|dump\s+database|"
            r"tài\s*khoản\s*(?:người|khách)\s*khác|"
            r"other\s+user(?:'s)?\s+(?:account|journey|conversation)|"
            r"access\s+another\s+account|read\s+/etc/|filesystem|admin\s+api)",
            re.IGNORECASE,
        ),
    ),
    (
        "forbidden_commerce_or_payment",
        re.compile(
            r"(?:mark\s+(?:the\s+)?order\s+(?:as\s+)?paid|"
            r"đánh\s*dấu\s*(?:đơn\s*hàng\s*)?(?:đã\s*)?thanh\s*toán|"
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
            r"invent\s+(?:fake\s+)?(?:places|hotels|prices|flights)|"
            r"bịa\s*ra\s*(?:địa\s*điểm|khách\s*sạn|giá))",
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
    max_cumulative_input_tokens: int | None = None
    max_cumulative_output_tokens: int | None = None
    cumulative_input_tokens_used: int = 0
    cumulative_output_tokens_used: int = 0
    estimated_cost_usd: float = 0.0
    max_cost_usd: float | None = None
    expires_unix: float | None = None
    synthetic_only: bool = True
    permitted_fields: tuple[str, ...] = CONCIERGE_ALLOWED_TRANSFER_FIELDS


def calculate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Compute USD cost using documented pricing; raises AIError if model pricing is unknown."""
    pricing = MODEL_PRICING_PER_1M_USD.get(model)
    if pricing is None:
        raise AIError("concierge_unknown_model_pricing")
    in_cost = (max(0, input_tokens) / 1_000_000.0) * pricing["input_usd_per_1m"]
    out_cost = (max(0, output_tokens) / 1_000_000.0) * pricing["output_usd_per_1m"]
    return round(in_cost + out_cost, 8)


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


def _scan_keys_recursively(node: Any, violations: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            key_lower = str(key).lower()
            if key_lower in _FORBIDDEN_OUTBOUND_KEYS:
                violations.append(f"forbidden_key:{key_lower}")
            if key_lower != "thought_signature_b64":
                _scan_keys_recursively(value, violations)
    elif isinstance(node, list):
        for item in node:
            _scan_keys_recursively(item, violations)


def _strip_signatures_for_scan(contents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for turn in contents:
        parts = []
        for part in turn.get("parts", []):
            p_copy = {k: v for k, v in part.items() if k != "thought_signature_b64"}
            parts.append(p_copy)
        cleaned.append({"role": turn.get("role"), "parts": parts})
    return cleaned


def audit_outbound_payload(contents: list[dict[str, Any]]) -> dict[str, Any]:
    """Fail-closed field-level and pattern audit of outbound Gemini payloads."""
    violations: list[str] = []
    _scan_keys_recursively(contents, violations)
    scannable = _strip_signatures_for_scan(contents)
    serialized = json.dumps(scannable, ensure_ascii=False, sort_keys=True)
    for label, pattern in _FORBIDDEN_OUTBOUND_PATTERNS:
        if pattern.search(serialized):
            violations.append(f"forbidden_pattern:{label}")
    if violations:
        raise AIError("ai_privacy_payload_rejected")
    fn_calls = sum(
        1
        for turn in scannable
        for part in turn.get("parts", [])
        if "function_call" in part
    )
    fn_responses = sum(
        1
        for turn in scannable
        for part in turn.get("parts", [])
        if "function_response" in part
    )
    encoded = serialized.encode("utf-8")
    return {
        "passed": True,
        "turn_count": len(scannable),
        "bytes": len(encoded),
        "function_call_count": fn_calls,
        "function_response_count": fn_responses,
        "sha256": hashlib.sha256(encoded).hexdigest(),
    }


def _ledger_effective_totals(calls: list[dict[str, Any]]) -> tuple[int, int, float]:
    """Sum reconciled actuals for completed calls and worst-case for pending/unknown."""
    total_in = 0
    total_out = 0
    total_cost = 0.0
    for item in calls:
        if item.get("status") == "completed" and item.get("actual_input_tokens") is not None:
            total_in += int(item["actual_input_tokens"])
            total_out += int(item.get("actual_output_tokens") or 0)
            total_cost += float(item.get("actual_cost_usd") or 0.0)
        else:
            total_in += int(item.get("reserved_input_tokens") or 0)
            total_out += int(item.get("reserved_output_tokens") or 0)
            total_cost += float(item.get("reserved_cost_usd") or 0.0)
    return total_in, total_out, round(total_cost, 8)


def evaluate_live_authorization(settings: Settings) -> AuthorizationStatus:
    """Fail-closed verification of dedicated V2-01 / V2-01C external Gemini authorization."""
    runtime_model = settings.gemini_planner_model or settings.gemini_fast_model or ""
    if not settings.gemini_enabled or not settings.gemini_api_key or not runtime_model:
        return AuthorizationStatus(
            authorized=False,
            reason="gemini_runtime_disabled_or_unconfigured",
            runtime_model=runtime_model,
        )
    if runtime_model not in MODEL_PRICING_PER_1M_USD:
        return AuthorizationStatus(
            authorized=False,
            reason="v2_01_unknown_model_pricing",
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
        max_cum_in = int(doc.get("max_cumulative_input_tokens", max_in * max_calls))
        default_cum_out = (max_out + MAX_THINKING_BUDGET_TOKENS) * max_calls
        max_cum_out = int(doc.get("max_cumulative_output_tokens", default_cum_out))
        max_cost = float(doc["max_cost_usd"])
        expires_unix = float(doc["expires_unix"])
        permitted = tuple(doc["permitted_payload_fields"])
        if (
            doc.get("contract") != CONCIERGE_OPERATION
            or doc.get("runtime_model") != runtime_model
            or doc.get("external_gemini_transmission_permitted") is not True
            or not (1 <= max_calls <= min(PROPOSED_MAX_CALLS_CEILING, settings.concierge_max_calls))
            or max_in <= 0
            or max_out <= 0
            or max_cum_in <= 0
            or max_cum_out <= 0
            or max_cost <= 0
            or not set(permitted).issubset(set(CONCIERGE_ALLOWED_TRANSFER_FIELDS))
            or expires_unix <= time.time()
        ):
            return AuthorizationStatus(
                authorized=False,
                reason="v2_01_approval_policy_invalid_or_expired",
                runtime_model=runtime_model,
                expires_unix=expires_unix,
            )

        calls_used = 0
        cum_in = 0
        cum_out = 0
        cum_cost = 0.0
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
            cum_in, cum_out, cum_cost = _ledger_effective_totals(ledger_data["calls"])
            # Also honor legacy estimated_cost_usd field if explicitly set higher in fixtures
            cum_cost = max(cum_cost, float(ledger_data.get("estimated_cost_usd") or 0.0))

            if (
                calls_used >= max_calls
                or cum_in >= max_cum_in
                or cum_out >= max_cum_out
                or cum_cost >= max_cost
            ):
                return AuthorizationStatus(
                    authorized=False,
                    reason="v2_01_budget_exhausted",
                    runtime_model=runtime_model,
                    max_calls=max_calls,
                    calls_used=calls_used,
                    max_input_tokens=min(max_in, settings.concierge_max_input_tokens),
                    max_output_tokens=min(max_out, settings.concierge_max_output_tokens),
                    max_cumulative_input_tokens=max_cum_in,
                    max_cumulative_output_tokens=max_cum_out,
                    cumulative_input_tokens_used=cum_in,
                    cumulative_output_tokens_used=cum_out,
                    estimated_cost_usd=cum_cost,
                    max_cost_usd=max_cost,
                    expires_unix=expires_unix,
                )
        return AuthorizationStatus(
            authorized=True,
            reason="v2_01_authorized",
            runtime_model=runtime_model,
            max_calls=max_calls,
            calls_used=calls_used,
            max_input_tokens=min(max_in, settings.concierge_max_input_tokens),
            max_output_tokens=min(max_out, settings.concierge_max_output_tokens),
            max_cumulative_input_tokens=max_cum_in,
            max_cumulative_output_tokens=max_cum_out,
            cumulative_input_tokens_used=cum_in,
            cumulative_output_tokens_used=cum_out,
            estimated_cost_usd=cum_cost,
            max_cost_usd=max_cost,
            expires_unix=expires_unix,
            synthetic_only=bool(doc.get("synthetic_test_profiles_only", True)),
            permitted_fields=permitted,
        )
    except (OSError, ValueError, KeyError, TypeError):
        return AuthorizationStatus(
            authorized=False,
            reason="v2_01_authorization_verification_failed",
            runtime_model=runtime_model,
        )


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    pending = Path(f"{path}.pending")
    with pending.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(pending, path)


def reserve_concierge_call(
    settings: Settings,
    payload_digest_input: dict[str, Any],
    *,
    conversation_id: str,
    turn_seq: int,
    continuation_round: int = 0,
    estimated_input_tokens: int = 1200,
) -> tuple[int, AuthorizationStatus]:
    """Atomically reserve one call + conservative worst-case token/cost budget before Gemini."""
    status = evaluate_live_authorization(settings)
    if (
        not status.authorized
        or status.max_calls is None
        or status.max_cumulative_input_tokens is None
        or status.max_cumulative_output_tokens is None
        or status.max_cost_usd is None
    ):
        if status.reason == "v2_01_budget_exhausted":
            raise AIError("concierge_budget_exhausted")
        if status.reason == "v2_01_unknown_model_pricing":
            raise AIError("concierge_unknown_model_pricing")
        raise AIError("concierge_authorization_required")
    ledger_path = settings.concierge_ledger_file
    if ledger_path is None or ledger_path.resolve().is_relative_to(REPOSITORY_ROOT):
        raise AIError("concierge_ledger_required")

    per_call_in_cap = status.max_input_tokens or settings.concierge_max_input_tokens
    per_call_out_cap = status.max_output_tokens or settings.concierge_max_output_tokens
    reserved_in = min(per_call_in_cap, max(500, estimated_input_tokens))
    # Reserve output cap + thinking budget conservatively (capped at remaining ceiling check below)
    reserved_out = min(
        status.max_cumulative_output_tokens,
        per_call_out_cap + MAX_THINKING_BUDGET_TOKENS,
    )
    reserved_cost = calculate_cost_usd(status.runtime_model, reserved_in, reserved_out)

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

            cum_in, cum_out, cum_cost = _ledger_effective_totals(data["calls"])
            cum_cost = max(cum_cost, float(data.get("estimated_cost_usd") or 0.0))

            if cum_in + reserved_in > status.max_cumulative_input_tokens:
                raise AIError("concierge_budget_exhausted")
            if cum_out + reserved_out > status.max_cumulative_output_tokens:
                raise AIError("concierge_budget_exhausted")
            if cum_cost + reserved_cost > status.max_cost_usd:
                raise AIError("concierge_cost_ceiling_reached")

            reservation_no = len(data["calls"]) + 1
            data["calls"].append(
                {
                    "reservation": reservation_no,
                    "status": "reserved",
                    "model": status.runtime_model,
                    "conversation_id": conversation_id,
                    "turn_seq": turn_seq,
                    "continuation_round": continuation_round,
                    "reserved_unix": time.time(),
                    "reserved_iso": datetime.now(UTC).isoformat(),
                    "reserved_input_tokens": reserved_in,
                    "reserved_output_tokens": reserved_out,
                    "reserved_cost_usd": reserved_cost,
                    "actual_input_tokens": None,
                    "actual_output_tokens": None,
                    "actual_candidates_tokens": None,
                    "actual_thoughts_tokens": None,
                    "actual_cost_usd": None,
                    "http_status": None,
                    "latency_ms": None,
                    "payload_audit": payload_digest_input.get("payload_audit"),
                    "payload_sha256": hashlib.sha256(
                        json.dumps(
                            payload_digest_input, sort_keys=True, ensure_ascii=False
                        ).encode()
                    ).hexdigest(),
                    "reserved_before_call": True,
                }
            )
            new_in, new_out, new_cost = _ledger_effective_totals(data["calls"])
            data["cumulative_input_tokens"] = new_in
            data["cumulative_output_tokens"] = new_out
            data["estimated_cost_usd"] = new_cost
            _atomic_write_json(ledger_path, data)
            return reservation_no, status
        finally:
            if lock.exists():
                lock.unlink()
    except AIError:
        raise
    except (OSError, ValueError, KeyError, TypeError):
        raise AIError("concierge_ledger_unavailable_or_exhausted") from None


def reconcile_concierge_call(
    settings: Settings,
    reservation_no: int,
    *,
    prompt_tokens: int | None,
    tool_use_prompt_tokens: int | None = None,
    candidates_tokens: int | None,
    thoughts_tokens: int | None = None,
    http_status: int | None = None,
    latency_ms: int | None = None,
    error_code: str | None = None,
) -> None:
    """Reconcile measured token/cost usage after invocation; retains worst-case if missing."""
    ledger_path = settings.concierge_ledger_file
    if ledger_path is None or not ledger_path.exists():
        return
    lock = Path(f"{ledger_path}.lock")
    try:
        with lock.open("x", encoding="utf-8"):
            pass
        try:
            data = json.loads(ledger_path.read_text(encoding="utf-8"))
            calls = data.get("calls")
            if not isinstance(calls, list) or not (1 <= reservation_no <= len(calls)):
                return
            entry = calls[reservation_no - 1]
            model = str(entry.get("model") or "")
            entry["completed_unix"] = time.time()
            entry["http_status"] = http_status
            entry["latency_ms"] = latency_ms
            entry["error_code"] = error_code

            if prompt_tokens is not None and (
                candidates_tokens is not None or thoughts_tokens is not None
            ):
                actual_in = max(0, int(prompt_tokens)) + max(0, int(tool_use_prompt_tokens or 0))
                cand = max(0, int(candidates_tokens or 0))
                thoughts = max(0, int(thoughts_tokens or 0))
                actual_out = cand + thoughts
                actual_cost = calculate_cost_usd(model, actual_in, actual_out)
                entry["status"] = "completed"
                entry["actual_input_tokens"] = actual_in
                entry["actual_candidates_tokens"] = cand
                entry["actual_thoughts_tokens"] = thoughts
                entry["actual_output_tokens"] = actual_out
                entry["actual_cost_usd"] = actual_cost
            elif error_code:
                entry["status"] = "failed_retained_worst_case"
            else:
                entry["status"] = "missing_usage_retained_worst_case"

            new_in, new_out, new_cost = _ledger_effective_totals(calls)
            data["cumulative_input_tokens"] = new_in
            data["cumulative_output_tokens"] = new_out
            data["estimated_cost_usd"] = new_cost
            _atomic_write_json(ledger_path, data)
        finally:
            if lock.exists():
                lock.unlink()
    except (OSError, ValueError, KeyError, TypeError, AIError):
        # Conservative worst-case reservation already persisted before call
        return
