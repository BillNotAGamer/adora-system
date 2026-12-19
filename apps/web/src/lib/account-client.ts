/**
 * Shared typed contracts, pure security helpers, and label maps for ADORA V2-03
 * Customer Identity & Personal Account.
 */

import type { PaymentState } from "@/lib/payment-view";

export interface CustomerSessionUser {
  id: string;
  email: string;
  display_name: string;
  status: string;
  roles: string[];
  email_verified: boolean;
  email_verified_at?: string | null;
  preferred_language?: "vi" | "en";
  ai_consent_default?: boolean;
  created_at?: string | null;
}

export interface TravelPreferencesDto {
  preferred_pace: "slow" | "balanced" | "active" | null;
  budget_tier: "low" | "balanced" | "comfortable" | null;
  interests: string[];
  avoid_flight: boolean;
  opt_in_concierge_defaults: boolean;
}

export interface AccountProfileDto {
  id: string;
  email: string;
  display_name: string;
  status: string;
  roles: string[];
  email_verified: boolean;
  email_verified_at: string | null;
  preferred_language: "vi" | "en";
  travel_preferences: TravelPreferencesDto;
  ai_consent_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface ActiveSessionDto {
  id: string;
  client_label: string;
  created_at: string;
  last_used_at: string | null;
  expires_at: string;
  is_current: boolean;
}

export interface ActiveSessionsResponseDto {
  sessions: ActiveSessionDto[];
  total_active: number;
}

export interface AccountJourneyDto {
  id: string;
  kind: "saved" | "draft";
  title: string;
  destination_label: string;
  cluster: string | null;
  days: number | null;
  stop_count: number;
  revision: number;
  mode: string;
  archived: boolean;
  archived_at: string | null;
  has_orders: boolean;
  order_count: number;
  latest_order_id: string | null;
  latest_order_status: string | null;
  can_open_workspace: boolean;
  can_checkout: boolean;
  created_at: string;
  updated_at: string;
  retention_until: string;
}

export interface AccountJourneysPageDto {
  items: AccountJourneyDto[];
  total: number;
  limit: number;
  offset: number;
}

export interface AccountConversationDto {
  id: string;
  title: string;
  revision: number;
  destination_name: string | null;
  cluster: string | null;
  days: number | null;
  message_count: number;
  has_itinerary: boolean;
  mode: "live-ai" | "fallback";
  created_at: string;
  updated_at: string;
  expires_at: string;
}

export interface AccountConversationsPageDto {
  items: AccountConversationDto[];
  total: number;
  limit: number;
  offset: number;
}

export interface AccountOrderDto {
  payment_mode?: "simulated" | "sepay_demo" | "sepay_commercial";
  charge_amount?: number | null;
  received_amount?: number | null;
  payment_state?: PaymentState;
  payment_expires_at?: string | null;
  transferred_amount?: number;
  refunded_amount?: number;
  id: string;
  journey_id: string;
  journey_title: string;
  destination_label: string;
  journey_revision: number;
  service_sku: string;
  service_name: string;
  amount_vnd: number;
  currency: string;
  status: string;
  has_travel_pack: boolean;
  latest_attempt_id: string | null;
  latest_attempt_status: string | null;
  receipt_available: boolean;
  created_at: string;
  updated_at: string;
  disclaimer: string;
}

export interface AccountOrdersPageDto {
  items: AccountOrderDto[];
  total: number;
  limit: number;
  offset: number;
}

export interface AccountDocumentDto {
  document_type: "travel_dossier" | "demo_receipt" | "sepay_receipt";
  order_id: string;
  attempt_id: string | null;
  journey_id: string;
  journey_title: string;
  destination_label: string;
  service_name: string;
  amount_vnd: number;
  issued_at: string;
  pdf_cached: boolean;
  sha256_prefix: string | null;
  disclaimer: string;
}

export interface AccountDocumentsPageDto {
  items: AccountDocumentDto[];
  total: number;
  limit: number;
  offset: number;
}

export interface AccountOverviewDto {
  profile: AccountProfileDto;
  counts: {
    saved_journeys: number;
    active_drafts: number;
    conversations: number;
    orders: number;
    paid_orders: number;
    documents: number;
  };
  featured_journey: AccountJourneyDto | null;
  recent_journeys: AccountJourneyDto[];
  recent_conversations: AccountConversationDto[];
  recent_orders: AccountOrderDto[];
  recent_documents: AccountDocumentDto[];
}

const AUTH_LOOP_PREFIXES = [
  "/login",
  "/register",
  "/verify-email",
  "/forgot-password",
  "/reset-password",
];

/**
 * Strictly validates relative in-app return paths to prevent open redirects,
 * scheme injection, backslash smuggling, and auth-page redirect loops.
 */
export function sanitizeAuthReturnPath(
  raw: string | null | undefined,
  fallback = "/account",
): string {
  if (!raw) return fallback;
  const trimmed = raw.trim();
  if (
    !trimmed.startsWith("/") ||
    trimmed.startsWith("//") ||
    trimmed.includes("\\") ||
    trimmed.includes("\r") ||
    trimmed.includes("\n") ||
    trimmed.includes("@") ||
    trimmed.length > 240
  ) {
    return fallback;
  }
  const pathOnly = trimmed.split(/[?#]/, 1)[0] ?? "";
  if (AUTH_LOOP_PREFIXES.some((prefix) => pathOnly === prefix || pathOnly.startsWith(`${prefix}/`))) {
    return fallback;
  }
  return trimmed;
}

export function buildAuthHref(
  route: "/login" | "/register" | "/forgot-password" | "/verify-email",
  options?: { returnTo?: string | null; handoff?: "attach" | null; email?: string },
): string {
  const params = new URLSearchParams();
  if (options?.email) params.set("email", options.email.trim());
  if (options?.returnTo) {
    const safe = sanitizeAuthReturnPath(options.returnTo, "/account");
    if (safe && safe !== "/account") {
      params.set("returnTo", safe);
    }
  }
  if (options?.handoff === "attach") {
    params.set("handoff", "attach");
  }
  const qs = params.toString();
  return qs ? `${route}?${qs}` : route;
}

export interface PasswordChecks {
  length: boolean;
  lower: boolean;
  upper: boolean;
  digit: boolean;
  symbol: boolean;
  allPassed: boolean;
}

export function evaluatePasswordPolicy(password: string): PasswordChecks {
  const length = password.length >= 12 && password.length <= 128;
  const lower = /[a-z]/.test(password);
  const upper = /[A-Z]/.test(password);
  const digit = /[0-9]/.test(password);
  const symbol = /[^A-Za-z0-9]/.test(password);
  return {
    length,
    lower,
    upper,
    digit,
    symbol,
    allPassed: length && lower && upper && digit && symbol,
  };
}

export const TRAVEL_INTEREST_OPTIONS: Array<{ id: string; label: string }> = [
  { id: "culture", label: "Văn hóa địa phương" },
  { id: "nature", label: "Thiên nhiên & cao nguyên" },
  { id: "food", label: "Ẩm thực" },
  { id: "quiet", label: "Yên tĩnh" },
  { id: "scenic", label: "Ngắm cảnh" },
  { id: "heritage", label: "Di sản & lịch sử" },
  { id: "craft", label: "Làng nghề thủ công" },
  { id: "coastal", label: "Biển" },
  { id: "coffee", label: "Cà phê" },
  { id: "architecture", label: "Kiến trúc" },
];

export const ORDER_STATUS_VI: Record<string, string> = {
  pending_payment: "Chờ thanh toán",
  paid_demo: "Hoàn tất (mô phỏng)",
  paid: "Đã nhận chuyển khoản VietQR",
  manual_review: "Đang đối soát",
  cancelled: "Đã hủy",
};

export function formatViDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "—";
  return new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(dt);
}

export function formatViDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "—";
  return new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(dt);
}

export function formatVndAmount(amount: number): string {
  return new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND" }).format(Math.round(amount));
}

export function broadcastCustomerAuthChange(): void {
  if (typeof window === "undefined") return;
  try {
    if (typeof BroadcastChannel !== "undefined") {
      const ch = new BroadcastChannel("adora-customer-session");
      ch.postMessage({ type: "session-changed", at: Date.now() });
      ch.close();
    }
  } catch {
    // ignore BroadcastChannel failures in restricted contexts
  }
  window.dispatchEvent(new CustomEvent("adora:customer-auth-changed"));
}

export async function loadCustomerSession(): Promise<CustomerSessionUser | null> {
  const resp = await fetch("/api/customer", { cache: "no-store" });
  if (!resp.ok) return null;
  const data = (await resp.json()) as {
    user: CustomerSessionUser | null;
    can_restore: boolean;
  };
  if (data.user) return data.user;
  if (data.can_restore) {
    const refreshed = await fetch("/api/customer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "restore" }),
    });
    if (!refreshed.ok) return null;
    const restored = (await refreshed.json()) as { user: CustomerSessionUser | null };
    return restored.user;
  }
  return null;
}
