"""Source-reference contracts, deliberately separate from operational UUID itineraries."""

from typing import Annotated, Literal

from pydantic import AfterValidator, ConfigDict, Field

from app.modules.atelier.schemas import DTO
from app.modules.demo_planning.regions import check_cluster
from app.modules.demo_planning.smart_schemas import Composition

# Any region in the published catalogue; the registry, not the schema, lists them.
Cluster = Annotated[str, AfterValidator(check_cluster)]
Interest = Literal["culture", "nature", "discovery"]
Batch = Literal[
    "coverage-20261126-final-v2",
    "adora-verified-attractions-v1",
    "adora-national-attractions-v2",
]


class DemoDTO(DTO):
    model_config = ConfigDict(extra="forbid", strict=True)


class ReferenceRequest(DemoDTO):
    cluster: Cluster
    days: int = Field(ge=1, le=7)
    interests: list[Interest] = Field(min_length=1, max_length=3)
    pace: Literal["slow", "balanced", "active"] = "balanced"
    travelers: int = Field(default=2, ge=1, le=12)
    require_verified_access: bool = False
    require_verified_budget: bool = False
    max_daily_geodesic_km: int = Field(default=15, ge=1, le=30)
    notes: str = Field(default="", max_length=1000)


class FieldLineage(DemoDTO):
    provider: str | None
    dataset: str | None
    property: str | None
    record_id: str | None
    version: str | None
    license: str | None
    update_time: str | None


class Verification(DemoDTO):
    url: str
    verified_fields: list[str]
    reviewed_at: str
    retrieved_at: str
    independence: str
    uncertainty: str
    artifact_sha256: str


class Evidence(DemoDTO):
    source_id: str
    snapshot: str
    dataset: str
    provider_fields: list[str]
    lineage: list[FieldLineage]


class PlaceImage(DemoDTO):
    """A licensed photograph of this exact place, with the credit its licence requires."""

    url: str
    thumbnail_url: str
    alt: str
    author: str
    license: str
    license_url: str | None = None
    source_url: str


class ReferencePlace(DemoDTO):
    id: str
    name: str
    cluster: Cluster
    area: str
    latitude: float
    longitude: float
    taxonomy: str
    topics: list[Interest]
    quality: Literal["R1", "R2"]
    evidence_fields: list[str]
    verification: list[Verification]
    geometry_method: str
    evidence: list[Evidence]
    licenses: list[str]
    source_url: str
    price_vnd: None = None
    opening_hours: None = None
    availability: None = None
    entrance_verified: Literal[False] = False
    operationally_eligible: Literal[False] = False
    # Present only on verified attractions; pilot records and saved snapshots omit them.
    category_label: str | None = None
    summary: str | None = None
    suggested_visit_minutes: int | None = Field(default=None, ge=15, le=480)
    aliases: list[str] = Field(default_factory=list)
    verified_on: str | None = None
    image: PlaceImage | None = None


class Eligibility(DemoDTO):
    id: str
    cluster: str
    reference_eligible: bool
    suggestion_eligible: bool
    reasons: list[str]


class ReferenceStop(DemoDTO):
    reference_id: str
    day: int = Field(ge=1, le=7)


class ReferenceProposal(DemoDTO):
    stops: list[ReferenceStop] = Field(max_length=28)


class ReferenceVisit(DemoDTO):
    place: ReferencePlace
    estimated_visit_minutes: int
    duration_basis: Literal["planning-estimate"] = "planning-estimate"
    geodesic_from_previous_km: float | None


class ReferenceDay(DemoDTO):
    day: int
    area: str
    visits: list[ReferenceVisit]


class ReferenceResult(DemoDTO):
    composition: Composition | None = None
    mode: Literal["deterministic-preview", "live-ai"] = "deterministic-preview"
    provider_status: str = "not-requested"
    generation_receipt: str | None = None
    status: Literal["complete", "partial", "unsupported"]
    request: ReferenceRequest
    batch: Batch = "coverage-20261126-final-v2"
    manifest_sha256: str
    eligibility_version: Literal["demo01-reference-v1"] = "demo01-reference-v1"
    considered: int
    eligible: int
    rejection_counts: dict[str, int]
    days: list[ReferenceDay]
    warnings: list[str]
    total_price_vnd: None = None
