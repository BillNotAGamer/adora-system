"""Internal editorial affinities, not source facts, popularity or R2/R3 evidence.

Reviewed against the accepted final-v2 eligible pool. Explicit identities only;
source taxonomy, coordinates, provenance and original records remain untouched.
"""

import hashlib
import json
from collections import Counter

from app.modules.demo_planning import regions, visiting
from app.modules.demo_planning.dataset import verified_document
from app.modules.demo_planning.knowledge import Knowledge, distance
from app.modules.demo_planning.schemas import ReferencePlace

VERSION = "adora-editorial-reference-v1"
# identity: (editorial category, supported interests, preference weight)
SELECTION: dict[str, tuple[str, tuple[str, ...], int]] = {
    "osm:node/5070808921": ("streetscape", ("culture", "discovery"), 100),  # Old Quarter
    "osm:way/178995262": ("architecture", ("culture", "discovery"), 95),  # Ngoc Son
    "osm:way/340128580": ("history", ("culture", "discovery"), 90),  # Hoa Lo
    "osm:node/445345255": ("history", ("culture", "discovery"), 82),  # 48 Hang Ngang
    "osm:way/339936730": ("museum", ("culture", "discovery"), 95),  # Ethnology
    "osm:way/480826771": ("literature", ("culture", "discovery"), 85),
    "osm:way/409390951": ("art", ("culture", "discovery"), 82),
    "osm:way/1219991538": ("architecture", ("culture", "discovery"), 88),
    "osm:way/208255133": ("museum", ("culture", "discovery"), 78),
    "osm:node/11598941137": ("landscape", ("nature", "discovery"), 100),
    "osm:way/473547263": ("garden", ("nature", "discovery"), 94),
    "osm:way/99660966": ("park", ("nature", "discovery"), 90),
    "osm:relation/20594897": ("park", ("nature", "discovery"), 88),
    "osm:node/14409148035": ("viewpoint", ("nature", "discovery"), 88),
    "osm:way/99661160": ("garden", ("nature", "discovery"), 86),
    "osm:node/1160978742": ("landscape", ("nature", "discovery"), 85),
    "osm:way/302872188": ("museum", ("culture", "discovery"), 100),
    "osm:way/780440810": ("coastal", ("nature", "culture", "discovery"), 90),
    "osm:node/5273999621": ("public-art", ("culture", "discovery"), 86),
    "osm:way/39268284": ("architecture", ("culture", "discovery"), 100),
    "osm:node/4171964390": ("craft", ("culture", "discovery"), 94),
    "osm:node/7127442985": ("performance-reference", ("culture", "discovery"), 88),
    "osm:way/565592419": ("museum", ("culture", "discovery"), 92),
}
# Reviewed attractions carry their own category, interests and weight.
SELECTION.update(
    {
        row["place"]["id"]: (
            row["editorial"],
            tuple(row["place"]["topics"]),
            row["priority"],
        )
        for row in verified_document()["attractions"]
    }
)
# Region: (sight the suggested stay area is measured from, description of that area).
AREAS = {key: (r.stay_anchor, r.stay_note) for key, r in regions.REGIONS.items()}


def area_reference(cluster: str, knowledge: Knowledge) -> ReferencePlace | None:
    """Anchor for the suggested stay area, or the best-ranked place of an older catalogue."""
    anchor = knowledge.published.get(AREAS[cluster][0])
    if anchor is not None and anchor.cluster == cluster:
        return anchor
    pool = [p for p in knowledge.places.values() if p.cluster == cluster]
    return min(
        pool, key=lambda p: (-SELECTION.get(p.id, ("", (), 0))[2], p.id), default=None
    )


def digest() -> str:
    return hashlib.sha256(
        json.dumps([VERSION, SELECTION, AREAS], ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def interests(place: ReferencePlace) -> set[str]:
    return set(SELECTION.get(place.id, ("", (), 0))[1])


def ordered(
    options: list[ReferencePlace], chosen: list[ReferencePlace], used: Counter[str]
) -> list[ReferencePlace]:
    def key(place: ReferencePlace) -> tuple[float, str]:
        category, _, priority = SELECTION.get(place.id, (place.taxonomy, (), 0))
        penalty = used[category] * 16
        nearby = distance(chosen[-1], place) * 6 if chosen else 0
        closed = 10_000 if visiting.off_limits(place.id) else 0
        return (-(priority - penalty - nearby - closed), place.id)

    # Unknown/synthetic fixtures retain the original stable ID/nearest policy.
    if not any(p.id in SELECTION for p in options):
        return sorted(options, key=lambda p: (distance(chosen[-1], p) if chosen else 0, p.id))
    return sorted(options, key=key)
