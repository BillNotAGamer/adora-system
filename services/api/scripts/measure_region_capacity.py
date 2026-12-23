"""Measure with the real planner how many days each region can fill, without padding.

    python services/api/scripts/measure_region_capacity.py <workspace>/verified-attractions-v2

A day counts only when the planner places at least two checked sights in it, or one visit of four
hours or more, such as a mountain. A region whose sights
fill two or more days is `journey_ready` up to that length (seven at most); any other region stays
`discovery_ready`. The result goes to `sources/capacity.json`, which the region list is built from.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.demo_planning import regions, smart  # noqa: E402
from app.modules.demo_planning.knowledge import Knowledge, load_verified  # noqa: E402
from app.modules.demo_planning.service import FULL_DAY_VISIT_MINUTES  # noqa: E402
from app.modules.demo_planning.smart_schemas import Intent, SmartRequest  # noqa: E402

LONGEST = 7
VISITS_PER_DAY = 2
EVERYTHING: list[Intent] = ["culture", "nature", "discovery"]


async def every_day_is_full(
    knowledge: Knowledge, cluster: str, days: int, intents: list[Intent] | None = None
) -> bool:
    """Plan that trip without any transport constraint and look at its thinnest day."""
    start = next(p.id for p in knowledge.places.values() if p.cluster == cluster)
    request = SmartRequest(
        destination_id=start,
        origin="SGN",
        start_date="2027-01-10",
        days=days,
        intents=intents or EVERYTHING,
    )
    result = await smart.compose(
        request, knowledge, without_transport=True, schedule_without_transport=True
    )
    return all(
        len(day.visits) >= VISITS_PER_DAY
        or sum(v.estimated_visit_minutes for v in day.visits) >= FULL_DAY_VISIT_MINUTES
        for day in result.days
    )


async def capacity(knowledge: Knowledge, cluster: str) -> int:
    """Longest trip where every shorter trip is full too; 0 when two days cannot be filled."""
    longest = 0
    for days in range(2, LONGEST + 1):
        if not await every_day_is_full(knowledge, cluster, days):
            break
        longest = days
    return longest


async def main(workspace: Path) -> int:
    knowledge = load_verified()
    measured = {}
    for key, region in regions.READY.items():
        days = await capacity(knowledge, key)
        measured[key] = {
            "status": "journey_ready" if days else "discovery_ready",
            "max_days": days,
        }
        print(f"{region.name}: {days} (listed {region.max_days})")
    for key in regions.REGIONS:
        if key not in measured:
            measured[key] = {"status": "discovery_ready", "max_days": 0}
    path = workspace / "sources/capacity.json"
    body = {"rule": (__doc__ or "").split("\n\n")[2], "regions": measured}
    path.write_text(
        json.dumps(body, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    raise SystemExit(asyncio.run(main(Path(sys.argv[1]))))
