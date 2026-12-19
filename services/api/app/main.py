"""ADORA FastAPI application factory, cloud lifespan hooks, and ASGI entry point."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ExceptionHandler

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import (
    http_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from app.core.logging import configure_logging
from app.core.middleware import OriginAuthMiddleware, RequestContextMiddleware
from app.infrastructure.cache import close_redis_clients
from app.infrastructure.database import AsyncSessionFactory
from app.infrastructure.guest_retention import run_retention_loop
from app.modules.email.outbox import run_outbox_batch_once

logger = logging.getLogger("adora.app.lifespan")


async def _inprocess_email_outbox_loop(settings: Settings, stop_event: asyncio.Event) -> None:
    """Safely drain PostgreSQL Transactional Outbox in single-service free-tier deployments.

    Uses the identical transactional `SELECT ... FOR UPDATE SKIP LOCKED` + lease recovery
    mechanism as the standalone worker CLI (`python -m app.modules.email.worker`).
    """
    worker_id = f"inproc-{socket.gethostname()}-{os.getpid()}-{uuid4().hex[:6]}"
    poll_seconds = max(1.0, float(settings.email_inprocess_worker_poll_seconds))
    logger.info(
        "In-process email outbox worker started",
        extra={
            "worker_id": worker_id,
            "delivery_mode": settings.email_delivery_mode,
            "poll_seconds": poll_seconds,
        },
    )
    try:
        while not stop_event.is_set():
            claimed = 0
            try:
                async with AsyncSessionFactory() as session:
                    summary = await run_outbox_batch_once(
                        session,
                        settings,
                        worker_id=worker_id,
                        limit=5,
                    )
                    claimed = int(summary.get("claimed", 0))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "In-process outbox batch encountered an error: %s",
                    type(exc).__name__,
                )
            if claimed == 0:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop_event.wait(), timeout=poll_seconds)
    except asyncio.CancelledError:
        logger.info(
            "In-process email outbox worker cancelled cleanly", extra={"worker_id": worker_id}
        )
        raise
    finally:
        logger.info("In-process email outbox worker stopped", extra={"worker_id": worker_id})


@asynccontextmanager
async def _lifespan(application: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    stop_event = asyncio.Event()
    worker_task: asyncio.Task[None] | None = None

    if settings.email_inprocess_worker_enabled and settings.email_delivery_mode != "disabled":
        worker_task = asyncio.create_task(
            _inprocess_email_outbox_loop(settings, stop_event),
            name="adora-inprocess-email-outbox",
        )
        application.state.email_worker_task = worker_task
    else:
        application.state.email_worker_task = None

    retention_task = (
        asyncio.create_task(
            run_retention_loop(AsyncSessionFactory, stop_event), name="adora-guest-retention"
        )
        if settings.guest_retention_enabled
        else None
    )

    try:
        yield
    finally:
        stop_event.set()
        for task in (worker_task, retention_task):
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await asyncio.wait_for(task, timeout=5.0)
        await close_redis_clients()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    hide_docs = (
        settings.disable_api_docs
        or settings.origin_auth_required
        or settings.environment in {"staging", "production"}
    )

    application = FastAPI(
        title="ADORA API",
        version="1.0.0",
        description="Authoritative API contract for ADORA web and mobile clients.",
        docs_url=None if hide_docs else "/docs",
        redoc_url=None if hide_docs else "/redoc",
        openapi_url=None if hide_docs else "/openapi.json",
        lifespan=_lifespan,
    )
    application.add_middleware(OriginAuthMiddleware)
    application.add_middleware(RequestContextMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_exception_handler(
        RequestValidationError, cast(ExceptionHandler, validation_error_handler)
    )
    application.add_exception_handler(HTTPException, cast(ExceptionHandler, http_error_handler))
    application.add_exception_handler(Exception, cast(ExceptionHandler, unhandled_error_handler))
    application.include_router(api_router, prefix=settings.api_v1_prefix)
    return application


app = create_app()
