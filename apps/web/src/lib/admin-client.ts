/**
 * Typed client utilities for ADORA Operations Studio (/admin).
 * Communicates strictly with dedicated HttpOnly-cookie Admin BFF routes (/api/admin/auth & /api/admin).
 */

export interface AdminStaffIdentity {
  id: string;
  email: string;
  display_name: string;
  status: string;
  roles: string[];
  permissions: string[];
}

export interface AdminSessionResponse {
  authenticated: boolean;
  staff: AdminStaffIdentity | null;
}

export class AdminApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "AdminApiError";
  }
}

export const ROLE_LABELS: Record<string, string> = {
  super_admin: "Super Admin",
  operations_manager: "Operations Manager",
  content_editor: "Content Editor",
  customer_support: "Customer Support",
};

export const STATUS_TONE_MAP: Record<string, "success" | "warn" | "danger" | "neutral" | "info"> = {
  active: "success",
  published: "success",
  paid_demo: "success",
  succeeded_demo: "success",
  verified: "success",
  delivered: "success",
  provider_accepted: "info",
  approved: "info",
  processing: "info",
  in_review: "warn",
  under_review: "warn",
  pending_payment: "warn",
  pending: "warn",
  retry_scheduled: "warn",
  uncertain_delivery: "warn",
  draft: "neutral",
  withdrawn: "warn",
  archived: "neutral",
  superseded: "neutral",
  suspended: "danger",
  rejected: "danger",
  cancelled: "danger",
  failed: "danger",
  declined: "danger",
  restricted: "danger",
  timeout: "danger",
  expired: "neutral",
  unknown: "neutral",
};

export function hasPermission(staff: AdminStaffIdentity | null, perm: string): boolean {
  if (!staff) return false;
  return staff.permissions.includes(perm);
}

export function hasAnyPermission(staff: AdminStaffIdentity | null, perms: string[]): boolean {
  if (!staff) return false;
  if (perms.length === 0) return true;
  return perms.some((p) => staff.permissions.includes(p));
}

export function formatVnd(amount: number | null | undefined): string {
  if (amount == null || Number.isNaN(amount)) return "—";
  return `${new Intl.NumberFormat("vi-VN").format(Math.round(amount))} ₫`;
}

export function formatAdminDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

export async function fetchAdminSession(): Promise<AdminSessionResponse> {
  const res = await fetch("/api/admin/auth", {
    method: "GET",
    cache: "no-store",
    credentials: "same-origin",
  });
  if (!res.ok) return { authenticated: false, staff: null };
  return (await res.json()) as AdminSessionResponse;
}

export async function loginAdmin(email: string, password: string): Promise<AdminStaffIdentity> {
  const res = await fetch("/api/admin/auth?action=login", {
    method: "POST",
    cache: "no-store",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new AdminApiError(
      res.status,
      String(data?.message ?? data?.detail ?? "Đăng nhập quản trị thất bại."),
    );
  }
  return data.staff as AdminStaffIdentity;
}

export async function logoutAdmin(): Promise<void> {
  await fetch("/api/admin/auth?action=logout", {
    method: "POST",
    cache: "no-store",
    credentials: "same-origin",
  });
}

export async function adminFetch<T = Record<string, unknown>>(
  path: string,
  options: {
    method?: "GET" | "POST" | "PATCH" | "DELETE";
    query?: Record<string, string | number | boolean | null | undefined>;
    body?: unknown;
  } = {},
): Promise<T> {
  const params = new URLSearchParams({ path });
  if (options.query) {
    for (const [k, v] of Object.entries(options.query)) {
      if (v !== undefined && v !== null && String(v) !== "") {
        params.set(k, String(v));
      }
    }
  }
  const init: RequestInit = {
    method: options.method ?? "GET",
    cache: "no-store",
    credentials: "same-origin",
  };
  if (options.body !== undefined) {
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(options.body);
  }
  const res = await fetch(`/api/admin?${params.toString()}`, init);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new AdminApiError(
      res.status,
      String(data?.message ?? data?.detail ?? `Lỗi quản trị (${res.status})`),
    );
  }
  return data as T;
}

export async function adminUploadMedia<T = Record<string, unknown>>(
  formData: FormData,
): Promise<T> {
  const res = await fetch("/api/admin?path=media/upload", {
    method: "POST",
    cache: "no-store",
    credentials: "same-origin",
    body: formData,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new AdminApiError(
      res.status,
      String(data?.message ?? data?.detail ?? `Tải lên media thất bại (${res.status})`),
    );
  }
  return data as T;
}

export async function adminUploadMediaBatch<T = Record<string, unknown>>(
  formData: FormData,
): Promise<T> {
  const res = await fetch("/api/admin?path=media/upload-batch", {
    method: "POST",
    cache: "no-store",
    credentials: "same-origin",
    body: formData,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new AdminApiError(
      res.status,
      String(data?.message ?? data?.detail ?? `Tải lên nhiều ảnh thất bại (${res.status})`),
    );
  }
  return data as T;
}

export async function adminReplaceMedia<T = Record<string, unknown>>(
  assetId: string,
  formData: FormData,
): Promise<T> {
  const res = await fetch(`/api/admin?path=${encodeURIComponent(`media/${assetId}/replace`)}`, {
    method: "POST",
    cache: "no-store",
    credentials: "same-origin",
    body: formData,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new AdminApiError(
      res.status,
      String(data?.message ?? data?.detail ?? `Thay thế ảnh thất bại (${res.status})`),
    );
  }
  return data as T;
}

export function adminMediaPreviewUrl(
  assetId: string,
  variant: "thumbnail" | "card" | "hero" = "card",
  version = 1,
): string {
  return `/api/admin?path=${encodeURIComponent(`media/${assetId}/preview`)}&variant=${variant}&v=${version}`;
}

export function adminTravelPackDownloadUrl(orderId: string): string {
  return `/api/admin?path=${encodeURIComponent(`documents/${orderId}/travel-pack`)}`;
}
