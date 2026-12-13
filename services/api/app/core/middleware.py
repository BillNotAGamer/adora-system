"""Request correlation, origin authentication, and access logging."""

import hmac
import logging
import time
import uuid

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import get_settings
from app.modules.service_commerce.sepay_config import WEBHOOK_PATH

logger = logging.getLogger("adora.access")

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
_PROXY_FORWARD_HEADERS = (
    "cf-connecting-ip",
    "cf-ray",
    "x-forwarded-for",
    "x-forwarded-host",
    "forwarded",
)


def _is_direct_loopback_health_check(request: Request) -> bool:
    """Permit unauthenticated loopback /api/v1/health ONLY for direct local workstation probes."""
    if request.method != "GET" or request.url.path != "/api/v1/health":
        return False
    client_host = request.client.host if request.client else ""
    if client_host not in _LOOPBACK_HOSTS:
        return False
    return not any(request.headers.get(h) for h in _PROXY_FORWARD_HEADERS)


class OriginAuthMiddleware(BaseHTTPMiddleware):
    """Fail-closed constant-time server-to-server origin authentication middleware.

    When ``ADORA_ORIGIN_AUTH_REQUIRED=true``, every incoming request (except direct local
    workstation loopback probes to ``GET /api/v1/health``) must present the exact shared
    high-entropy secret in ``X-Adora-Origin-Token``.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings = get_settings()
        if not settings.origin_auth_required:
            return await call_next(request)

        if _is_direct_loopback_health_check(request):
            return await call_next(request)

        if (
            request.method == "POST"
            and request.url.path == settings.api_v1_prefix + WEBHOOK_PATH
        ):
            return await call_next(request)

        # In managed cloud deployments (Render Free), the platform health-check proxy
        # probes GET/HEAD /api/v1/health from internal infrastructure IPs without custom
        # headers. Only the minimal static liveness probe is exempt; /ready and all API
        # endpoints still strictly require constant-time X-Adora-Origin-Token validation.
        if (
            settings.cloud_runtime_enabled
            and request.method in {"GET", "HEAD"}
            and request.url.path == "/api/v1/health"
        ):
            return await call_next(request)

        expected = (
            settings.origin_auth_secret.get_secret_value().strip()
            if settings.origin_auth_secret is not None
            else ""
        )
        provided = request.headers.get("x-adora-origin-token", "").strip()
        if not expected or len(expected) < 32 or not provided:
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "origin_auth_required",
                        "message": "Origin authentication required",
                    }
                },
                headers={"Cache-Control": "no-store"},
            )
        if not hmac.compare_digest(expected.encode("utf-8"), provided.encode("utf-8")):
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "origin_auth_invalid",
                        "message": "Origin authentication failed",
                    }
                },
                headers={"Cache-Control": "no-store"},
            )
        return await call_next(request)


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("x-request-id", str(uuid.uuid4()))
        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["x-request-id"] = request_id
        logger.info(
            "Request completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response
