"""Destination-scoped illustrative VND arithmetic, independent of persistence and AI."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Tier = Literal["lean", "balanced", "curated"]
Money = int
MAX_VND = 10**15
DISCLAIMER = "Chi phí ước tính minh họa — không phải báo giá trực tiếp."


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class PricingProfile(Contract):
    destination_id: UUID
    tier: Tier
    version: int = Field(ge=1)
    provenance: str = Field(min_length=1, max_length=500)
    nightly_room_vnd: int | None = Field(default=None, ge=0, le=MAX_VND)
    daily_vehicle_vnd: int | None = Field(default=None, ge=0, le=MAX_VND)
    daily_food_per_person_vnd: int | None = Field(default=None, ge=0, le=MAX_VND)
    daily_activity_per_person_vnd: int | None = Field(default=None, ge=0, le=MAX_VND)
    room_capacity: int = Field(default=2, ge=1, le=12)
    vehicle_capacity: int = Field(default=4, ge=1, le=12)
    buffer_bps: int = Field(default=800, ge=0, le=10000)


class PriceRequest(Contract):
    destination_id: UUID
    travelers: int = Field(ge=1, le=12)
    days: int = Field(ge=1, le=7)
    tier: Tier
    # Explicitly supplied attraction costs override the daily activity assumption.
    activity_costs_per_person: tuple[int | None, ...] | None = None


class CostItem(Contract):
    category: Literal["accommodation", "transport", "food", "activities", "buffer"]
    amount_vnd: int | None = Field(ge=0, le=MAX_VND)
    assumption: str


class PriceResult(Contract):
    destination_id: UUID
    travelers: int
    days: int
    tier: Tier
    profile_version: int
    items: tuple[CostItem, ...]
    known_subtotal_vnd: int
    total_vnd: int | None
    per_person_vnd: int | None
    complete: bool
    provenance: str
    disclaimer: str = DISCLAIMER


def ceil_div(value: int, divisor: int) -> int:
    return (value + divisor - 1) // divisor


def price(request: PriceRequest, profile: PricingProfile) -> PriceResult:
    if request.destination_id != profile.destination_id or request.tier != profile.tier:
        raise ValueError("Destination/tier does not match pricing profile")
    nights = request.days - 1  # A one-day visit has zero nights, unlike the UI prototype.
    rooms = ceil_div(request.travelers, profile.room_capacity)
    vehicles = ceil_div(request.travelers, profile.vehicle_capacity)

    def multiply(rate: int | None, quantity: int) -> int | None:
        if quantity == 0:
            return 0
        if rate is None:
            return None
        result = rate * quantity
        if result > MAX_VND:
            raise ValueError("Cost exceeds supported VND bound")
        return result

    activities = multiply(profile.daily_activity_per_person_vnd, request.days * request.travelers)
    if request.activity_costs_per_person is not None:
        for amount in request.activity_costs_per_person:
            if amount is not None and (type(amount) is not int or not 0 <= amount <= MAX_VND):
                raise ValueError("Invalid activity cost")
        activities = (
            None
            if None in request.activity_costs_per_person
            else multiply(
                sum(x for x in request.activity_costs_per_person if x is not None),
                request.travelers,
            )
        )
    items = [
        CostItem(
            category="accommodation",
            amount_vnd=multiply(profile.nightly_room_vnd, nights * rooms),
            assumption=f"{nights} nights; {rooms} rooms; shared room rate",
        ),
        CostItem(
            category="transport",
            amount_vnd=multiply(profile.daily_vehicle_vnd, request.days * vehicles),
            assumption=f"{vehicles} vehicles; illustrative group rate",
        ),
        CostItem(
            category="food",
            amount_vnd=multiply(
                profile.daily_food_per_person_vnd, request.days * request.travelers
            ),
            assumption="Per person per day",
        ),
        CostItem(
            category="activities",
            amount_vnd=activities,
            assumption="Per-person reference activities; missing price is unknown",
        ),
    ]
    known = sum(item.amount_vnd for item in items if item.amount_vnd is not None)
    complete = all(item.amount_vnd is not None for item in items)
    buffer = ceil_div(known * profile.buffer_bps, 10000) if complete else None
    items.append(
        CostItem(
            category="buffer",
            amount_vnd=buffer,
            assumption="Ceiling to 1 VND; unknown until all categories known",
        )
    )
    known = sum(item.amount_vnd for item in items if item.amount_vnd is not None)
    if known > MAX_VND:
        raise ValueError("Total exceeds supported VND bound")
    return PriceResult(
        destination_id=request.destination_id,
        travelers=request.travelers,
        days=request.days,
        tier=request.tier,
        profile_version=profile.version,
        items=tuple(items),
        known_subtotal_vnd=known,
        total_vnd=known if complete else None,
        per_person_vnd=ceil_div(known, request.travelers) if complete else None,
        complete=complete,
        provenance=profile.provenance,
    )
