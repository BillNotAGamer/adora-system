"""Strict typed contracts for the ADORA V2-01 Conversational AI Concierge."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.demo_planning.schemas import Cluster, ReferenceResult
from app.modules.demo_planning.smart_schemas import AccommodationArea, Intent, TransportOption

CONCIERGE_OPERATION: Literal["adora-concierge-v1"] = "adora-concierge-v1"
CONCIERGE_CONTRACT = "adora-concierge-v1"

# Ages of the children already counted among the travelers; tickets are priced by age.
ChildAges = Annotated[list[Annotated[int, Field(ge=0, le=17)]], Field(max_length=11)]

AllowedToolName = Literal[
    "search_destinations",
    "compare_destinations",
    "get_destination_details",
    "find_transport_options",
    "compose_itinerary",
    "modify_itinerary",
    "estimate_trip_budget",
    "prepare_journey",
]

ALLOWED_TOOL_NAMES: frozenset[str] = frozenset(
    {
        "search_destinations",
        "compare_destinations",
        "get_destination_details",
        "find_transport_options",
        "compose_itinerary",
        "modify_itinerary",
        "estimate_trip_budget",
        "prepare_journey",
    }
)


class ConciergeDTO(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TravelPreferences(ConciergeDTO):
    origin: Literal["SGN", "HAN", "DAD", "DLI"] | None = None
    destination_id: str | None = Field(default=None, max_length=100)
    destination_cluster: Cluster | None = None
    destination_name: str | None = Field(default=None, max_length=140)
    requested_unsupported_destination: str | None = Field(default=None, max_length=140)
    start_date: str | None = Field(default=None, pattern=r"^20[23][0-9]-[01][0-9]-[0-3][0-9]$")
    days: int | None = Field(default=None, ge=1, le=7)
    duration_kind: Literal["half_day", "one_day", "multi_day"] | None = None
    half_day_time_budget_minutes: int | None = Field(default=None, ge=120, le=300)
    interests: list[Intent] = Field(default_factory=list, max_length=5)
    budget: Literal["low", "balanced", "comfortable"] | None = None
    pace: Literal["slow", "balanced", "active"] | None = None
    travelers: int | None = Field(default=None, ge=1, le=12)
    child_ages: ChildAges = Field(default_factory=list)
    avoid_flight: bool = False
    preferred_transport_mode: Literal["flight", "coach", "local"] | None = None
    transport_id: str | None = Field(default=None, max_length=80)
    mobility: Literal["car", "minibus"] = "car"
    excluded_ids: list[str] = Field(default_factory=list, max_length=28)
    crowd_preference: Literal["quiet", "balanced", "lively"] | None = None
    strict_total_days: bool = False

    @property
    def refuses_intercity_transport(self) -> bool:
        """Planes and coaches are both refused, so only transport within one city is left."""
        return self.avoid_flight and self.preferred_transport_mode == "local"

    @field_validator("interests")
    @classmethod
    def deduplicate_interests(cls, value: list[Intent]) -> list[Intent]:
        seen: list[Intent] = []
        for item in value:
            if item not in seen:
                seen.append(item)
        return seen[:5]

    @field_validator("excluded_ids")
    @classmethod
    def deduplicate_excluded(cls, value: list[str]) -> list[str]:
        seen: list[str] = []
        for item in value:
            if item not in seen:
                seen.append(item)
        return seen[:28]


class DestinationCard(ConciergeDTO):
    id: str
    name: str
    province_name: str
    province_code: str
    cluster: str
    planning_eligible: bool
    intent_tags: list[str]
    score: float
    reasons: list[str]
    transport_summary: str | None = None
    min_fare_vnd: int | None = None
    min_minutes: int | None = None
    story: str | None = None


class ToolExecutionRecord(ConciergeDTO):
    tool_name: str
    status: Literal["ok", "error", "blocked"]
    summary: str
    duration_ms: int = Field(ge=0)
    grounded_refs: list[str] = Field(default_factory=list)
    correlation_id: str | None = None
    published_catalog_revision: int | None = None
    journey_revision: int | None = None
    execution_outcome: (
        Literal["succeeded", "validation_error", "runtime_error", "blocked"] | None
    ) = None


class BudgetEstimateItem(ConciergeDTO):
    label: str
    amount_vnd: int | None = None
    basis: str
    status: Literal["simulated", "estimated", "verified", "reported", "unknown"]


class BudgetEstimate(ConciergeDTO):
    estimated_transport_subtotal_vnd: int | None = None
    total_trip_price_vnd: None = None
    currency: Literal["VND"] = "VND"
    disclaimer: str
    items: list[BudgetEstimateItem] = Field(default_factory=list)


class SaveJourneyPreview(ConciergeDTO):
    suggested_title: str
    cluster: Cluster
    days: int
    stop_count: int
    has_valid_receipt: bool
    mode: Literal["deterministic-preview", "live-ai"]
    manifest_sha256: str


class TripSpanSemantics(ConciergeDTO):
    planned_destination_days: int
    departure_date_iso: str
    departure_date_vi: str
    planned_end_date_iso: str
    planned_end_date_vi: str
    actual_return_date_iso: str | None = None
    actual_return_date_vi: str | None = None
    actual_return_time_vi: str | None = None
    has_overnight_inbound: bool = False
    has_overnight_return: bool = False
    total_calendar_days: int
    strict_duration_conflict: bool = False
    return_semantics_note_vi: str | None = None
    transport_hub_overlay_version: str | None = None
    inbound_origin_label: str | None = None
    inbound_destination_label: str | None = None
    outbound_origin_label: str | None = None
    outbound_destination_label: str | None = None
    duration_kind: Literal["half_day", "one_day", "multi_day"] | None = None
    duration_label_vi: str | None = None
    time_budget_minutes: int | None = None


class ProposalActivityRef(ConciergeDTO):
    entity_id: str
    display_name: str
    day_before: int | None = None
    day_after: int | None = None


class ProposalBeforeAfterDiff(ConciergeDTO):
    duration_before_days: int | None = None
    duration_after_days: int | None = None
    duration_kind_before: Literal["half_day", "one_day", "multi_day"] | None = None
    duration_kind_after: Literal["half_day", "one_day", "multi_day"] | None = None
    duration_label_before_vi: str | None = None
    duration_label_after_vi: str | None = None
    pace_before: str | None = None
    pace_after: str | None = None
    added_activities: list[ProposalActivityRef] = Field(default_factory=list)
    removed_activities: list[ProposalActivityRef] = Field(default_factory=list)
    retained_activities: list[ProposalActivityRef] = Field(default_factory=list)
    reordered_activities: list[ProposalActivityRef] = Field(default_factory=list)
    transport_change_vi: str | None = None
    transport_time_delta_minutes: int | None = None
    estimated_cost_before_vnd: int | None = None
    estimated_cost_after_vnd: int | None = None
    estimated_cost_delta_vnd: int | None = None
    cost_basis_note_vi: str = (
        "Chỉ phản ánh chênh lệch ước tính di chuyển mô phỏng; chưa gồm vé tham quan, "
        "lưu trú và ăn uống."
    )
    budget_implications_vi: list[str] = Field(default_factory=list)
    unresolved_constraints_vi: list[str] = Field(default_factory=list)
    full_regeneration_requested: bool = False


class PendingItineraryProposal(ConciergeDTO):
    id: str = Field(min_length=4, max_length=64)
    summary_vi: str = Field(min_length=1, max_length=400)
    proposed_changes_vi: list[str] = Field(default_factory=list)
    proposed_canvas: dict[str, Any]
    status: Literal["pending", "confirmed", "dismissed"] = "pending"
    base_journey_revision: int = Field(default=0, ge=0)
    before_after_diff: ProposalBeforeAfterDiff | None = None
    created_at: datetime
    confirmed_at: datetime | None = None
    dismissed_at: datetime | None = None


class JourneyCanvasState(ConciergeDTO):
    selected_destination: DestinationCard | None = None
    recommendations: list[DestinationCard] = Field(default_factory=list)
    preferences: TravelPreferences = Field(default_factory=TravelPreferences)
    transport_options: list[TransportOption] = Field(default_factory=list)
    selected_transport: TransportOption | None = None
    accommodation_area: AccommodationArea | None = None
    composition: ReferenceResult | None = None
    trip_span: TripSpanSemantics | None = None
    budget_estimate: BudgetEstimate | None = None
    unresolved_decisions: list[str] = Field(default_factory=list)
    planning_coverage_note: str | None = None
    can_save_journey: bool = False
    save_preview: SaveJourneyPreview | None = None
    updated_sections: list[str] = Field(default_factory=list)
    confirmed_selections_locked: bool = False
    source_survey_id: str | None = None
    commercial_selection: dict[str, Any] | None = None
    pending_proposals: list[PendingItineraryProposal] = Field(default_factory=list)


class ConciergeMessageView(ConciergeDTO):
    id: UUID
    seq_no: int
    role: Literal["user", "assistant", "system"]
    content: str
    provenance: Literal["user_input", "deterministic", "model_suggestion", "fallback"]
    created_at: datetime
    mode: Literal["live-ai", "fallback"] | None = None
    provider_status: str | None = None
    tools_used: list[ToolExecutionRecord] = Field(default_factory=list)
    destination_cards: list[DestinationCard] = Field(default_factory=list)
    quick_suggestions: list[str] = Field(default_factory=list)
    redaction_notices: list[str] = Field(default_factory=list)
    correlation_id: str | None = None
    published_catalog_revision: int | None = None
    journey_revision: int | None = None


class ConciergeConversationSummary(ConciergeDTO):
    id: UUID
    title: str
    revision: int
    owner_scope: Literal["anonymous", "authenticated"]
    destination_name: str | None = None
    days: int | None = None
    # The saved journey this draft was stored as, so lists need not show the same trip twice.
    saved_journey_id: UUID | None = None
    updated_at: datetime
    expires_at: datetime


class ConciergeConversationView(ConciergeDTO):
    id: UUID
    title: str
    revision: int
    owner_scope: Literal["anonymous", "authenticated"]
    ai_consent_granted: bool
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    mode: Literal["live-ai", "fallback"]
    provider_status: str
    runtime_model: str
    live_ai_authorized: bool
    streaming_supported: bool
    messages: list[ConciergeMessageView]
    canvas: JourneyCanvasState
    provider_calls_used: int
    retention_notice: str
    guest_token: str | None = None


class ConciergeStatusResponse(ConciergeDTO):
    operation: Literal["adora-concierge-v1"] = CONCIERGE_OPERATION
    runtime_model: str
    fast_model: str
    live_ai_authorized: bool
    authorization_reason: str
    streaming_supported: bool
    proposed_max_calls_ceiling: int
    approved_max_calls: int | None = None
    calls_used: int = 0
    calls_remaining: int | None = None
    cumulative_input_tokens_used: int = 0
    max_cumulative_input_tokens: int | None = None
    cumulative_output_tokens_used: int = 0
    max_cumulative_output_tokens: int | None = None
    estimated_cost_usd: float = 0.0
    max_cost_usd: float | None = None
    authorization_expires_at: datetime | None = None
    consent_required: bool = True
    permitted_transfer_fields: list[str]
    retention_policy_anonymous_days: int = 7
    retention_policy_authenticated_days: int = 30
    planning_clusters: list[str]
    discovery_entry_count: int
    operational_profile: dict[str, Any] | None = None


class CreateConversationRequest(ConciergeDTO):
    ai_consent: bool = False
    initial_message: str | None = Field(default=None, max_length=2000)
    client_request_key: str | None = Field(default=None, max_length=80)


class SendMessageRequest(ConciergeDTO):
    content: str = Field(min_length=1, max_length=2000)
    client_request_key: str = Field(min_length=1, max_length=80)
    ai_consent: bool | None = None
    expected_revision: int | None = Field(default=None, ge=0)

    @field_validator("content")
    @classmethod
    def non_blank_content(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Message content cannot be blank")
        return stripped


class UpdateConsentRequest(ConciergeDTO):
    ai_consent: bool


class RenameConversationRequest(ConciergeDTO):
    title: str = Field(min_length=1, max_length=120)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        stripped = " ".join(value.strip().split())
        if not stripped:
            raise ValueError("Title cannot be blank")
        return stripped


class AttachConversationRequest(ConciergeDTO):
    confirm_attach: Literal[True]


class SaveFromConversationRequest(ConciergeDTO):
    title: str = Field(min_length=1, max_length=120)
    confirm_save: Literal[True]

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Title cannot be blank")
        return stripped


class SaveFromConversationResponse(ConciergeDTO):
    journey_id: UUID
    title: str
    revision: int
    cluster: str
    days: int
    mode: Literal["deterministic-preview", "live-ai"]
    created_at: datetime


# Tool Input Schemas (strictly validated server-side before execution)
class SearchDestinationsInput(ConciergeDTO):
    query: str | None = Field(default=None, max_length=120)
    province_name: str | None = Field(default=None, max_length=80)
    origin: Literal["SGN", "HAN", "DAD", "DLI"] | None = None
    interests: list[Intent] = Field(default_factory=list, max_length=5)
    days: int | None = Field(default=None, ge=2, le=7)
    pace: Literal["slow", "balanced", "active"] | None = None
    budget: Literal["low", "balanced", "comfortable"] | None = None
    avoid_flight: bool | None = None
    limit: int = Field(default=5, ge=1, le=8)


class CompareDestinationsInput(ConciergeDTO):
    destination_queries: list[str] = Field(min_length=2, max_length=4)
    origin: Literal["SGN", "HAN", "DAD", "DLI"] | None = None
    days: int | None = Field(default=None, ge=2, le=7)
    budget: Literal["low", "balanced", "comfortable"] | None = None


class GetDestinationDetailsInput(ConciergeDTO):
    destination_id_or_name: str = Field(min_length=1, max_length=120)
    origin: Literal["SGN", "HAN", "DAD", "DLI"] | None = None


class FindTransportOptionsInput(ConciergeDTO):
    destination_cluster: Cluster
    origin: Literal["SGN", "HAN", "DAD", "DLI"] | None = None
    start_date: str | None = Field(default=None, pattern=r"^20[23][0-9]-[01][0-9]-[0-3][0-9]$")
    days: int | None = Field(default=None, ge=2, le=7)
    budget: Literal["low", "balanced", "comfortable"] | None = None
    avoid_flight: bool | None = None
    preferred_mode: Literal["flight", "coach", "local"] | None = None


class ComposeItineraryInput(ConciergeDTO):
    destination_id_or_cluster: str | None = Field(default=None, max_length=120)
    origin: Literal["SGN", "HAN", "DAD", "DLI"] | None = None
    start_date: str | None = Field(default=None, pattern=r"^20[23][0-9]-[01][0-9]-[0-3][0-9]$")
    days: int | None = Field(default=None, ge=2, le=7)
    interests: list[Intent] | None = Field(default=None, max_length=5)
    budget: Literal["low", "balanced", "comfortable"] | None = None
    pace: Literal["slow", "balanced", "active"] | None = None
    travelers: int | None = Field(default=None, ge=1, le=12)
    child_ages: ChildAges | None = None
    transport_id: str | None = Field(default=None, max_length=80)
    preferred_transport_mode: Literal["flight", "coach", "local"] | None = None
    avoid_flight: bool | None = None
    mobility: Literal["car", "minibus"] | None = None


class ModifyItineraryInput(ConciergeDTO):
    days: int | None = Field(default=None, ge=1, le=7)
    duration_kind: Literal["half_day", "one_day", "multi_day"] | None = None
    budget: Literal["low", "balanced", "comfortable"] | None = None
    pace: Literal["slow", "balanced", "active"] | None = None
    travelers: int | None = Field(default=None, ge=1, le=12)
    child_ages: ChildAges | None = None
    origin: Literal["SGN", "HAN", "DAD", "DLI"] | None = None
    start_date: str | None = Field(default=None, pattern=r"^20[23][0-9]-[01][0-9]-[0-3][0-9]$")
    preferred_transport_mode: Literal["flight", "coach", "local"] | None = None
    transport_id: str | None = Field(default=None, max_length=80)
    avoid_flight: bool | None = None
    mobility: Literal["car", "minibus"] | None = None
    add_interests: list[Intent] = Field(default_factory=list, max_length=5)
    add_activity_ids: list[str] = Field(default_factory=list, max_length=6)
    replace_activity_old_id: str | None = Field(default=None, max_length=120)
    replace_activity_new_id: str | None = Field(default=None, max_length=120)
    reorder_day: int | None = Field(default=None, ge=1, le=7)
    reorder_place_ids: list[str] = Field(default_factory=list, max_length=6)
    remove_activity_id: str | None = Field(default=None, max_length=100)
    remove_activity_on_day: int | None = Field(default=None, ge=1, le=7)
    remove_activity_count: int = Field(default=0, ge=0, le=3)
    full_regeneration: bool = False


class EstimateTripBudgetInput(ConciergeDTO):
    budget: Literal["low", "balanced", "comfortable"] | None = None
    travelers: int | None = Field(default=None, ge=1, le=12)


class PrepareJourneyInput(ConciergeDTO):
    title_hint: str | None = Field(default=None, max_length=100)


class ToolExecutionOutput(ConciergeDTO):
    ok: bool
    tool_name: AllowedToolName
    summary: str
    grounded_refs: list[str] = Field(default_factory=list)
    # Compact, non-PII, opaque-reference signal safe to return to the model
    model_signal: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None


class ReplaceActivityInput(ConciergeDTO):
    old_id: str = Field(min_length=3, max_length=120)
    new_id: str = Field(min_length=3, max_length=120)


class ReorderDayInput(ConciergeDTO):
    day: int = Field(ge=1, le=7)
    ordered_place_ids: list[str] = Field(min_length=2, max_length=6)


class WorkspaceMutationRequest(ConciergeDTO):
    expected_revision: int = Field(ge=0)
    destination_cluster: Cluster | None = None
    origin: Literal["SGN", "HAN", "DAD", "DLI"] | None = None
    start_date: str | None = Field(default=None, pattern=r"^20[23][0-9]-[01][0-9]-[0-3][0-9]$")
    days: int | None = Field(default=None, ge=2, le=7)
    travelers: int | None = Field(default=None, ge=1, le=12)
    child_ages: ChildAges | None = None
    pace: Literal["slow", "balanced", "active"] | None = None
    budget: Literal["low", "balanced", "comfortable"] | None = None
    transport_id: str | None = Field(default=None, max_length=80)
    preferred_transport_mode: Literal["flight", "coach", "local"] | None = None
    avoid_flight: bool | None = None
    mobility: Literal["car", "minibus"] | None = None
    remove_activity_id: str | None = Field(default=None, max_length=120)
    restore_excluded_id: str | None = Field(default=None, max_length=120)
    replace_activity: ReplaceActivityInput | None = None
    reorder_day: ReorderDayInput | None = None


class EligibleAlternativePlace(ConciergeDTO):
    id: str
    display_name: str
    source_name: str
    area: str
    taxonomy: str
    topics: list[str]
    quality: str
    estimated_visit_minutes: int
    latitude: float
    longitude: float
    editorial_note: str | None = None
    price_vi: str | None = None
    hours_vi: str | None = None


class WorkspaceAlternativesResponse(ConciergeDTO):
    conversation_id: UUID
    cluster: str | None
    revision: int
    alternatives: list[EligibleAlternativePlace] = Field(default_factory=list)
