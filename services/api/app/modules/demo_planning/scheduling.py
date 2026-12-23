"""One scheduling rule set for every ADORA itinerary.

The Survey composer, the assistant, Workspace edits and the reference planner all time and cost a
day through this module, so the same stops never get different hours or a different local estimate
depending on which screen produced them. Visits follow the opening hours ADORA could confirm; where
none are known the time is only a planning estimate. No traffic or supplier price is implied.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from itertools import permutations
from typing import Literal

from app.modules.demo_planning import regions, visiting
from app.modules.demo_planning.knowledge import distance
from app.modules.demo_planning.schemas import ReferencePlace
from app.modules.demo_planning.smart_schemas import LocalLeg, TimedStop, TransportOption

Pace = Literal["slow", "balanced", "active"]
Mobility = Literal["car", "minibus"]

STOPS_PER_DAY: dict[str, int] = {"slow": 2, "balanced": 3, "active": 4}
MAX_TRIP_DAYS = 7
MAX_DAILY_GEODESIC_KM = 30
DEFAULT_DAY_START_MINUTE = 510  # 08:30
DEFAULT_DAY_END_MINUTE = 1080  # 18:00
ARRIVAL_BUFFER_MINUTES = 135  # leave the terminal, reach the stay, drop bags
DEPARTURE_BUFFER_MINUTES = 120  # reach the terminal before the return leg
HALF_DAY_MINUTES = 240
STOP_BUFFER_MINUTES = 15
TERMINAL_TRANSFER_MINUTES = 75
INTER_AREA_MINUTES = 90  # shortest allowance for changing area with luggage
# Straight-line distance becomes driving time through a detour factor and an average speed.
ROAD_ESTIMATE = {"plain": (1.5, 45.0), "mountain": (1.9, 30.0)}
MIN_TRANSFER_MINUTES = 20
MAX_TRANSFER_MINUTES = 90
CITY_SPEED_KMH = 25.0

VISIT_MINUTES_BY_TAXONOMY: dict[str, int] = {
    "museum": 75,
    "history_museum": 75,
    "historic_site": 60,
    "theme_park": 150,
    "amusement_park": 120,
    "zoo": 120,
    "park": 60,
    "viewpoint": 45,
    "beach": 90,
    "monument": 45,
    "attraction": 60,
    "osm_explicit_tag_policy_v1": 60,
}

# Local transport is charged per vehicle and per leg; a terminal or inter-area leg counts twice.
LEG_COST_VND: dict[str, int] = {"car": 120_000, "minibus": 180_000}
HALF_DAY_LEG_COST_VND: dict[str, int] = {"car": 85_000, "minibus": 130_000}
HALF_DAY_LOCAL_CAP_VND: dict[str, int] = {"car": 350_000, "minibus": 550_000}
SEATS: dict[str, int] = {"car": 4, "minibus": 8}
LONG_LEG_KINDS = frozenset({"arrival transfer", "departure transfer", "inter-area transfer"})

Point = tuple[float, float]


def visit_minutes(place: ReferencePlace) -> int:
    """Published stay length when the catalogue has one, otherwise the taxonomy estimate."""
    if place.suggested_visit_minutes is not None:
        return place.suggested_visit_minutes
    return VISIT_MINUTES_BY_TAXONOMY.get(place.taxonomy, 60)


def transfer_minutes(km: float) -> int:
    estimate = math.ceil(km / CITY_SPEED_KMH * 60 + 8)
    return max(MIN_TRANSFER_MINUTES, min(MAX_TRANSFER_MINUTES, estimate))


def km_between(point: Point, place: ReferencePlace) -> float:
    return _km(point, (place.latitude, place.longitude))


def _km(a: Point, b: Point) -> float:
    lat_a, lon_a, lat_b, lon_b = map(math.radians, (*a, *b))
    half = (
        math.sin((lat_b - lat_a) / 2) ** 2
        + math.cos(lat_a) * math.cos(lat_b) * math.sin((lon_b - lon_a) / 2) ** 2
    )
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(half)))


def area_change_minutes(origin: str, target: str, centres: dict[str, Point]) -> int:
    """Planning allowance for moving on to the next area, never a road or driving-time claim."""
    if origin == target:
        return 0
    start, end = centres.get(origin), centres.get(target)
    if start is None or end is None:
        return INTER_AREA_MINUTES
    mountain = any(a in regions.AREAS and regions.AREAS[a].mountain for a in (origin, target))
    detour, speed = ROAD_ESTIMATE["mountain" if mountain else "plain"]
    km = _km(start, end) * detour
    return max(INTER_AREA_MINUTES, math.ceil((km / speed * 60 + 10) / 5) * 5)


def day_length_km(places: Sequence[ReferencePlace]) -> float:
    return sum(distance(a, b) for a, b in zip(places, places[1:], strict=False))


def area_centres(places: Iterable[ReferencePlace], cluster: str) -> dict[str, Point]:
    """Median position of each area: the middle of town, not a distant waterfall."""
    grouped: dict[str, list[ReferencePlace]] = {}
    for place in places:
        if place.cluster == cluster:
            grouped.setdefault(place.area, []).append(place)
    centres: dict[str, Point] = {}
    for area, members in grouped.items():
        lats = sorted(p.latitude for p in members)
        lons = sorted(p.longitude for p in members)
        centres[area] = (lats[len(lats) // 2], lons[len(lons) // 2])
    return centres


def budget_tier_for(total_vnd: int) -> Literal["low", "balanced", "comfortable"]:
    """Spending tier of a stated budget for the whole group."""
    if total_vnd < 6_000_000:
        return "low"
    return "comfortable" if total_vnd >= 15_000_000 else "balanced"


def stops_per_day(pace: str) -> int:
    return STOPS_PER_DAY[pace]


def vehicles_for(travelers: int, mobility: str) -> int:
    return max(1, math.ceil(travelers / SEATS[mobility]))


def leg_cost_vnd(kind: str, *, travelers: int, mobility: str, half_day: bool = False) -> int:
    rate = (HALF_DAY_LEG_COST_VND if half_day else LEG_COST_VND)[mobility]
    return rate * vehicles_for(travelers, mobility) * (2 if kind in LONG_LEG_KINDS else 1)


def local_total_vnd(legs: Iterable[LocalLeg], *, mobility: str, half_day: bool = False) -> int:
    total = sum(leg.illustrative_cost_vnd for leg in legs)
    return min(total, HALF_DAY_LOCAL_CAP_VND[mobility]) if half_day else total


def typical_local_vnd(
    *, days: int, pace: str, travelers: int, mobility: str, intercity: bool, half_day: bool
) -> int:
    """Local estimate before any stop is chosen: the same legs and rates as a full itinerary."""
    stops = min(3, STOPS_PER_DAY[pace]) if half_day else STOPS_PER_DAY[pace] * days
    total = stops * leg_cost_vnd(
        "between activity references", travelers=travelers, mobility=mobility, half_day=half_day
    )
    if half_day:
        return min(total, HALF_DAY_LOCAL_CAP_VND[mobility])
    if intercity:
        total += 2 * leg_cost_vnd("arrival transfer", travelers=travelers, mobility=mobility)
    return total


@dataclass(frozen=True)
class DayWindow:
    """Minutes of one trip day that are free for visits. `high <= low` means none are."""

    day: int
    low: int
    high: int
    date: str | None = None  # without a date no opening hours can apply

    @property
    def open_minutes(self) -> int:
        return max(0, self.high - self.low)


def _minutes_from(start: date, stamp: str) -> int | None:
    """Minutes between the first trip midnight and a transport time, or None if it has no date."""
    try:
        moment = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return (moment.date() - start).days * 1440 + moment.hour * 60 + moment.minute


def day_windows(
    start_date: str,
    days: int,
    inbound: TransportOption | None,
    outbound: TransportOption | None,
    *,
    day_start: int = DEFAULT_DAY_START_MINUTE,
    day_end: int = DEFAULT_DAY_END_MINUTE,
    half_day: bool = False,
) -> list[DayWindow]:
    """Free time of each day once the real arrival and departure of the trip are respected.

    An arrival that reaches into a later day (an overnight coach) closes the earlier days too.
    A `local` journey has no terminal to reach, so it keeps the whole day.
    """
    start = date.fromisoformat(start_date)
    arrival = _minutes_from(start, inbound.arrival) if inbound and inbound.mode != "local" else None
    departure = (
        _minutes_from(start, outbound.departure) if outbound and outbound.mode != "local" else None
    )
    windows: list[DayWindow] = []
    for day in range(1, days + 1):
        offset = (day - 1) * 1440
        low, high = day_start, day_end
        if arrival is not None:
            low = max(low, arrival + ARRIVAL_BUFFER_MINUTES - offset)
        if departure is not None:
            high = min(high, departure - DEPARTURE_BUFFER_MINUTES - offset)
        if half_day:
            high = min(high, low + HALF_DAY_MINUTES)
        # A day spent travelling becomes an empty window, never a time past midnight.
        low = min(max(low, 0), day_end)
        windows.append(
            DayWindow(
                day=day,
                low=low,
                high=max(low, high),
                date=(start + timedelta(days=day - 1)).isoformat(),
            )
        )
    return windows


@dataclass(frozen=True)
class TimedDay:
    stops: list[TimedStop]
    transfers: list[int]


# "ignore": time of day only; "prefer": wait for the doors to open when that helps;
# "require": refuse a day on which a sight with known hours could not be visited.
HoursRule = Literal["ignore", "prefer", "require"]


def time_day(
    places: Sequence[ReferencePlace],
    window: DayWindow,
    centre: Point | None,
    *,
    inter_area: int = 0,
    visits: dict[str, int] | None = None,
    hours: HoursRule = "ignore",
    exempt: frozenset[str] = frozenset(),
) -> TimedDay | None:
    """Give every stop of one day its hours, or None when the day cannot hold them all.

    `inter_area` is the time spent coming from another area first. `exempt` sights are timed
    without their opening hours.
    """
    cursor = window.low + inter_area
    stops: list[TimedStop] = []
    transfers: list[int] = []
    previous: ReferencePlace | None = None
    for place in places:
        if previous is None:
            travel = transfer_minutes(km_between(centre, place) if centre else 0.0)
        else:
            travel = transfer_minutes(distance(previous, place))
            cursor += STOP_BUFFER_MINUTES
        cursor += travel
        stay = (visits or {}).get(place.id) or visit_minutes(place)
        if hours != "ignore" and place.id not in exempt:
            begin = visiting.opening_start(place.id, window.date, cursor, stay)
            if begin is None and hours == "require":
                return None
            cursor = cursor if begin is None else begin
        if cursor + stay > window.high:
            return None
        stops.append(
            TimedStop(reference_id=place.id, start_minute=cursor, end_minute=cursor + stay)
        )
        transfers.append(travel)
        cursor += stay
        previous = place
    return TimedDay(stops=stops, transfers=transfers)


def time_day_by_hours(
    places: Sequence[ReferencePlace],
    window: DayWindow,
    centre: Point | None,
    *,
    inter_area: int = 0,
) -> TimedDay | None:
    """Hours of a settled day: wait for doors to open if the day allows it, else keep it going."""
    return time_day(places, window, centre, inter_area=inter_area, hours="prefer") or time_day(
        places, window, centre, inter_area=inter_area
    )


def outside_hours(stops: Iterable[TimedStop], window: DayWindow) -> list[str]:
    """Sights whose planned visit does not match the hours ADORA knows."""
    return [
        stop.reference_id
        for stop in stops
        if visiting.opening_start(
            stop.reference_id,
            window.date,
            stop.start_minute,
            stop.end_minute - stop.start_minute,
        )
        != stop.start_minute
    ]


def minutes_needed(places: Sequence[ReferencePlace], centres: dict[str, Point]) -> int:
    """Visits, transfers and pauses of these stops when done back to back."""
    total = 0
    previous: ReferencePlace | None = None
    for place in places:
        if previous is None:
            centre = centres.get(place.area)
            total += transfer_minutes(km_between(centre, place) if centre else 0.0)
        else:
            total += transfer_minutes(distance(previous, place)) + STOP_BUFFER_MINUTES
        total += visit_minutes(place)
        previous = place
    return total


@dataclass
class Allocation:
    """Stops per day. `unplaced` is never dropped silently: callers report it as a conflict."""

    buckets: list[list[ReferencePlace]]
    areas: list[str]
    unplaced: list[ReferencePlace] = field(default_factory=list)

    @property
    def feasible(self) -> bool:
        return not self.unplaced


def bucket_areas(buckets: Sequence[Sequence[ReferencePlace]], fallback: str) -> list[str]:
    """Area of each day; an open day stays in the area of the day before it."""
    current = next((bucket[0].area for bucket in buckets if bucket), fallback)
    areas = []
    for bucket in buckets:
        if bucket:
            current = bucket[0].area
        areas.append(current)
    return areas


def check_buckets(
    buckets: Sequence[Sequence[ReferencePlace]],
    windows: Sequence[DayWindow],
    per_day: int,
    centres: dict[str, Point],
) -> bool:
    """True when this exact day-by-day plan respects every rule."""
    if len(buckets) != len(windows) or not windows:
        return False
    areas = bucket_areas(buckets, "")
    for index, bucket in enumerate(buckets):
        if not bucket:
            continue
        if (
            len(bucket) > per_day
            or len({p.area for p in bucket}) != 1
            or day_length_km(bucket) > MAX_DAILY_GEODESIC_KM
            or time_day(
                bucket,
                windows[index],
                centres.get(areas[index]),
                inter_area=(
                    area_change_minutes(areas[index - 1], areas[index], centres) if index else 0
                ),
            )
            is None
        ):
            return False
    return True


def nearest_first(places: Sequence[ReferencePlace]) -> list[ReferencePlace]:
    """Keep the first choice first, then always walk to the closest remaining stop."""
    remaining = list(places)
    ordered = remaining[:1]
    remaining = remaining[1:]
    while remaining:
        last = ordered[-1]
        index = min(range(len(remaining)), key=lambda i: distance(last, remaining[i]))
        ordered.append(remaining.pop(index))
    return ordered


def _fill(
    queue: Sequence[ReferencePlace],
    windows: Sequence[DayWindow],
    cap: int,
    centre: Point | None,
    inter_area_first: int,
    hours: HoursRule,
    exempt: frozenset[str],
) -> tuple[list[list[ReferencePlace]], list[ReferencePlace]]:
    def arranged(
        stops: list[ReferencePlace], window: DayWindow, inter_area: int
    ) -> list[ReferencePlace] | None:
        """An order in which the day holds these stops; opening hours may ask for another one."""
        orders = [nearest_first(stops)]
        if hours != "ignore" and any(
            visiting.openings(p.id, window.date) is not None for p in stops
        ):
            spans = {p.id: visiting.openings(p.id, window.date) or [(0, 1440, 1440)] for p in stops}
            orders.append(sorted(orders[0], key=lambda p: spans[p.id][-1][1]))
            orders.append(sorted(orders[0], key=lambda p: spans[p.id][0][0]))
        best: tuple[int, list[ReferencePlace]] | None = None
        for order in orders:
            if day_length_km(order) > MAX_DAILY_GEODESIC_KM:
                continue
            day = time_day(order, window, centre, inter_area=inter_area, hours=hours, exempt=exempt)
            if day is not None and (best is None or day.stops[-1].end_minute < best[0]):
                best = (day.stops[-1].end_minute, order)
        return best[1] if best else None

    buckets: list[list[ReferencePlace]] = [[] for _ in windows]
    unplaced: list[ReferencePlace] = []
    for place in queue:
        for index, window in enumerate(windows):
            bucket = buckets[index]
            if len(bucket) >= cap:
                continue
            candidate = arranged([*bucket, place], window, 0 if index else inter_area_first)
            if candidate is not None:
                buckets[index] = candidate
                break
        else:
            unplaced.append(place)
    return buckets, unplaced


def _runs(days: int, parts: int) -> Iterator[tuple[int, ...]]:
    """Every way to split the days into that many consecutive runs; a run may be empty."""
    if parts == 1:
        yield (days,)
        return
    for first in range(days, -1, -1):
        for rest in _runs(days - first, parts - 1):
            yield (first, *rest)


def allocate(
    places: Sequence[ReferencePlace],
    windows: Sequence[DayWindow],
    per_day: int,
    centres: dict[str, Point],
    *,
    hours: HoursRule = "ignore",
    exempt: frozenset[str] = frozenset(),
) -> Allocation:
    """Spread the chosen stops over the trip: one area per day, inside the free time of the day.

    Returns the plan that places the most stops; with a tie, the most evenly spread one.
    """
    by_area: dict[str, list[ReferencePlace]] = {}
    for place in places:
        by_area.setdefault(place.area, []).append(place)
    areas = sorted(by_area)
    day_count = len(windows)
    if not areas:
        return Allocation(buckets=[[] for _ in windows], areas=["" for _ in windows])

    # Every way to give each area a run of consecutive days, in both directions.
    plans: list[list[tuple[str, int]]] = []
    if len(areas) == 1:
        plans.append([(areas[0], day_count)])
    elif len(areas) > 2:
        plans.extend(
            list(zip(order, runs, strict=True))
            for order in permutations(areas)
            for runs in _runs(day_count, len(areas))
        )
    else:
        first, second = areas[0], areas[1]
        share = round(
            day_count * len(by_area[first]) / (len(by_area[first]) + len(by_area[second]))
        )
        for days_first in sorted(range(day_count + 1), key=lambda n: (abs(n - share), n)):
            plans.append([(first, days_first), (second, day_count - days_first)])
            plans.append([(second, day_count - days_first), (first, days_first)])

    best: tuple[tuple[int, int], Allocation] | None = None
    tried: dict[
        tuple[str, int, int, int], tuple[list[list[ReferencePlace]], list[ReferencePlace]]
    ] = {}
    for plan in plans:
        buckets: list[list[ReferencePlace]] = []
        day_areas: list[str] = []
        unplaced: list[ReferencePlace] = []
        position = 0
        came_from = ""
        for area, run in plan:
            chosen = by_area[area]
            if run == 0:
                unplaced.extend(chosen)
                continue
            slots = windows[position : position + run]
            centre = centres.get(area)
            change = area_change_minutes(came_from, area, centres) if came_from else 0
            case = (area, position, run, change)
            if case not in tried:
                orders = [
                    nearest_first(chosen),
                    sorted(chosen, key=lambda p: -visit_minutes(p)),
                    nearest_first(list(reversed(chosen))),
                ]
                fewest = min(per_day, max(1, math.ceil(len(chosen) / run)))
                tried[case] = min(
                    (
                        _fill(order, slots, cap, centre, change, hours, exempt)
                        for cap in range(fewest, per_day + 1)
                        for order in orders
                    ),
                    key=lambda option: len(option[1]),
                )
            area_buckets, area_unplaced = tried[case]
            came_from = area
            buckets.extend(area_buckets)
            day_areas.extend([area] * run)
            unplaced.extend(area_unplaced)
            position += run
        candidate = Allocation(buckets=buckets, areas=day_areas, unplaced=unplaced)
        score = (len(unplaced), max((len(b) for b in buckets), default=0))
        if best is None or score < best[0]:
            best = (score, candidate)
    assert best is not None
    return best[1]


def allocate_by_hours(
    places: Sequence[ReferencePlace],
    windows: Sequence[DayWindow],
    per_day: int,
    centres: dict[str, Point],
) -> Allocation:
    """`allocate`, on days and at times the sights are open whenever that is possible.

    A sight that cannot be matched with its opening hours stays in the plan; the caller warns
    about it. Opening hours never make a trip "too full".
    """
    exempt: frozenset[str] = frozenset()
    if any(visiting.openings(p.id, w.date) is not None for p in places for w in windows):
        for _ in range(3):
            found = allocate(places, windows, per_day, centres, hours="require", exempt=exempt)
            if found.feasible:
                return found
            stuck = {p.id for p in found.unplaced} - exempt
            if not stuck:
                break
            exempt |= stuck
    return allocate(places, windows, per_day, centres)


Adjustment = dict[str, object]


def smallest_adjustments(
    places: Sequence[ReferencePlace],
    *,
    days: int,
    pace: str,
    centres: dict[str, Point],
    windows_for: Callable[[int], list[DayWindow]],
    allow_pace_change: bool = True,
    max_days: int = MAX_TRIP_DAYS,
) -> list[Adjustment]:
    """Smallest changes that really make the plan fit, each one checked by the same rules."""
    options: list[Adjustment] = []
    per_day = STOPS_PER_DAY[pace]
    for longer in range(days + 1, max_days + 1):
        if allocate(places, windows_for(longer), per_day, centres).feasible:
            options.append({"action": "extend_days", "suggested_days": longer})
            break
    if allow_pace_change:
        faster = [p for p in ("balanced", "active") if STOPS_PER_DAY[p] > per_day]
        for candidate in faster:
            if allocate(places, windows_for(days), STOPS_PER_DAY[candidate], centres).feasible:
                options.append({"action": "switch_pace_active", "suggested_pace": candidate})
                break
    kept = allocate(places, windows_for(days), per_day, centres)
    keep_ids = [p.id for p in places if p.id not in {u.id for u in kept.unplaced}]
    if keep_ids and len(keep_ids) < len(places):
        options.append(
            {
                "action": "trim_selection",
                "keep_count": len(keep_ids),
                "keep_activity_ids": keep_ids,
                "remove_activity_ids": [p.id for p in kept.unplaced],
            }
        )
    return options


def build_legs(
    buckets: Sequence[Sequence[ReferencePlace]],
    areas: Sequence[str],
    timed: Sequence[TimedDay],
    *,
    anchor_id: str,
    inbound: TransportOption | None,
    outbound: TransportOption | None,
    travelers: int,
    mobility: Mobility,
    half_day: bool = False,
    centres: dict[str, Point] | None = None,
) -> list[LocalLeg]:
    """Every local ride of the trip, priced by the one local cost table."""

    def leg(day: int, kind: str, origin: str, target: str, minutes: int) -> LocalLeg:
        return LocalLeg(
            day=day,
            kind=kind,
            from_reference=origin,
            to_reference=target,
            estimated_minutes=minutes,
            illustrative_cost_vnd=leg_cost_vnd(
                kind, travelers=travelers, mobility=mobility, half_day=half_day
            ),
        )

    legs: list[LocalLeg] = []
    for index, bucket in enumerate(buckets):
        day = index + 1
        if index and areas[index - 1] != areas[index]:
            legs.append(
                leg(
                    day,
                    "inter-area transfer",
                    areas[index - 1],
                    areas[index],
                    area_change_minutes(areas[index - 1], areas[index], centres or {}),
                )
            )
        for position, place in enumerate(bucket):
            legs.append(
                leg(
                    day,
                    "between activity references" if position else "accommodation-area to activity",
                    bucket[position - 1].id if position else anchor_id,
                    place.id,
                    timed[index].transfers[position],
                )
            )
    if inbound and inbound.mode != "local":
        legs.append(
            leg(
                1, "arrival transfer", inbound.destination_hub, anchor_id, TERMINAL_TRANSFER_MINUTES
            )
        )
    if outbound and outbound.mode != "local":
        legs.append(
            leg(
                len(buckets),
                "departure transfer",
                anchor_id,
                outbound.origin_hub,
                TERMINAL_TRANSFER_MINUTES,
            )
        )
    return legs
