"""Report, and with --apply remove, expired guest surveys and conversations.

Owned, ordered, saved and unexpired data is never selected. Uses DATABASE_URL of the environment.

    python scripts/cleanup_guest_data.py            # counts only
    python scripts/cleanup_guest_data.py --apply    # one batch of at most 200 rows per table
"""

import argparse
import asyncio
import sys
from pathlib import Path

SERVICE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

from app.core.event_loop import platform_loop_factory  # noqa: E402
from app.infrastructure.database import AsyncSessionFactory, engine  # noqa: E402
from app.infrastructure.guest_retention import count_expired, purge_expired  # noqa: E402


async def run(apply: bool) -> None:
    async with AsyncSessionFactory() as session:
        print("expired guest rows:", await count_expired(session))
    if apply:
        async with AsyncSessionFactory() as session:
            print("removed:", await purge_expired(session))
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="delete instead of only counting")
    asyncio.run(run(parser.parse_args().apply), loop_factory=platform_loop_factory)
