"""Lightweight PostgreSQL Transactional Email Outbox Worker CLI.

Polls `adora.email_outbox_messages` safely across restarts and concurrent workers
using `SELECT ... FOR UPDATE SKIP LOCKED` and processing leases.

Usage:
  python -m app.modules.email.worker --poll-interval 1.0
  python -m app.modules.email.worker --once
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import logging
import os
import signal
import socket
import sys
from uuid import uuid4

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.infrastructure.database import AsyncSessionFactory
from app.modules.email.outbox import run_outbox_batch_once

logger = logging.getLogger("adora.email.worker")


async def _run_loop(*, poll_interval: float, batch_size: int, once: bool, worker_id: str) -> None:
    settings = get_settings()
    stop_event = asyncio.Event()

    def _handle_stop(*_args: object) -> None:
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(ValueError, OSError):
            signal.signal(sig, _handle_stop)

    logger.info(
        "Email outbox worker started",
        extra={
            "worker_id": worker_id,
            "delivery_mode": settings.email_delivery_mode,
            "operational_enabled": settings.email_operational_enabled,
            "live_test_enabled": settings.brevo_live_test_enabled,
            "once": once,
        },
    )

    while not stop_event.is_set():
        async with AsyncSessionFactory() as session:
            summary = await run_outbox_batch_once(
                session, settings, worker_id=worker_id, limit=batch_size
            )
        if once:
            print(json.dumps({"worker_id": worker_id, **summary}))
            return
        if summary.get("claimed", 0) == 0:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop_event.wait(), timeout=poll_interval)


def main() -> None:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    parser = argparse.ArgumentParser(description="ADORA Transactional Email Outbox Worker")
    parser.add_argument("--poll-interval", type=float, default=1.0)
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--once", action="store_true", help="Drain one batch and exit")
    parser.add_argument("--worker-id", default=None)
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings.log_level)
    wid = args.worker_id or f"{socket.gethostname()}-{os.getpid()}-{uuid4().hex[:6]}"
    try:
        asyncio.run(
            _run_loop(
                poll_interval=max(0.2, args.poll_interval),
                batch_size=max(1, min(50, args.batch_size)),
                once=args.once,
                worker_id=wid,
            )
        )
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
