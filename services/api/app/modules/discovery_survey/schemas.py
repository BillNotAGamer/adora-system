"""Strict Pydantic v2 schemas for ADORA V2.1-03 Discovery Survey, Matching, and Composition."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.modules.demo_planning.regions import check_cluster_or_discovery
from app.modules.service_commerce.selection_contract import CommercialSelectionContract


class SurveyDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")


DurationKind = Literal["half_day", "one_day", "multi_day"]
CompanionType = Literal["solo", "couple", "family", "friends"]
BudgetScope = Literal["total_group", "per_person"]
ReviewImportance = Literal["high", "medium", "low"]
MobilityPreference = Literal["standard", "low_walking", "step_free_preferred"]
PaceType = Literal["slow", "balanced", "active"]
OriginHub = Literal["SGN", "HAN", "DAD", "DLI"]
SurveyStatus = Literal["in_progress", "completed", "destination_selected", "composed", "archived"]
SurveyStage = Literal[
    "emotional", "preferences", "profile", "recommendations", "activities", "composed"
]


class EmotionalAnswers(SurveyDTO):
    mood_text: str = Field(default="", max_length=600)
    mood_tags: list[str] = Field(default_factory=list, max_length=6)
    desired_outcome_text: str = Field(default="", max_length=600)
    desired_outcome_tags: list[str] = Field(default_factory=list, max_length=6)
    meaningful_text: str = Field(default="", max_length=600)
    meaningful_tags: list[str] = Field(default_factory=list, max_length=6)


class DestinationPreferences(SurveyDTO):
    category_codes: list[str] = Field(default_factory=list, max_length=12)
    strict_category_match: bool = False


class TravelProfile(SurveyDTO):
    companions: CompanionType = "couple"
    travelers: int = Field(default=2, ge=1, le=12)
    departure_origin: OriginHub = "SGN"
    duration_kind: DurationKind = "multi_day"
    days: int = Field(default=3, ge=1, le=7)
    start_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    flexible_dates: bool = True
    total_budget_vnd: int | None = Field(default=None, ge=100_000, le=500_000_000)
    budget_scope: BudgetScope = "total_group"
    review_importance: ReviewImportance = "medium"
    mobility_preferences: MobilityPreference = "standard"
    pace: PaceType = "balanced"
    avoid_flight: bool = False

    @field_validator("days")
    @classmethod
    def align_days(cls, value: int, info: Any) -> int:
        kind = info.data.get("duration_kind")
        if kind in {"half_day", "one_day"}:
            return 1
        return max(2, min(7, value))


class TaxonomyCategoryAudit(SurveyDTO):
    code: str
    label_vi: str
    description_vi: str
    coverage_status: Literal[
        "itinerary_ready",
        "limited_editorial",
        "discovery_only",
        "unavailable_in_current_dataset",
    ]
    itinerary_ready_count: int = Field(ge=0)
    national_discovery_count: int = Field(ge=0)
    supported_clusters: list[str] = Field(default_factory=list)
    disclosure_vi: str


class SurveyTaxonomyResponse(SurveyDTO):
    dataset_manifest_sha256: str
    total_national_discovery_refs: int
    total_activity_refs: int
    itinerary_ready_clusters: list[str]
    categories: list[TaxonomyCategoryAudit]
    emotional_suggestions: dict[str, list[dict[str, str]]]
    review_data_notice_vi: str
    mobility_data_notice_vi: str
    non_therapeutic_notice_vi: str


class AiInterpretedProfile(SurveyDTO):
    normalization_source: Literal["gemini", "deterministic_fallback"]
    model_name: str | None = None
    fallback_reason: str | None = None
    normalized_intents: list[str] = Field(default_factory=list)
    inferred_pace: PaceType = "balanced"
    summary_vi: str
    caveats: list[str] = Field(default_factory=list)


class SeparatedKnowledgeFacts(SurveyDTO):
    user_provided_facts: dict[str, Any]
    ai_interpreted_preferences: dict[str, Any]
    hard_constraints: dict[str, Any]
    soft_preferences: dict[str, Any]
    database_sourced_facts: dict[str, Any]
    estimated_values: dict[str, Any]
    simulated_service_data: dict[str, Any]
    unknown_information: list[str]


class CandidateMediaRef(SurveyDTO):
    asset_id: str | None = None
    url: str | None = None
    fallback_art_slug: str | None = None
    alt_text: str
    attribution: str | None = None
    storage_provider: str | None = None


class DestinationCandidate(SurveyDTO):
    destination_id: str
    slug: str
    display_name: str
    province_code: str
    province_name: str
    cluster: Annotated[str, AfterValidator(check_cluster_or_discovery)]
    coverage_tier: Literal["itinerary_ready", "discovery_only"]
    itinerary_ready: bool
    activity_count: int = Field(ge=0)
    discovery_ref_count: int = Field(ge=0)
    match_score: int = Field(ge=0, le=100)
    fit_label_vi: str = "Phù hợp"
    match_reasons: list[str]
    matched_categories: list[str]
    matched_intents: list[str]
    tagline: str
    characteristics: list[str]
    estimated_transport_roundtrip_group_vnd: int | None = None
    estimated_transport_per_person_vnd: int | None = None
    estimated_local_mobility_group_vnd: int | None = None
    estimated_travel_subtotal_group_vnd: int | None = None
    min_door_to_door_minutes: int | None = None
    recommended_days_min: int | None = None
    recommended_days_max: int | None = None
    budget_fit: Literal["within_budget", "tight", "unknown", "over_budget"]
    media: CandidateMediaRef
    data_limitations: list[str]
    provenance_summary: str


class RecommendationSnapshot(SurveyDTO):
    generated_at: datetime
    dataset_manifest_sha256: str
    candidates: list[DestinationCandidate]
    discovery_only_highlights: list[DestinationCandidate]
    filtered_out_reasons: list[dict[str, Any]]
    empty_state_message_vi: str | None = None
    suggested_relaxations: list[str] = Field(default_factory=list)
    facts_separation: SeparatedKnowledgeFacts


class EligibleActivity(SurveyDTO):
    entity_id: str
    display_name: str
    source_name: str
    cluster: str
    area: str
    area_label_vi: str = ""
    taxonomy: str
    taxonomy_label_vi: str = "Điểm tham quan"
    category_codes: list[str]
    topics: list[str]
    quality: str
    estimated_visit_minutes: int
    latitude: float
    longitude: float
    editorial_note: str | None = None
    source_url: str | None = None
    licenses: list[str] = Field(default_factory=list)
    media_url: str | None = None
    media_alt: str | None = None
    media_credit: str | None = None
    media_source_url: str | None = None
    media_license_url: str | None = None
    price_vnd: None = None
    opening_hours: None = None
    # Full price and opening-hours card, already worded for travellers.
    visiting: dict[str, Any] | None = None


class ActivityListResponse(SurveyDTO):
    survey_id: UUID
    destination_id: str
    destination_name: str
    cluster: str
    itinerary_ready: bool
    max_recommended_activities: int
    available_visit_minutes: int
    activities: list[EligibleActivity]
    selected_activity_ids: list[str]
    data_limitations: list[str]


class CompositionConflictReport(SurveyDTO):
    has_conflict: bool
    conflict_codes: list[str] = Field(default_factory=list)
    message_vi: str = ""
    selected_count: int = 0
    max_slots_for_profile: int = 0
    estimated_total_minutes: int = 0
    available_minutes: int = 0
    overflow_activity_ids: list[str] = Field(default_factory=list)
    alternatives: list[dict[str, Any]] = Field(default_factory=list)


class CreateSurveyRequest(SurveyDTO):
    ai_consent: bool = False


class UpdateSurveyStagesRequest(SurveyDTO):
    stage: SurveyStage | None = None
    emotional_answers: EmotionalAnswers | None = None
    destination_preferences: DestinationPreferences | None = None
    travel_profile: TravelProfile | None = None


class CompleteSurveyRequest(SurveyDTO):
    ai_consent: bool = False
    emotional_answers: EmotionalAnswers | None = None
    destination_preferences: DestinationPreferences | None = None
    travel_profile: TravelProfile | None = None


class SelectDestinationRequest(SurveyDTO):
    destination_id: str = Field(min_length=3, max_length=120)


class SelectActivitiesRequest(SurveyDTO):
    activity_ids: list[str] = Field(default_factory=list, max_length=28)


class ConfirmAndComposeRequest(SurveyDTO):
    confirm_selections: Literal[True]
    preferred_transport_mode: Literal["flight", "coach", "local"] | None = None
    mobility: Literal["car", "minibus"] | None = None
    override_days: int | None = Field(default=None, ge=1, le=7)
    override_pace: PaceType | None = None
    ai_consent: bool = False


class AttachSurveyRequest(SurveyDTO):
    confirm_attach: Literal[True]


class DiscoverySurveyView(SurveyDTO):
    id: UUID
    status: SurveyStatus
    stage: SurveyStage
    owner_kind: Literal["authenticated", "anonymous"]
    guest_token: str | None = None
    emotional_answers: EmotionalAnswers
    destination_preferences: DestinationPreferences
    travel_profile: TravelProfile
    ai_interpreted_profile: AiInterpretedProfile | None = None
    recommendation_snapshot: RecommendationSnapshot | None = None
    selected_destination_id: str | None = None
    selected_destination_cluster: str | None = None
    selected_activity_ids: list[str] = Field(default_factory=list)
    confirmed_selections_at: datetime | None = None
    composed_conversation_id: UUID | None = None
    saved_journey_id: UUID | None = None
    commercial_selection: CommercialSelectionContract | None = None
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class ComposeJourneyResponse(SurveyDTO):
    survey: DiscoverySurveyView
    conversation_id: UUID
    composition: dict[str, Any]
    commercial_selection: CommercialSelectionContract
    conflict_report: CompositionConflictReport
