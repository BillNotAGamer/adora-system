"""Versioned reference composition, independent of operational ModelPlan/R3."""

from datetime import date
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, field_validator

from app.modules.atelier.schemas import DTO

Intent = Literal[
    "relaxation",
    "nature",
    "culture",
    "discovery",
    "adventure",
    "family",
    "wellness",
    "entertainment",
    "food",
    "romantic",
]


class SmartDTO(DTO):
    model_config = ConfigDict(extra="forbid", strict=True)


class SmartRequest(SmartDTO):
    configuration_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    destination_id: str = Field(max_length=100)
    origin: Literal["SGN", "HAN", "DAD", "DLI"] = "SGN"
    start_date: str = Field(pattern=r"^20[23][0-9]-[01][0-9]-[0-3][0-9]$")
    days: int = Field(default=3, ge=2, le=7)
    intents: list[Intent] = Field(default=["culture"], min_length=1, max_length=5)
    budget: Literal["low", "balanced", "comfortable"] = "balanced"
    pace: Literal["slow", "balanced", "active"] = "balanced"
    travelers: int = Field(default=2, ge=1, le=12)
    transport_id: str | None = Field(default=None, max_length=80)
    mobility: Literal["car", "minibus"] = "car"
    excluded_ids: list[str] = Field(default=[], max_length=28)
    day_start_minute: int = Field(default=540, ge=420, le=840)
    day_end_minute: int = Field(default=1080, ge=720, le=1260)
    # Ages of the children already counted in `travelers`; tickets are priced by age.
    child_ages: list[Annotated[int, Field(ge=0, le=17)]] = Field(default=[], max_length=11)

    @field_validator("start_date")
    @classmethod
    def valid_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value

    @field_validator("intents")
    @classmethod
    def unique_intents(cls, value: list[Intent]) -> list[Intent]:
        if len(set(value)) != len(value):
            raise ValueError("Duplicate interests")
        return value


class TransportOption(SmartDTO):
    id: str
    mode: Literal["flight", "coach", "local"]
    carrier: str
    origin_hub: str
    destination_hub: str
    departure: str
    arrival: str
    estimated_minutes: int
    estimated_door_to_door_minutes: int
    illustrative_fare_vnd: int
    version: str
    status: Literal["simulated"] = "simulated"
    provider_confirmed: Literal[False] = False
    bookable: Literal[False] = False
    explanation: str


class TimedStop(SmartDTO):
    reference_id: str
    start_minute: int
    end_minute: int
    basis: Literal["planning-estimate"] = "planning-estimate"


class ScheduleDay(SmartDTO):
    day: int
    date: str
    area: str
    free_from_minute: int
    free_until_minute: int
    rest_minutes: int
    visits: list[TimedStop]


class LocalLeg(SmartDTO):
    day: int
    kind: str
    from_reference: str
    to_reference: str
    estimated_minutes: int
    illustrative_cost_vnd: int
    status: Literal["estimated"] = "estimated"
    provider_confirmed: Literal[False] = False
    basis: str = "Authored local-mobility allowance, not computed road duration or a provider quote"


class AccommodationArea(SmartDTO):
    label: str
    anchor_source_id: str
    latitude: float
    longitude: float
    status: Literal["editorial-area-reference"] = "editorial-area-reference"
    room_price_vnd: None = None
    availability: None = None
    provider_confirmed: Literal[False] = False


class HubReference(SmartDTO):
    id: str
    code: str
    name: str
    latitude: float
    longitude: float
    source_url: str
    source_snapshot_sha256: str
    source_record_id: str
    observed: str
    license: str
    license_url: str
    status: Literal["source_backed"]
    provider_confirmed: Literal[False]
    uncertainty: str


class TicketLine(SmartDTO):
    label_vi: str
    quantity: int
    unit_vnd: int
    total_vnd: int


class TicketStop(SmartDTO):
    """Entry cost and hours of one planned sight. `total_vnd` is None when nobody confirmed it."""

    reference_id: str
    name: str
    day: int
    status: Literal["free", "counted", "included", "partly", "unknown"]
    basis: Literal["official", "reported", "historical"] | None
    price_vi: str
    hours_vi: str
    as_of_vi: str | None = None
    lines: list[TicketLine] = []
    total_vnd: int | None
    note_vi: str | None = None
    hours_warning_vi: str | None = None


class TicketEstimate(SmartDTO):
    """Entry tickets of an itinerary, frozen with the dataset version they were read from."""

    dataset_version: str
    dataset_sha256: str
    checked_on: str
    adults: int
    child_ages: list[int] = []
    stops: list[TicketStop]
    official_vnd: int
    reported_vnd: int
    unknown_count: int
    partial_count: int
    complete: bool
    note_vi: str


class Composition(SmartDTO):
    hubs: list[HubReference]
    version: Literal["demo05-composition-v1"] = "demo05-composition-v1"
    request: SmartRequest
    discovery_version: str
    discovery_sha256: str
    transport_version: str
    transport_sha256: str
    status: Literal["complete", "partial", "unsupported"]
    inbound: TransportOption | None
    outbound: TransportOption | None
    options: list[TransportOption]
    days: list[ScheduleDay]
    local_legs: list[LocalLeg]
    accommodation: AccommodationArea
    estimated_transport_subtotal_vnd: int
    total_trip_price_vnd: None = None
    warnings: list[str]
    # Absent on journeys saved before ticket data existed; those keep reading as they were saved.
    tickets: TicketEstimate | None = None
