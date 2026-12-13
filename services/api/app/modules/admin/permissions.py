"""Canonical permission registry, sanitization guards, and audit redaction helpers."""

from __future__ import annotations

import re
from typing import Any

ALL_ADMIN_PERMISSIONS: tuple[str, ...] = (
    "customers.read",
    "customers.manage",
    "sessions.revoke",
    "staff.read",
    "staff.manage",
    "roles.manage",
    "knowledge.read",
    "knowledge.edit",
    "knowledge.publish",
    "media.manage",
    "sources.manage",
    "transport.manage",
    "accommodation.manage",
    "ai.read",
    "ai.manage",
    "journeys.read",
    "services.manage",
    "orders.read",
    "orders.manage",
    "payments.read",
    "payments.reconcile",
    "documents.read",
    "documents.download",
    "email.read",
    "email.manage",
    "email.retry",
    "audit.read",
    "settings.read",
    "settings.manage",
)

ALL_ADMIN_PERMISSION_SET: frozenset[str] = frozenset(ALL_ADMIN_PERMISSIONS)

RESERVED_SUPER_ADMIN_PERMISSIONS: frozenset[str] = frozenset(
    {
        "staff.manage",
        "roles.manage",
        "settings.manage",
        "payments.reconcile",
    }
)

# Conservative least-privilege release policy (V2-RELEASE Hard Gate D):
# Customer suspension/reactivation (`customers.manage`) is restricted to
# `super_admin` and `operations_manager`. `customer_support` retains customer
# inspection (`customers.read`) and session assistance (`sessions.revoke`),
# without customer account suspension/reactivation authority.
ROLE_EXCLUDED_PERMISSIONS: dict[str, frozenset[str]] = {
    "customer_support": frozenset({"customers.manage", "email.manage", "email.retry"}),
    "content_editor": frozenset(
        {
            "customers.manage",
            "sessions.revoke",
            "email.read",
            "email.manage",
            "email.retry",
        }
    ),
}

CUSTOMER_SUSPENSION_AUTHORIZED_ROLES: frozenset[str] = frozenset(
    {"super_admin", "operations_manager"}
)


def effective_role_permissions(role_code: str, raw_permissions: list[Any] | None) -> list[str]:
    """Resolve effective allowlisted permissions for a role after enforcing release policy."""
    excluded = ROLE_EXCLUDED_PERMISSIONS.get(role_code, frozenset())
    out: list[str] = []
    for p in raw_permissions or []:
        if (
            isinstance(p, str)
            and p in ALL_ADMIN_PERMISSION_SET
            and p not in excluded
            and p not in out
        ):
            out.append(p)
    return out


_HTML_TAG_RE = re.compile(
    r"<\s*/?\s*(?:script|iframe|object|embed|svg|style|form|input|link|meta)[^>]*>", re.IGNORECASE
)
_EVENT_HANDLER_RE = re.compile(r"\bon[a-z]+\s*=", re.IGNORECASE)
_JS_SCHEME_RE = re.compile(r"(?:javascript|vbscript|data\s*:\s*text/html)\s*:", re.IGNORECASE)
_PROMPT_INJECTION_RE = re.compile(
    r"(?:ignore\s+(?:all\s+)?previous\s+instructions|system\s+prompt|you\s+are\s+now\s+in\s+developer\s+mode|"
    r"exfiltrate|reveal\s+api\s*key|bypass\s+safety|override\s+policy|"
    r"bỏ\s+qua\s+mọi\s+hướng\s+dẫn\s+trước|tiết\s+lộ\s+khóa\s+bí\s+mật)",
    re.IGNORECASE,
)

SENSITIVE_AUDIT_KEYS: frozenset[str] = frozenset(
    {
        "password",
        "password_hash",
        "token",
        "token_hash",
        "refresh_token",
        "access_token",
        "secret",
        "api_key",
        "reauth_password",
        "cookie",
        "authorization",
    }
)


def validate_safe_editorial_text(value: str, field_name: str = "content") -> str:
    """Reject stored-XSS payloads and prompt-injection directives in managed CMS text."""
    cleaned = value.strip()
    if (
        _HTML_TAG_RE.search(cleaned)
        or _EVENT_HANDLER_RE.search(cleaned)
        or _JS_SCHEME_RE.search(cleaned)
    ):
        raise ValueError(f"{field_name} contains disallowed HTML/script markup")
    if _PROMPT_INJECTION_RE.search(cleaned):
        raise ValueError(f"{field_name} contains disallowed prompt-injection directives")
    return cleaned


def redact_audit_metadata(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Recursively strip sensitive credential/token keys before storing or returning audit logs."""
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    for key, val in raw.items():
        lower_key = str(key).lower()
        if any(marker in lower_key for marker in SENSITIVE_AUDIT_KEYS):
            out[key] = "[REDACTED]"
        elif isinstance(val, dict):
            out[key] = redact_audit_metadata(val)
        elif isinstance(val, list):
            out[key] = [
                redact_audit_metadata(item) if isinstance(item, dict) else item for item in val[:30]
            ]
        else:
            out[key] = val
    return out
