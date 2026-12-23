"""Cryptographic, masking, redaction, and authenticated-encryption helpers for ADORA Email."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
from typing import Any
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import Settings

_ENVELOPE_VERSION = "v1"
_REDACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bxkeysib-[A-Za-z0-9_-]{12,}\b", re.IGNORECASE), "[redacted-api-key]"),
    (re.compile(r"\b(?:AIza|sk-)[A-Za-z0-9_-]{12,}\b"), "[redacted-api-key]"),
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
        "[redacted-jwt]",
    ),
    (re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{8,}\b", re.IGNORECASE), "Bearer [redacted-token]"),
    (re.compile(r"[?&]token=[A-Za-z0-9._~%-]+", re.IGNORECASE), "?token=[redacted]"),
    (
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[redacted-email]",
    ),
)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def hash_email(email: str) -> str:
    return hashlib.sha256(normalize_email(email).encode("utf-8")).hexdigest()


def mask_email(email: str) -> str:
    """Mask an email address for safe operational display (e.g. m***h@example.com)."""
    norm = normalize_email(email)
    if "@" not in norm:
        return "***"
    local, domain = norm.split("@", 1)
    if len(local) <= 1:
        masked_local = "*"
    elif len(local) == 2:
        masked_local = f"{local[0]}*"
    else:
        masked_local = f"{local[0]}***{local[-1]}"
    return f"{masked_local}@{domain}"


def redact_provider_error(raw: str | None, *, max_len: int = 280) -> str:
    """Sanitize provider or transport error text before storing in DB or showing to staff."""
    if not raw:
        return ""
    cleaned = " ".join(str(raw).split())
    for pat, repl in _REDACT_PATTERNS:
        cleaned = pat.sub(repl, cleaned)
    return cleaned[:max_len]


def generate_numeric_otp(length: int = 6) -> str:
    """Generate a cryptographically secure numeric OTP string of exact length."""
    if not 6 <= length <= 8:
        raise ValueError("OTP length must be between 6 and 8 digits")
    upper = 10**length
    return f"{secrets.randbelow(upper):0{length}d}"


def compute_otp_hmac(
    settings: Settings,
    *,
    user_id: UUID,
    purpose: str,
    email_normalized: str,
    code: str,
) -> str:
    """Compute a keyed HMAC-SHA256 digest binding low-entropy OTP to account, purpose, and email."""
    key_bytes = settings.email_otp_hmac_key.get_secret_value().encode("utf-8")
    msg = f"adora-otp-v1:{user_id}:{purpose}:{normalize_email(email_normalized)}:{code.strip()}"
    return hmac.new(key_bytes, msg.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_otp_hmac(
    settings: Settings,
    *,
    expected_digest: str,
    user_id: UUID,
    purpose: str,
    email_normalized: str,
    candidate_code: str,
) -> bool:
    """Constant-time verification of a candidate OTP against a stored keyed HMAC digest."""
    computed = compute_otp_hmac(
        settings,
        user_id=user_id,
        purpose=purpose,
        email_normalized=email_normalized,
        code=candidate_code,
    )
    return hmac.compare_digest(expected_digest, computed)


def _derive_outbox_aes_key(settings: Settings) -> bytes:
    raw_key = settings.email_outbox_encryption_key.get_secret_value().encode("utf-8")
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"adora-email-outbox-aes256gcm-v1",
        info=b"outbox-payload-at-rest",
    )
    return hkdf.derive(raw_key)


def encrypt_outbox_payload(settings: Settings, payload: dict[str, Any], *, aad: str = "") -> str:
    """Encrypt sensitive transactional email payload at rest with AES-256-GCM."""
    key = _derive_outbox_aes_key(settings)
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    plaintext = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ciphertext = aesgcm.encrypt(nonce, plaintext, aad.encode("utf-8") if aad else None)
    blob = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")
    return f"{_ENVELOPE_VERSION}:{blob}"


def decrypt_outbox_payload(
    settings: Settings, encrypted_token: str, *, aad: str = ""
) -> dict[str, Any]:
    """Decrypt and authenticate an outbox payload encrypted by encrypt_outbox_payload."""
    if ":" not in encrypted_token:
        raise ValueError("Malformed encrypted outbox payload")
    version, blob = encrypted_token.split(":", 1)
    if version != _ENVELOPE_VERSION:
        raise ValueError(f"Unsupported outbox encryption envelope version: {version}")
    raw = base64.urlsafe_b64decode(blob.encode("ascii"))
    if len(raw) < 28:
        raise ValueError("Truncated encrypted outbox payload")
    nonce, ciphertext = raw[:12], raw[12:]
    key = _derive_outbox_aes_key(settings)
    aesgcm = AESGCM(key)
    try:
        plaintext = aesgcm.decrypt(nonce, ciphertext, aad.encode("utf-8") if aad else None)
    except InvalidTag as exc:
        raise ValueError("Outbox payload authentication failed (wrong key or tampered)") from exc
    data: dict[str, Any] = json.loads(plaintext.decode("utf-8"))
    return data
