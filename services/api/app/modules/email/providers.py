"""Typed transactional email provider abstraction: Local Email Sink & Brevo REST API v3."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import urlparse
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import httpx

from app.core.config import REPOSITORY_ROOT, Settings
from app.modules.email.crypto import redact_provider_error

logger = logging.getLogger(__name__)

BREVO_OFFICIAL_ENDPOINT = "https://api.brevo.com/v3/smtp/email"
MAX_TOTAL_ATTACHMENT_BYTES = 8 * 1024 * 1024  # 8 MB conservative ceiling below Brevo API limits
SENSITIVE_CATEGORIES = frozenset({"account_verification_otp", "password_reset", "password_changed"})

ProviderOutcome = Literal[
    "provider_accepted",
    "retryable_failure",
    "permanent_failure",
    "uncertain_delivery",
]


@dataclass(frozen=True)
class EmailAttachment:
    filename: str
    mime_type: str
    content_bytes: bytes
    sha256: str
    document_kind: str = "attachment"


@dataclass(frozen=True)
class ProviderEmailRequest:
    message_id: UUID
    logical_key: str
    correlation_id: UUID
    category: str
    template_code: str
    template_version: str
    recipient_email: str
    recipient_name: str
    subject: str
    html_content: str
    text_content: str
    attachments: tuple[EmailAttachment, ...] = ()
    # Optional metadata preserved ONLY for local_sink testing compatibility (never sent to Brevo)
    sink_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ProviderSendResult:
    outcome: ProviderOutcome
    provider_name: str
    provider_message_id: str | None = None
    http_status: int | None = None
    error_code: str | None = None
    error_redacted: str | None = None


class EmailProvider(Protocol):
    provider_name: str

    async def send(self, req: ProviderEmailRequest) -> ProviderSendResult: ...


def validate_brevo_endpoint_url(url: str) -> str:
    """Strictly validate Brevo API v3 endpoint URL to prevent secret exfiltration."""
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or parsed.netloc.lower() != "api.brevo.com":
        raise ValueError("Brevo endpoint must use https://api.brevo.com")
    if parsed.path.rstrip("/") != "/v3/smtp/email":
        raise ValueError("Brevo endpoint path must be /v3/smtp/email")
    return BREVO_OFFICIAL_ENDPOINT


class LocalSinkEmailProvider:
    """Writes structured JSON envelopes outside Git for local/offline verification."""

    provider_name = "local_sink"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _resolve_sink_dir(self) -> Path | None:
        sink_dir = self._settings.email_sink_dir
        if sink_dir is None:
            return None
        resolved_sink = sink_dir.resolve()
        resolved_repo = REPOSITORY_ROOT.resolve()
        if resolved_sink == resolved_repo or resolved_repo in resolved_sink.parents:
            logger.warning("Refusing to write email sink envelope inside repository root")
            return None
        return resolved_sink

    async def send(self, req: ProviderEmailRequest) -> ProviderSendResult:
        sink_dir = self._resolve_sink_dir()
        if sink_dir is None:
            return ProviderSendResult(
                outcome="permanent_failure",
                provider_name=self.provider_name,
                error_code="local_sink_unconfigured",
                error_redacted="Local email sink directory is not configured outside repository",
            )

        now = datetime.now(UTC)
        provider_msg_id = f"<local-sink-{uuid4().hex}@adora.local>"
        attachment_summary = [
            {
                "filename": att.filename,
                "mime_type": att.mime_type,
                "byte_size": len(att.content_bytes),
                "sha256": att.sha256,
                "document_kind": att.document_kind,
            }
            for att in req.attachments
        ]
        envelope: dict[str, Any] = {
            "message_id": str(req.message_id),
            "provider_message_id": provider_msg_id,
            "logical_key": req.logical_key,
            "correlation_id": str(req.correlation_id),
            "delivery_mode": "local_sink",
            "category": req.category,
            "template_code": req.template_code,
            "template_version": req.template_version,
            "recipient_email": req.recipient_email,
            "recipient_name": req.recipient_name,
            "subject": req.subject,
            "html_content": req.html_content,
            "text_content": req.text_content,
            "attachments": attachment_summary,
            "created_at_utc": now.isoformat(),
        }
        # Preserve V2-03 compatibility fields (purpose, action_url, otp_code, expires_at_utc)
        for k, v in req.sink_metadata.items():
            if v is not None:
                envelope[k] = v

        sink_dir.mkdir(parents=True, exist_ok=True)
        stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
        purpose_tag = str(req.sink_metadata.get("purpose") or req.category)
        final_path = sink_dir / f"{stamp}_{purpose_tag}_{req.message_id.hex[:12]}.json"
        temp_path = sink_dir / f".{final_path.name}.tmp"
        temp_path.write_text(json.dumps(envelope, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp_path, final_path)

        return ProviderSendResult(
            outcome="provider_accepted",
            provider_name=self.provider_name,
            provider_message_id=provider_msg_id,
            http_status=201,
        )


class BrevoEmailProvider:
    """Brevo REST API v3 Transactional Email Adapter (POST https://api.brevo.com/v3/smtp/email)."""

    provider_name = "brevo"

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._endpoint = validate_brevo_endpoint_url(settings.brevo_api_url)
        self._http_client = http_client

    def _validate_api_key(self) -> str | None:
        if self._settings.brevo_api_key is None:
            return None
        val = self._settings.brevo_api_key.get_secret_value().strip()
        if not val or any(m in val.lower() for m in ("change_me", "placeholder", "replace")):
            return None
        return val

    def build_request_body(self, req: ProviderEmailRequest) -> dict[str, Any]:
        """Construct a validated Brevo v3 /smtp/email JSON payload."""
        total_att_bytes = sum(len(att.content_bytes) for att in req.attachments)
        if total_att_bytes > MAX_TOTAL_ATTACHMENT_BYTES:
            raise ValueError(
                f"Total attachment size ({total_att_bytes} bytes) exceeds "
                f"limit ({MAX_TOTAL_ATTACHMENT_BYTES} bytes)"
            )

        to_entry: dict[str, Any] = {
            "email": req.recipient_email,
            "name": req.recipient_name[:120],
        }
        # Disable open-tracking pixel on sensitive transactional emails where supported.
        if req.category in SENSITIVE_CATEGORIES:
            to_entry["removeTrackingPixel"] = True

        idempotency_uuid = str(uuid5(NAMESPACE_URL, f"adora-email:{req.logical_key}"))
        headers_map: dict[str, str] = {
            "X-Adora-Correlation-Id": str(req.correlation_id),
            "X-Adora-Category": req.category,
            "X-Adora-Template-Version": req.template_version,
            "idempotencyKey": idempotency_uuid,
        }

        payload: dict[str, Any] = {
            "sender": {
                "name": self._settings.email_from_name,
                "email": self._settings.email_from_address,
            },
            "to": [to_entry],
            "subject": req.subject,
            "htmlContent": req.html_content,
            "textContent": req.text_content,
            "tags": [f"adora:{req.category}", f"tpl:{req.template_version}"],
            "headers": headers_map,
        }
        if self._settings.email_reply_to:
            payload["replyTo"] = {
                "email": self._settings.email_reply_to,
                "name": self._settings.email_from_name,
            }
        if req.attachments:
            payload["attachment"] = [
                {
                    "name": att.filename,
                    "content": base64.b64encode(att.content_bytes).decode("ascii"),
                }
                for att in req.attachments
            ]
        return payload

    async def send(self, req: ProviderEmailRequest) -> ProviderSendResult:
        api_key = self._validate_api_key()
        if api_key is None:
            return ProviderSendResult(
                outcome="permanent_failure",
                provider_name=self.provider_name,
                error_code="missing_or_invalid_api_key",
                error_redacted="Brevo API key is missing or contains a placeholder value",
            )

        try:
            body = self.build_request_body(req)
        except ValueError as exc:
            return ProviderSendResult(
                outcome="permanent_failure",
                provider_name=self.provider_name,
                error_code="invalid_payload",
                error_redacted=redact_provider_error(str(exc)),
            )

        headers = {
            "api-key": api_key,
            "accept": "application/json",
            "content-type": "application/json",
        }
        timeout = httpx.Timeout(float(self._settings.email_timeout_seconds))
        owns_client = self._http_client is None
        client = (
            self._http_client
            if self._http_client is not None
            else httpx.AsyncClient(timeout=timeout, follow_redirects=False)
        )
        try:
            resp = await client.post(self._endpoint, json=body, headers=headers)
        except (httpx.ConnectTimeout, httpx.ConnectError, httpx.ProxyError) as exc:
            # Definitive pre-transmission failure: TCP/TLS connection was never established,
            # so Brevo never received the request and bounded retry is safe.
            return ProviderSendResult(
                outcome="retryable_failure",
                provider_name=self.provider_name,
                error_code="network_connect_error",
                error_redacted=redact_provider_error(f"Pre-send connection error: {exc}"),
            )
        except httpx.TimeoutException:
            # Ambiguous outcome: Brevo may have accepted and sent the email despite timeout.
            # Brevo single-message requests have no guaranteed server-side deduplication;
            # NEVER blindly auto-resend — require controlled reconciliation.
            return ProviderSendResult(
                outcome="uncertain_delivery",
                provider_name=self.provider_name,
                error_code="request_timeout_ambiguous",
                error_redacted=(
                    "Request to Brevo timed out after transmission; delivery outcome is uncertain"
                ),
            )
        except (httpx.NetworkError, httpx.RemoteProtocolError) as exc:
            # Post-connect transport error (ReadError, WriteError, RemoteProtocolError):
            # cannot prove request was not accepted by Brevo -> mark uncertain_delivery.
            return ProviderSendResult(
                outcome="uncertain_delivery",
                provider_name=self.provider_name,
                error_code="request_transport_ambiguous",
                error_redacted=redact_provider_error(
                    f"Ambiguous post-connect transport error contacting Brevo: {exc}"
                ),
            )
        except httpx.HTTPError as exc:
            return ProviderSendResult(
                outcome="uncertain_delivery",
                provider_name=self.provider_name,
                error_code="http_transport_ambiguous",
                error_redacted=redact_provider_error(
                    f"Ambiguous HTTP error contacting Brevo: {exc}"
                ),
            )
        finally:
            if owns_client:
                await client.aclose()

        status_code = resp.status_code
        # Reject redirects strictly (prevent leaking api-key to arbitrary hosts)
        if 300 <= status_code < 400:
            return ProviderSendResult(
                outcome="permanent_failure",
                provider_name=self.provider_name,
                http_status=status_code,
                error_code="unsafe_redirect_blocked",
                error_redacted="Blocked unexpected HTTP redirect from email provider endpoint",
            )

        parsed_json: dict[str, Any] | None = None
        try:
            raw_parsed = resp.json()
            if isinstance(raw_parsed, dict):
                parsed_json = raw_parsed
        except ValueError:
            parsed_json = None

        if status_code == 201:
            msg_id = (
                str(parsed_json.get("messageId") or "").strip() if parsed_json is not None else ""
            )
            if not msg_id:
                return ProviderSendResult(
                    outcome="uncertain_delivery",
                    provider_name=self.provider_name,
                    http_status=status_code,
                    error_code="invalid_provider_response",
                    error_redacted="Brevo returned HTTP 201 without a valid messageId",
                )
            # HTTP 201 + messageId means PROVIDER ACCEPTED, NOT confirmed inbox delivery.
            return ProviderSendResult(
                outcome="provider_accepted",
                provider_name=self.provider_name,
                provider_message_id=msg_id[:240],
                http_status=status_code,
            )

        provider_code = str((parsed_json or {}).get("code") or "").lower()
        provider_msg = str((parsed_json or {}).get("message") or resp.text[:240] or "")
        redacted_msg = redact_provider_error(provider_msg)

        if status_code == 400:
            return ProviderSendResult(
                outcome="permanent_failure",
                provider_name=self.provider_name,
                http_status=status_code,
                error_code="invalid_payload",
                error_redacted=redacted_msg or "Brevo rejected request payload (400)",
            )
        if status_code == 401:
            if "ip" in provider_msg.lower() or "unauthorized_ip" in provider_code:
                err_code = "unauthorized_ip"
            else:
                err_code = "invalid_credentials"
            return ProviderSendResult(
                outcome="permanent_failure",
                provider_name=self.provider_name,
                http_status=status_code,
                error_code=err_code,
                error_redacted=redacted_msg or "Brevo rejected authentication or source IP (401)",
            )
        if status_code in {402, 403}:
            return ProviderSendResult(
                outcome="permanent_failure",
                provider_name=self.provider_name,
                http_status=status_code,
                error_code="account_restricted",
                error_redacted=redacted_msg
                or f"Brevo account or sender restricted ({status_code})",
            )
        if status_code == 429:
            return ProviderSendResult(
                outcome="retryable_failure",
                provider_name=self.provider_name,
                http_status=status_code,
                error_code="rate_limited",
                error_redacted=redacted_msg or "Brevo rate limit reached (429)",
            )
        if status_code >= 500:
            # Brevo documents headers.idempotencyKey (30-min TTL) for batch requests, NOT universal
            # single-message deduplication. A 5xx may occur after upstream acceptance/queuing, so
            # single-message 5xx is treated as uncertain_delivery rather than blind auto-retry.
            return ProviderSendResult(
                outcome="uncertain_delivery",
                provider_name=self.provider_name,
                http_status=status_code,
                error_code="provider_5xx_ambiguous",
                error_redacted=redacted_msg
                or f"Brevo returned ambiguous server error ({status_code}); reconcile before retry",
            )

        return ProviderSendResult(
            outcome="permanent_failure",
            provider_name=self.provider_name,
            http_status=status_code,
            error_code=f"provider_http_{status_code}",
            error_redacted=redacted_msg or f"Unexpected Brevo status ({status_code})",
        )


def compute_attachment_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
