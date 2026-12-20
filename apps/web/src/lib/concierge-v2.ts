import type { ApiComponents } from "@adora/api-client";
import type { ReferenceResult } from "@/lib/reference-planning";

export type AccommodationArea = ApiComponents["schemas"]["AccommodationArea"];
export type TransportOption = ApiComponents["schemas"]["TransportOption"];

export type ConciergeMode = "live-ai" | "fallback";

export interface TravelPreferences {
  origin: "SGN" | "HAN" | "DAD" | "DLI" | null;
  destination_id: string | null;
  destination_cluster: string | null;
  destination_name: string | null;
  requested_unsupported_destination: string | null;
  start_date: string | null;
  days: number | null;
  duration_kind?: "half_day" | "one_day" | "multi_day" | null;
  half_day_time_budget_minutes?: number | null;
  interests: string[];
  budget: "low" | "balanced" | "comfortable" | null;
  pace: "slow" | "balanced" | "active" | null;
  travelers: number | null;
  child_ages?: number[];
  avoid_flight: boolean;
  preferred_transport_mode: "flight" | "coach" | "local" | null;
  transport_id: string | null;
  mobility: "car" | "minibus";
  excluded_ids: string[];
  crowd_preference: "quiet" | "balanced" | "lively" | null;
}

export interface DestinationCard {
  id: string;
  name: string;
  province_name: string;
  province_code: string;
  cluster: string;
  planning_eligible: boolean;
  intent_tags: string[];
  score: number;
  reasons: string[];
  transport_summary: string | null;
  min_fare_vnd: number | null;
  min_minutes: number | null;
  story: string | null;
}

export interface ToolExecutionRecord {
  tool_name: string;
  status: "ok" | "error" | "blocked";
  summary: string;
  duration_ms: number;
  grounded_refs: string[];
}

export interface BudgetEstimateItem {
  label: string;
  amount_vnd: number | null;
  basis: string;
  status: "simulated" | "estimated" | "verified" | "reported" | "unknown";
}

export interface BudgetEstimate {
  estimated_transport_subtotal_vnd: number | null;
  total_trip_price_vnd: null;
  currency: "VND";
  disclaimer: string;
  items: BudgetEstimateItem[];
}

export interface SaveJourneyPreview {
  suggested_title: string;
  cluster: string;
  days: number;
  stop_count: number;
  has_valid_receipt: boolean;
  mode: "deterministic-preview" | "live-ai";
  manifest_sha256: string;
}

export interface TripSpanSemantics {
  planned_destination_days: number;
  departure_date_iso: string;
  departure_date_vi: string;
  planned_end_date_iso: string;
  planned_end_date_vi: string;
  actual_return_date_iso: string | null;
  actual_return_date_vi: string | null;
  actual_return_time_vi: string | null;
  has_overnight_inbound: boolean;
  has_overnight_return: boolean;
  total_calendar_days: number;
  strict_duration_conflict: boolean;
  return_semantics_note_vi: string | null;
  transport_hub_overlay_version: string | null;
  inbound_origin_label: string | null;
  inbound_destination_label: string | null;
  outbound_origin_label: string | null;
  outbound_destination_label: string | null;
  duration_kind?: "half_day" | "one_day" | "multi_day" | null;
  duration_label_vi?: string | null;
  time_budget_minutes?: number | null;
}

export interface ProposalActivityRef {
  entity_id: string;
  display_name: string;
  day_before: number | null;
  day_after: number | null;
}

export interface ProposalBeforeAfterDiff {
  duration_before_days: number | null;
  duration_after_days: number | null;
  duration_kind_before?: "half_day" | "one_day" | "multi_day" | null;
  duration_kind_after?: "half_day" | "one_day" | "multi_day" | null;
  duration_label_before_vi?: string | null;
  duration_label_after_vi?: string | null;
  pace_before?: string | null;
  pace_after?: string | null;
  added_activities: ProposalActivityRef[];
  removed_activities: ProposalActivityRef[];
  retained_activities: ProposalActivityRef[];
  reordered_activities: ProposalActivityRef[];
  transport_change_vi?: string | null;
  transport_time_delta_minutes?: number | null;
  estimated_cost_before_vnd?: number | null;
  estimated_cost_after_vnd?: number | null;
  estimated_cost_delta_vnd?: number | null;
  cost_basis_note_vi?: string;
  budget_implications_vi?: string[];
  unresolved_constraints_vi?: string[];
  full_regeneration_requested?: boolean;
}

export interface PendingItineraryProposal {
  id: string;
  summary_vi: string;
  proposed_changes_vi: string[];
  proposed_canvas: Record<string, unknown>;
  status: "pending" | "confirmed" | "dismissed";
  base_journey_revision?: number;
  before_after_diff?: ProposalBeforeAfterDiff | null;
  created_at: string;
  confirmed_at?: string | null;
  dismissed_at?: string | null;
}

export interface JourneyCanvasState {
  selected_destination: DestinationCard | null;
  recommendations: DestinationCard[];
  preferences: TravelPreferences;
  transport_options: TransportOption[];
  selected_transport: TransportOption | null;
  accommodation_area: AccommodationArea | null;
  composition: ReferenceResult | null;
  trip_span?: TripSpanSemantics | null;
  budget_estimate: BudgetEstimate | null;
  unresolved_decisions: string[];
  planning_coverage_note: string | null;
  can_save_journey: boolean;
  save_preview: SaveJourneyPreview | null;
  updated_sections: string[];
  confirmed_selections_locked?: boolean;
  source_survey_id?: string | null;
  commercial_selection?: {
    contract_version?: string;
    duration_kind?: "half_day" | "one_day" | "multi_day";
    duration_label_vi?: string;
    time_budget_minutes?: number | null;
    totals?: {
      estimated_travel_subtotal_vnd?: number;
      chargeable_service_total_vnd?: number;
      disclaimer_vi?: string;
    };
  } | null;
  pending_proposals?: PendingItineraryProposal[];
}

export interface ConciergeMessage {
  id: string;
  seq_no: number;
  role: "user" | "assistant" | "system";
  content: string;
  provenance: "user_input" | "deterministic" | "model_suggestion" | "fallback";
  created_at: string;
  mode: ConciergeMode | null;
  provider_status: string | null;
  tools_used: ToolExecutionRecord[];
  destination_cards: DestinationCard[];
  quick_suggestions: string[];
  redaction_notices: string[];
}

export interface ConciergeConversationSummary {
  id: string;
  title: string;
  revision: number;
  owner_scope: "anonymous" | "authenticated";
  destination_name: string | null;
  days: number | null;
  saved_journey_id?: string | null;
  updated_at: string;
  expires_at: string;
}

export interface ConciergeConversation {
  id: string;
  title: string;
  revision: number;
  owner_scope: "anonymous" | "authenticated";
  ai_consent_granted: boolean;
  created_at: string;
  updated_at: string;
  expires_at: string;
  mode: ConciergeMode;
  provider_status: string;
  runtime_model: string;
  live_ai_authorized: boolean;
  streaming_supported: boolean;
  messages: ConciergeMessage[];
  canvas: JourneyCanvasState;
  provider_calls_used: number;
  retention_notice: string;
}

export interface ConciergeStatus {
  operation: "adora-concierge-v1";
  runtime_model: string;
  fast_model: string;
  live_ai_authorized: boolean;
  authorization_reason: string;
  streaming_supported: boolean;
  proposed_max_calls_ceiling: number;
  approved_max_calls: number | null;
  calls_used: number;
  calls_remaining: number | null;
  cumulative_input_tokens_used: number;
  max_cumulative_input_tokens: number | null;
  cumulative_output_tokens_used: number;
  max_cumulative_output_tokens: number | null;
  estimated_cost_usd: number;
  max_cost_usd: number | null;
  authorization_expires_at: string | null;
  consent_required: boolean;
  permitted_transfer_fields: string[];
  retention_policy_anonymous_days: number;
  retention_policy_authenticated_days: number;
  planning_clusters: string[];
  discovery_entry_count: number;
  operational_profile?: {
    profile_mode: "disabled" | "bounded_verification" | "free_operational" | "operational";
    active_authorized: boolean;
    active_reason: string;
    runtime_model: string;
    free_tier_model_verified: boolean;
    max_concurrent_requests: number;
    operational: {
      enabled: boolean;
      configured: boolean;
      authorized: boolean;
      reason: string;
      daily_requests_used: number;
      max_requests_per_day: number;
      max_tokens_per_request: number;
      customer_rpm_limit: number;
      app_rpm_limit: number;
    };
  };
}

export interface SseFrame {
  event: string;
  data: unknown;
}

export function parseSseBuffer(buffer: string): { frames: SseFrame[]; remainder: string } {
  const normalized = buffer.replace(/\r\n/g, "\n");
  const blocks = normalized.split("\n\n");
  const remainder = blocks.pop() ?? "";
  const frames: SseFrame[] = [];

  for (const block of blocks) {
    if (!block.trim()) continue;
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    const rawData = dataLines.join("\n");
    if (!rawData) continue;
    try {
      frames.push({ event: eventName, data: JSON.parse(rawData) });
    } catch {
      frames.push({ event: eventName, data: rawData });
    }
  }
  return { frames, remainder };
}

export function isNearBottom(
  scrollTop: number,
  clientHeight: number,
  scrollHeight: number,
  thresholdPx = 96,
): boolean {
  return scrollHeight - (scrollTop + clientHeight) <= thresholdPx;
}

export function formatVnd(amount: number | null | undefined): string {
  if (amount === null || amount === undefined) return "Chưa xác minh";
  return `${new Intl.NumberFormat("vi-VN").format(amount)} ₫`;
}

export function formatMinutes(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return "Chưa rõ";
  if (minutes === 0) return "Nội vùng";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m} phút`;
  return m === 0 ? `${h} giờ` : `${h}g ${m}p`;
}

export const ORIGIN_VI: Record<string, string> = {
  SGN: "TP. Hồ Chí Minh (SGN)",
  HAN: "Hà Nội (HAN)",
  DAD: "Đà Nẵng (DAD)",
  DLI: "Đà Lạt (DLI)",
};

export const PACE_VI: Record<string, string> = {
  slow: "Chậm · tối đa 2 điểm/ngày",
  balanced: "Cân bằng · tối đa 3 điểm/ngày",
  active: "Năng động · tối đa 4 điểm/ngày",
};

export const BUDGET_VI: Record<string, string> = {
  low: "Tiết kiệm",
  balanced: "Cân bằng",
  comfortable: "Thoải mái",
};

export const INTEREST_VI: Record<string, string> = {
  relaxation: "Thư giãn",
  nature: "Thiên nhiên",
  culture: "Văn hóa",
  discovery: "Khám phá",
  adventure: "Ngoài trời",
  family: "Gia đình",
  wellness: "Thư giãn & Cân bằng",
  entertainment: "Giải trí",
  food: "Ẩm thực",
  romantic: "Lãng mạn",
};

export const TOOL_LABEL_VI: Record<string, string> = {
  search_destinations: "Tìm điểm đến",
  compare_destinations: "So sánh điểm đến",
  get_destination_details: "Xem thông tin điểm đến",
  find_transport_options: "Tìm phương án di chuyển",
  compose_itinerary: "Ghép lịch trình",
  modify_itinerary: "Cập nhật lịch trình",
  estimate_trip_budget: "Tạm tính chi phí di chuyển",
  prepare_journey: "Chuẩn bị lưu hành trình",
  security_guard: "Kiểm tra an toàn",
};

export const STARTER_PROMPTS: readonly string[] = [
  "Gợi ý chuyến đi 3 ngày từ TP.HCM, thích thiên nhiên, không thích nơi đông đúc.",
  "Gợi ý hành trình 3 ngày ở Hà Nội thiên về văn hóa và kiến trúc.",
  "Đi 4 ngày từ TP.HCM, không muốn đi máy bay.",
  "So sánh Đà Lạt và Đà Nẵng – Hội An cho chuyến đi 3 ngày.",
];

/** Stock header photo. Every one was taken around Đà Lạt, so no other destination gets one. */
export function destinationHeroImage(cluster: string | null | undefined): string | null {
  if (cluster === "dalat") return "/images/discover/dalat-lake-dusk.webp";
  return cluster ? null : "/images/home/adora-highlands-hero.webp";
}

export function modeBadgeCopy(
  mode: ConciergeMode,
  providerStatus: string,
  liveAuthorized: boolean,
  consentGranted = false,
): { label: string; shortLabel: string; tone: "live" | "fallback" | "guard" } {
  if (mode === "live-ai") {
    return {
      label: "Trợ lý ADORA đang hoạt động",
      shortLabel: "AI sẵn sàng",
      tone: "live",
    };
  }
  if (providerStatus === "checked-data-answer") {
    return { label: "Trả lời từ dữ liệu ADORA đã kiểm tra", shortLabel: "Dữ liệu đã kiểm tra", tone: "live" };
  }
  if (
    providerStatus === "security-guard-blocked" ||
    providerStatus === "privacy-guard-blocked" ||
    providerStatus === "free-tier-pii-blocked"
  ) {
    return {
      label: "Yêu cầu ngoài phạm vi hỗ trợ",
      shortLabel: "Ngoài phạm vi",
      tone: "guard",
    };
  }
  if (
    providerStatus === "provider-timeout" ||
    providerStatus === "provider-unavailable" ||
    providerStatus === "provider-model-unavailable" ||
    providerStatus === "provider-invalid-output" ||
    providerStatus === "provider-rate-limited" ||
    providerStatus === "ai_rate_limited" ||
    providerStatus === "budget-exhausted"
  ) {
    return {
      label: "AI tạm gián đoạn · Chế độ tham chiếu",
      shortLabel: "AI tạm gián đoạn",
      tone: "fallback",
    };
  }
  if (liveAuthorized && consentGranted) {
    return {
      label: "Trợ lý ADORA sẵn sàng",
      shortLabel: "AI sẵn sàng",
      tone: "live",
    };
  }
  if (liveAuthorized && !consentGranted) {
    return {
      label: "Trợ lý ADORA sẵn sàng · Chờ đồng ý",
      shortLabel: "Chờ bật AI",
      tone: "fallback",
    };
  }
  return {
    label: "Chế độ lập kế hoạch tham chiếu",
    shortLabel: "Chế độ tham chiếu",
    tone: "fallback",
  };
}

export function createClientRequestKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `msg-${crypto.randomUUID()}`;
  }
  return `msg-${Date.now()}-${Math.random().toString(16).slice(2, 10)}`;
}

export const ACTIVE_CONVERSATION_STORAGE_KEY = "adora_v2_concierge_active_id";

/** True for the refusals (save 409, edit 422) that updating to the current catalogue resolves. */
export function isCatalogueChange(message: string): boolean {
  return /^Danh mục (điểm tham quan đã được cập nhật|hiện tại không còn)/.test(message);
}
