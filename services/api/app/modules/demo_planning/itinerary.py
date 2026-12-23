"""Plan, price and sign an itinerary for stops the traveler already chose.

Used by the Survey composer, the assistant and Workspace edits, so a confirmed stop is only ever
re-timed or re-priced. When the stops cannot fit, `ItineraryConflict` says why and carries the
smallest change that does fit; nothing is dropped or lengthened on the traveler's behalf.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Literal, cast
from zoneinfo import ZoneInfo

from app.modules.demo_planning import regions, scheduling, visiting
from app.modules.demo_planning.journeys import receipt
from app.modules.demo_planning.knowledge import Knowledge, distance
from app.modules.demo_planning.schemas import (
    ReferenceDay,
    ReferencePlace,
    ReferenceRequest,
    ReferenceResult,
    ReferenceVisit,
)
from app.modules.demo_planning.smart import CLUSTER_HUB, artifact, discovery, transport_options
from app.modules.demo_planning.smart_schemas import (
    AccommodationArea,
    Composition,
    HubReference,
    ScheduleDay,
    SmartRequest,
    TransportOption,
)

ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
HUB_ICAO = {"HAN": "VVNB", "SGN": "VVTS", "DAD": "VVDN", "DLI": "VVDL"}
CITY_VI = {"SGN": "TP. Hồ Chí Minh", "HAN": "Hà Nội", "DAD": "Đà Nẵng", "DLI": "Đà Lạt"}
CLUSTER_VI = regions.CLUSTER_LABELS
MODE_VI = {"flight": "máy bay", "coach": "xe khách", "local": "di chuyển tại chỗ"}


# --- Connections ----------------------------------------------------------------------------


def local_connection(hub: str, start_date: str) -> TransportOption:
    """The traveler already lives at the destination: no fare and no terminal."""
    moment = datetime.combine(date.fromisoformat(start_date), datetime.min.time(), ZONE)
    stamp = (moment + timedelta(hours=8)).isoformat()
    return TransportOption(
        id=f"local-{hub}",
        mode="local",
        carrier="Di chuyển nội vùng (cùng thành phố xuất phát)",
        origin_hub=f"ourairports:{HUB_ICAO[hub]}",
        destination_hub=f"ourairports:{HUB_ICAO[hub]}",
        departure=stamp,
        arrival=stamp,
        estimated_minutes=0,
        estimated_door_to_door_minutes=20,
        illustrative_fare_vnd=0,
        version="demo05-transport-v1",
        explanation="Xuất phát cùng địa phương; không phát sinh vé vận chuyển liên tỉnh.",
    )


def modeled_options(
    request: SmartRequest, cluster: str, *, trip_days: int, reverse: bool = False
) -> list[TransportOption]:
    hub = CLUSTER_HUB[cluster]
    if hub is not None and request.origin == hub:
        return [local_connection(hub, request.start_date)]
    return transport_options(request, hub, reverse, trip_days=trip_days)


def choose_connection(
    options: Sequence[TransportOption],
    *,
    transport_id: str | None = None,
    preferred_mode: str | None = None,
    avoid_flight: bool = False,
    budget: str | None = None,
) -> TransportOption | None:
    """The option that matches what the traveler asked for, or None. Never another mode instead."""
    if avoid_flight and preferred_mode == "local":  # planes and coaches both refused
        pool = [o for o in options if o.mode == "local"]
    else:
        pool = [o for o in options if not (avoid_flight and o.mode == "flight")]
    exact = next((o for o in pool if o.id == transport_id), None) if transport_id else None
    if exact is not None:
        return exact
    if preferred_mode and not any(o.mode == "local" for o in pool):
        pool = [o for o in pool if o.mode == preferred_mode]
    if budget == "low":
        pool.sort(key=lambda o: (o.illustrative_fare_vnd, o.estimated_door_to_door_minutes))
    return pool[0] if pool else None


def return_connection(
    inbound: TransportOption | None,
    options: Sequence[TransportOption],
    *,
    start_date: str,
    trip_days: int,
) -> TransportOption | None:
    """Return leg in the same mode; a published one-way template is mirrored as a simulation."""
    if inbound is None:
        return None
    match = next((o for o in options if o.mode == inbound.mode), None)
    if match is not None:
        return match
    leaves = datetime.combine(
        date.fromisoformat(start_date) + timedelta(days=trip_days - 1), datetime.min.time(), ZONE
    ) + timedelta(hours=18)
    return inbound.model_copy(
        update={
            "id": f"{inbound.id}:return"[:80],
            "origin_hub": inbound.destination_hub,
            "destination_hub": inbound.origin_hub,
            "departure": leaves.isoformat(),
            "arrival": (leaves + timedelta(minutes=inbound.estimated_minutes)).isoformat(),
            "explanation": "Chiều về mô phỏng theo cùng phương án chiều đi; chưa xác nhận chỗ.",
        }
    )


def transport_gap_note(
    origin: str,
    cluster: str,
    options: Sequence[TransportOption],
    *,
    preferred_mode: str | None = None,
    avoid_flight: bool = False,
) -> str:
    """Say openly that no connection was chosen, and which ones exist."""
    route = f"từ {CITY_VI[origin]} đến {CLUSTER_VI[cluster]}"
    tail = "Lịch tham quan bên dưới chưa tính chặng này; bạn cần tự sắp xếp giờ đến và giờ về."
    modes = sorted({MODE_VI[o.mode] for o in options})
    if not modes:
        return f"ADORA chưa có tuyến di chuyển {route}. {tail}"
    if avoid_flight and preferred_mode == "local":
        wanted = "phương án nào ngoài máy bay và xe khách"
    elif preferred_mode:
        wanted = f"tuyến {MODE_VI[preferred_mode]}"
    else:
        wanted = "tuyến không đi máy bay"
    return f"ADORA chưa có {wanted} {route}; hiện chỉ có {' và '.join(modes)}. {tail}"


# --- Fitting the chosen stops ---------------------------------------------------------------


@dataclass
class ConflictReport:
    codes: list[str]
    message_vi: str
    needed_minutes: int
    available_minutes: int
    max_stops: int
    overflow_ids: list[str]
    alternatives: list[dict[str, Any]]


class ItineraryConflict(ValueError):
    def __init__(self, report: ConflictReport) -> None:
        super().__init__(report.codes[0])
        self.report = report


@dataclass
class StopPlan:
    days: int
    half_day: bool
    per_day: int
    inbound: TransportOption | None
    outbound: TransportOption | None
    windows: list[scheduling.DayWindow]
    buckets: list[list[ReferencePlace]]
    areas: list[str]
    timed: list[scheduling.TimedDay] = field(default_factory=list)

    @property
    def stops(self) -> list[ReferencePlace]:
        return [place for bucket in self.buckets for place in bucket]


def _shifted(option: TransportOption | None, days: int) -> TransportOption | None:
    if option is None or option.mode == "local" or days == 0:
        return option
    try:
        leaves = datetime.fromisoformat(option.departure) + timedelta(days=days)
    except ValueError:
        return option
    return option.model_copy(update={"departure": leaves.isoformat()})


def adjustment_label(option: dict[str, Any], *, total: int) -> str:
    if option["action"] == "extend_days":
        return f"Tăng lên {option['suggested_days']} ngày để giữ đủ {total} điểm đã chọn"
    if option["action"] == "switch_pace_active":
        pace = {"balanced": "cân bằng", "active": "năng động"}[str(option["suggested_pace"])]
        cap = scheduling.STOPS_PER_DAY[str(option["suggested_pace"])]
        return f"Chuyển sang nhịp {pace} (tối đa {cap} điểm mỗi ngày)"
    return f"Bỏ bớt {total - int(option['keep_count'])} điểm, giữ {option['keep_count']} điểm"


def _clock(stamp: str) -> str:
    moment = datetime.fromisoformat(stamp).astimezone(ZONE)
    return f"{moment:%H:%M} ngày {moment:%d/%m}"


def _kept_buckets(
    current: Sequence[Sequence[ReferencePlace]],
    added: Sequence[ReferencePlace],
    windows: Sequence[scheduling.DayWindow],
    per_day: int,
    centres: dict[str, scheduling.Point],
) -> list[list[ReferencePlace]] | None:
    """The current plan plus the added stops, or None when that breaks any rule."""
    buckets = [list(bucket) for bucket in current]
    if not scheduling.check_buckets(buckets, windows, per_day, centres):
        return None
    for place in added:
        # The emptiest day first, after the days on which the sight is known to be closed.
        closed = [visiting.openings(place.id, window.date) == [] for window in windows]
        for index in sorted(range(len(buckets)), key=lambda i: (closed[i], len(buckets[i]), i)):
            trial = [[*b, place] if i == index else b for i, b in enumerate(buckets)]
            if scheduling.check_buckets(trial, windows, per_day, centres):
                buckets = trial
                break
        else:
            return None
    return buckets


def _misses_hours(
    buckets: Sequence[Sequence[ReferencePlace]],
    windows: Sequence[scheduling.DayWindow],
    centres: dict[str, scheduling.Point],
) -> bool:
    for bucket, window in zip(buckets, windows, strict=True):
        if bucket:
            day = scheduling.time_day_by_hours(bucket, window, centres.get(bucket[0].area))
            if day is not None and scheduling.outside_hours(day.stops, window):
                return True
    return False


def plan_stops(
    knowledge: Knowledge,
    *,
    cluster: str,
    places: Sequence[ReferencePlace],
    request: SmartRequest,
    days: int,
    inbound: TransportOption | None,
    outbound: TransportOption | None,
    half_day: bool = False,
    max_per_day: int | None = None,
    keep_buckets: Sequence[Sequence[ReferencePlace]] | None = None,
    added: Sequence[ReferencePlace] = (),
    dates_moved: bool = False,
) -> StopPlan:
    """Place every chosen stop, keeping the current day-by-day plan whenever it still works.

    `places` is the whole selection. `added` names the ones that are not in `keep_buckets` yet;
    each goes to the emptiest day that can hold it before anything else is moved. `dates_moved`
    lets the days be rearranged when the new dates meet closed doors and another order does not.
    """
    per_day = scheduling.stops_per_day(request.pace)
    if half_day:
        per_day = min(3, per_day)
    if max_per_day is not None:
        per_day = min(per_day, max_per_day)
    centres = scheduling.area_centres(knowledge.places.values(), cluster)

    def windows_for(trip_days: int) -> list[scheduling.DayWindow]:
        return scheduling.day_windows(
            request.start_date,
            trip_days,
            inbound,
            _shifted(outbound, trip_days - days),
            day_start=request.day_start_minute,
            day_end=request.day_end_minute,
            half_day=half_day and trip_days == days,
        )

    windows = windows_for(days)
    kept = (
        _kept_buckets(keep_buckets, added, windows, per_day, centres)
        if keep_buckets is not None
        else None
    )
    if kept is not None and dates_moved and _misses_hours(kept, windows, centres):
        moved = scheduling.allocate(places, windows, per_day, centres, hours="require")
        kept = moved.buckets if moved.feasible else kept
    if kept is not None:
        buckets = kept
        areas = scheduling.bucket_areas(buckets, places[0].area if places else cluster)
    else:
        allocation = scheduling.allocate_by_hours(places, windows, per_day, centres)
        if not allocation.feasible:
            raise ItineraryConflict(
                _conflict(
                    places,
                    allocation,
                    centres=centres,
                    windows_for=windows_for,
                    request=request,
                    days=days,
                    per_day=per_day,
                    half_day=half_day,
                    inbound=inbound,
                    outbound=outbound,
                    max_per_day=max_per_day,
                )
            )
        buckets = allocation.buckets
        areas = scheduling.bucket_areas(buckets, allocation.areas[0] or cluster)
    timed = []
    for index, bucket in enumerate(buckets):
        day = scheduling.time_day_by_hours(
            bucket,
            windows[index],
            centres.get(areas[index]),
            inter_area=(
                scheduling.area_change_minutes(areas[index - 1], areas[index], centres)
                if bucket and index > 0
                else 0
            ),
        )
        assert day is not None  # both branches above only return plans that fit
        timed.append(day)
    return StopPlan(
        days=days,
        half_day=half_day,
        per_day=per_day,
        inbound=inbound,
        outbound=outbound,
        windows=windows,
        buckets=buckets,
        areas=areas,
        timed=timed,
    )


def _conflict(
    places: Sequence[ReferencePlace],
    allocation: scheduling.Allocation,
    *,
    centres: dict[str, scheduling.Point],
    windows_for: Any,
    request: SmartRequest,
    days: int,
    per_day: int,
    half_day: bool,
    inbound: TransportOption | None,
    outbound: TransportOption | None,
    max_per_day: int | None,
) -> ConflictReport:
    windows = windows_for(days)
    available = sum(w.open_minutes for w in windows)
    needed = scheduling.minutes_needed(scheduling.nearest_first(places), centres)
    max_stops = per_day * sum(1 for w in windows if w.open_minutes > 0)
    area_count = len({p.area for p in places})
    codes: list[str] = []
    if half_day:
        codes.append("half_day_time_budget_exceeded")
    elif area_count > 1 and days < 2:
        codes.append("combined_area_requires_two_days")
    elif len(places) > per_day * days:
        codes.append("duration_capacity_exceeded")
    else:
        relaxed = scheduling.day_windows(
            request.start_date,
            days,
            None,
            None,
            day_start=request.day_start_minute,
            day_end=request.day_end_minute,
        )
        codes.append(
            "arrival_window_exceeded"
            if scheduling.allocate(places, relaxed, per_day, centres).feasible
            else "duration_capacity_exceeded"
        )

    alternatives = cast(
        list[dict[str, Any]],
        scheduling.smallest_adjustments(
            places,
            days=days,
            pace=request.pace,
            centres=centres,
            windows_for=windows_for,
            allow_pace_change=max_per_day is None and not half_day,
        ),
    )
    for option in alternatives:
        option["label_vi"] = adjustment_label(option, total=len(places))

    reason = (
        "các điểm nằm ở những khu vực cần đi vào các ngày khác nhau"
        if codes[0] == "combined_area_requires_two_days"
        else f"cần khoảng {needed} phút gồm tham quan, di chuyển và nghỉ, trong khi lịch hiện "
        f"tại còn khoảng {available} phút cho tối đa {max_stops} điểm"
    )
    if len(places) > max_stops and codes[0] != "combined_area_requires_two_days":
        reason = f"nhịp đi và giờ di chuyển hiện tại chỉ đủ cho tối đa {max_stops} điểm"
    elif not half_day and needed <= available:
        reason = "thời lượng tham quan hoặc khoảng cách giữa các điểm không xếp vừa từng ngày"
    travel = ""
    if inbound is not None and inbound.mode != "local":
        travel = f" Bạn đến nơi lúc {_clock(inbound.arrival)}"
        travel += f" và rời đi lúc {_clock(outbound.departure)}." if outbound else "."
    advice = (
        f" Cách chỉnh nhỏ nhất: {str(alternatives[0]['label_vi'])[0].lower()}"
        f"{str(alternatives[0]['label_vi'])[1:]}."
        if alternatives
        else " Hãy bỏ bớt điểm hoặc chọn phương tiện khác."
    )
    return ConflictReport(
        codes=codes,
        message_vi=(
            f"{len(places)} điểm đã chọn chưa vừa lịch: {reason}.{travel} "
            f"ADORA giữ nguyên lựa chọn của bạn.{advice}"
        ),
        needed_minutes=needed,
        available_minutes=available,
        max_stops=max_stops,
        overflow_ids=[p.id for p in allocation.unplaced],
        alternatives=alternatives,
    )


# --- Signed result --------------------------------------------------------------------------


@dataclass
class CostSummary:
    """Simulated transport only. Entry tickets are real prices and stay in `composition.tickets`."""

    intercity_vnd: int
    local_vnd: int

    @property
    def total_vnd(self) -> int:
        return self.intercity_vnd + self.local_vnd


def cost_summary(composition: Composition, *, half_day: bool = False) -> CostSummary:
    request = composition.request
    return CostSummary(
        intercity_vnd=sum(
            leg.illustrative_fare_vnd for leg in (composition.inbound, composition.outbound) if leg
        )
        * request.travelers,
        local_vnd=scheduling.local_total_vnd(
            composition.local_legs, mobility=request.mobility, half_day=half_day
        ),
    )


def build_result(
    knowledge: Knowledge,
    *,
    cluster: str,
    plan: StopPlan,
    request: SmartRequest,
    options: Sequence[TransportOption],
    accommodation: AccommodationArea,
    warnings: Sequence[str],
) -> ReferenceResult:
    """Turn a fitted plan into the signed reference result every other ADORA screen reads."""
    start = date.fromisoformat(request.start_date)
    stops = plan.stops
    legs = scheduling.build_legs(
        plan.buckets,
        plan.areas,
        plan.timed,
        anchor_id=accommodation.anchor_source_id,
        inbound=plan.inbound,
        outbound=plan.outbound,
        travelers=request.travelers,
        mobility=request.mobility,
        half_day=plan.half_day,
        centres=scheduling.area_centres(knowledge.places.values(), cluster),
    )
    hubs, _ = artifact("hubs.json")
    _, transport_hash = artifact("transport.json")
    catalog = discovery(knowledge)
    hub_ids = {hub for option in options for hub in (option.origin_hub, option.destination_hub)}
    status: Literal["complete", "partial"] = (
        "complete" if plan.inbound is not None and plan.outbound is not None else "partial"
    )
    composition = Composition(
        hubs=[HubReference.model_validate(h) for h in hubs["hubs"] if h["id"] in hub_ids],
        request=request,
        discovery_version=catalog["version"],
        discovery_sha256=catalog["sha256"],
        transport_version="demo05-transport-v1",
        transport_sha256=transport_hash,
        status=status,
        inbound=plan.inbound,
        outbound=plan.outbound,
        options=list(options),
        days=[
            ScheduleDay(
                day=index + 1,
                date=(start + timedelta(days=index)).isoformat(),
                area=plan.areas[index],
                free_from_minute=plan.windows[index].low,
                free_until_minute=plan.windows[index].high,
                rest_minutes=scheduling.STOP_BUFFER_MINUTES * max(0, len(bucket) - 1),
                visits=plan.timed[index].stops,
            )
            for index, bucket in enumerate(plan.buckets)
        ],
        local_legs=legs,
        accommodation=accommodation,
        estimated_transport_subtotal_vnd=0,
        warnings=list(warnings),
    )
    composition.estimated_transport_subtotal_vnd = cost_summary(
        composition, half_day=plan.half_day
    ).total_vnd
    result = ReferenceResult(
        status=status,
        # The stops are the traveler's own choice, so no interest or 15 km filter applies to them.
        request=ReferenceRequest(
            cluster=cast(Any, cluster),
            days=plan.days,
            interests=["culture", "nature", "discovery"],
            pace=request.pace,
            travelers=request.travelers,
            max_daily_geodesic_km=scheduling.MAX_DAILY_GEODESIC_KM,
        ),
        batch=knowledge.batch,
        manifest_sha256=knowledge.manifest_sha256,
        considered=len(stops),
        eligible=len(stops),
        rejection_counts={},
        days=[
            ReferenceDay(
                day=index + 1,
                area=plan.areas[index],
                visits=[
                    ReferenceVisit(
                        place=place,
                        estimated_visit_minutes=scheduling.visit_minutes(place),
                        geodesic_from_previous_km=(
                            round(distance(bucket[position - 1], place), 3) if position else None
                        ),
                    )
                    for position, place in enumerate(bucket)
                ],
            )
            for index, bucket in enumerate(plan.buckets)
        ],
        warnings=list(warnings),
        composition=composition,
    )
    composition.tickets = visiting.tickets_for(result)
    result.generation_receipt = receipt(result)
    return result
