import type { VisitingInfo } from "./visiting-info";

export type DurationKind = "half_day" | "one_day" | "multi_day";
export type CompanionType = "solo" | "couple" | "family" | "friends";
export type BudgetScope = "total_group" | "per_person";
export type ReviewImportance = "high" | "medium" | "low";
export type MobilityPreference = "standard" | "low_walking" | "step_free_preferred";
export type PaceType = "slow" | "balanced" | "active";
export type OriginHub = "SGN" | "HAN" | "DAD" | "DLI";
export type SurveyStage =
  | "emotional"
  | "preferences"
  | "profile"
  | "recommendations"
  | "activities"
  | "composed";

export interface EmotionalAnswers {
  mood_text: string;
  mood_tags: string[];
  desired_outcome_text: string;
  desired_outcome_tags: string[];
  meaningful_text: string;
  meaningful_tags: string[];
}

export interface DestinationPreferences {
  category_codes: string[];
  strict_category_match: boolean;
}

export interface TravelProfile {
  companions: CompanionType;
  travelers: number;
  departure_origin: OriginHub;
  duration_kind: DurationKind;
  days: number;
  start_date: string | null;
  flexible_dates: boolean;
  total_budget_vnd: number | null;
  budget_scope: BudgetScope;
  review_importance: ReviewImportance;
  mobility_preferences: MobilityPreference;
  pace: PaceType;
  avoid_flight: boolean;
}

export interface TaxonomyCategoryAudit {
  code: string;
  label_vi: string;
  description_vi: string;
  coverage_status:
    | "itinerary_ready"
    | "limited_editorial"
    | "discovery_only"
    | "unavailable_in_current_dataset";
  itinerary_ready_count: number;
  national_discovery_count: number;
  supported_clusters: string[];
  disclosure_vi: string;
}

export interface SurveyTaxonomyResponse {
  dataset_manifest_sha256: string;
  total_national_discovery_refs: number;
  total_activity_refs: number;
  itinerary_ready_clusters: string[];
  categories: TaxonomyCategoryAudit[];
  emotional_suggestions: {
    mood: Array<{ code: string; label_vi: string }>;
    desired_outcome: Array<{ code: string; label_vi: string }>;
    meaningful: Array<{ code: string; label_vi: string }>;
  };
  review_data_notice_vi: string;
  mobility_data_notice_vi: string;
  non_therapeutic_notice_vi: string;
}

export interface AiInterpretedProfile {
  normalization_source: "gemini" | "deterministic_fallback";
  model_name: string | null;
  fallback_reason: string | null;
  normalized_intents: string[];
  inferred_pace: PaceType;
  summary_vi: string;
  caveats: string[];
}

export interface CandidateMediaRef {
  asset_id: string | null;
  url: string | null;
  fallback_art_slug: string | null;
  alt_text: string;
  attribution: string | null;
  storage_provider: string | null;
}

export interface DestinationCandidate {
  destination_id: string;
  slug: string;
  display_name: string;
  province_code: string;
  province_name: string;
  /** A region key, or "discovery-only". */
  cluster: string;
  coverage_tier: "itinerary_ready" | "discovery_only";
  itinerary_ready: boolean;
  activity_count: number;
  discovery_ref_count: number;
  match_score: number;
  fit_label_vi?: string;
  match_reasons: string[];
  matched_categories: string[];
  matched_intents: string[];
  tagline: string;
  characteristics: string[];
  estimated_transport_roundtrip_group_vnd: number | null;
  estimated_transport_per_person_vnd: number | null;
  estimated_local_mobility_group_vnd: number | null;
  estimated_travel_subtotal_group_vnd: number | null;
  min_door_to_door_minutes: number | null;
  recommended_days_min: number | null;
  recommended_days_max: number | null;
  budget_fit: "within_budget" | "tight" | "unknown" | "over_budget";
  media: CandidateMediaRef;
  data_limitations: string[];
  provenance_summary: string;
}

export interface RecommendationSnapshot {
  generated_at: string;
  dataset_manifest_sha256: string;
  candidates: DestinationCandidate[];
  discovery_only_highlights: DestinationCandidate[];
  filtered_out_reasons: Array<{
    destination_id: string;
    display_name: string;
    reason_code: string;
    reason_vi: string;
  }>;
  empty_state_message_vi: string | null;
  suggested_relaxations: string[];
  facts_separation: {
    user_provided_facts: Record<string, unknown>;
    ai_interpreted_preferences: Record<string, unknown>;
    hard_constraints: Record<string, unknown>;
    soft_preferences: Record<string, unknown>;
    database_sourced_facts: Record<string, unknown>;
    estimated_values: Record<string, unknown>;
    simulated_service_data: Record<string, unknown>;
    unknown_information: string[];
  };
}

export interface EligibleActivity {
  entity_id: string;
  display_name: string;
  source_name: string;
  cluster: string;
  area: string;
  area_label_vi?: string;
  taxonomy: string;
  taxonomy_label_vi?: string;
  category_codes: string[];
  topics: string[];
  quality: string;
  estimated_visit_minutes: number;
  latitude: number;
  longitude: number;
  editorial_note: string | null;
  source_url: string | null;
  licenses: string[];
  media_url: string | null;
  media_alt?: string | null;
  media_credit?: string | null;
  media_source_url?: string | null;
  media_license_url?: string | null;
  price_vnd: null;
  opening_hours: null;
  visiting?: VisitingInfo | null;
}

export interface ActivityListResponse {
  survey_id: string;
  destination_id: string;
  destination_name: string;
  cluster: string;
  itinerary_ready: boolean;
  max_recommended_activities: number;
  available_visit_minutes: number;
  activities: EligibleActivity[];
  selected_activity_ids: string[];
  data_limitations: string[];
}

export interface CompositionConflictReport {
  has_conflict: boolean;
  conflict_codes: string[];
  message_vi: string;
  selected_count: number;
  max_slots_for_profile: number;
  estimated_total_minutes: number;
  available_minutes: number;
  overflow_activity_ids: string[];
  alternatives: Array<{
    action: "extend_days" | "switch_pace_active" | "trim_selection";
    suggested_days?: number;
    suggested_pace?: PaceType;
    keep_count?: number;
    /** Exactly the activities that fit together; keeping the first few may not. */
    keep_activity_ids?: string[];
    label_vi: string;
  }>;
}

export interface CommercialSelectionContract {
  contract_version: "adora-commercial-selection-v1";
  destination_id: string;
  destination_name: string;
  duration_kind: DurationKind;
  days: number;
  travelers: { count: number; companions: CompanionType };
  intercity_transport: {
    category: "intercity_transport";
    mode: string;
    label: string;
    route_reference: string | null;
    quantity: number;
    unit_label: string;
    estimated_unit_vnd: number | null;
    estimated_total_vnd: number | null;
    availability_status: string;
    pricing_provenance: string;
    simulation_status: "simulated_only";
  };
  local_transport: {
    category: "local_transport";
    mode: string;
    label: string;
    route_reference: string | null;
    quantity: number;
    unit_label: string;
    estimated_unit_vnd: number | null;
    estimated_total_vnd: number | null;
    availability_status: string;
    pricing_provenance: string;
    simulation_status: "simulated_only";
  };
  accommodation: {
    area_name: string;
    nights: number;
    estimated_rooms: number;
    estimated_unit_vnd: null;
    estimated_total_vnd: null;
    availability_status: "unknown_not_bookable";
    pricing_provenance: "unverified_unknown";
    simulation_status: "reference_only";
    note_vi: string;
  };
  activities: Array<{
    entity_id: string;
    display_name: string;
    day_number: number;
    quantity: number;
    estimated_visit_minutes: number;
    estimated_unit_vnd: null;
    estimated_total_vnd: null;
    availability_status: "reference_only_unverified_price";
    pricing_provenance: "source_reference_no_price";
    simulation_status: "reference_only";
  }>;
  chargeable_service: {
    sku: "ADORA-PLANNING-DEMO";
    name: string;
    quantity: 1;
    service_fee_vnd: number;
    currency: "VND";
    availability_status: "demo_checkout_available";
    pricing_provenance: "canonical_demo_catalog";
    simulation_status: "demo_payment_only_not_real_charge";
  };
  totals: {
    currency: "VND";
    estimated_travel_subtotal_vnd: number;
    chargeable_service_total_vnd: number;
    unverified_cost_categories: string[];
    disclaimer_vi: string;
  };
}

export interface DiscoverySurveyView {
  id: string;
  status: "in_progress" | "completed" | "destination_selected" | "composed" | "archived";
  stage: SurveyStage;
  owner_kind: "authenticated" | "anonymous";
  emotional_answers: EmotionalAnswers;
  destination_preferences: DestinationPreferences;
  travel_profile: TravelProfile;
  ai_interpreted_profile: AiInterpretedProfile | null;
  recommendation_snapshot: RecommendationSnapshot | null;
  selected_destination_id: string | null;
  selected_destination_cluster: string | null;
  selected_activity_ids: string[];
  confirmed_selections_at: string | null;
  composed_conversation_id: string | null;
  saved_journey_id: string | null;
  commercial_selection: CommercialSelectionContract | null;
  created_at: string;
  updated_at: string;
  expires_at: string;
}

export interface ComposeJourneyResponse {
  survey: DiscoverySurveyView;
  conversation_id: string;
  composition: Record<string, unknown>;
  commercial_selection: CommercialSelectionContract;
  conflict_report: CompositionConflictReport;
}

export const INITIAL_EMOTIONAL_ANSWERS: EmotionalAnswers = {
  mood_text: "",
  mood_tags: [],
  desired_outcome_text: "",
  desired_outcome_tags: [],
  meaningful_text: "",
  meaningful_tags: [],
};

export const INITIAL_DESTINATION_PREFERENCES: DestinationPreferences = {
  category_codes: [],
  strict_category_match: false,
};

export const INITIAL_TRAVEL_PROFILE: TravelProfile = {
  companions: "couple",
  travelers: 2,
  departure_origin: "SGN",
  duration_kind: "multi_day",
  days: 3,
  start_date: null,
  flexible_dates: true,
  total_budget_vnd: null,
  budget_scope: "total_group",
  review_importance: "medium",
  mobility_preferences: "standard",
  pace: "balanced",
  avoid_flight: false,
};

export function computeBudgetBreakdown(
  amountVnd: number | null,
  scope: BudgetScope,
  travelers: number,
): { groupVnd: number | null; perPersonVnd: number | null } {
  if (amountVnd === null || !Number.isFinite(amountVnd) || amountVnd <= 0) {
    return { groupVnd: null, perPersonVnd: null };
  }
  const safeCount = Math.max(1, Math.min(12, Math.floor(travelers)));
  if (scope === "per_person") {
    return { groupVnd: Math.round(amountVnd * safeCount), perPersonVnd: Math.round(amountVnd) };
  }
  return { groupVnd: Math.round(amountVnd), perPersonVnd: Math.round(amountVnd / safeCount) };
}

export function formatBudgetVnd(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "Chưa xác định";
  return `${Math.round(value).toLocaleString("vi-VN")} ₫`;
}

export function coverageBadgeVi(
  status: TaxonomyCategoryAudit["coverage_status"],
): { label: string; tone: "ready" | "limited" | "discovery" | "empty" } {
  switch (status) {
    case "itinerary_ready":
      return { label: "Có lịch trình chi tiết", tone: "ready" };
    case "limited_editorial":
      return { label: "Thông tin còn giới hạn", tone: "limited" };
    case "discovery_only":
      return { label: "Chỉ để khám phá", tone: "discovery" };
    case "unavailable_in_current_dataset":
      return { label: "Chưa có dữ liệu", tone: "empty" };
  }
}
