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

export const ADMIN_PAGE_TITLES = {
  "/admin": "Tổng quan",
  "/admin/customers": "Khách hàng",
  "/admin/staff": "Nhân sự",
  "/admin/roles": "Vai trò & Quyền",
  "/admin/knowledge": "Kho tri thức",
  "/admin/content": "Nội dung điểm đến",
  "/admin/media": "Thư viện ảnh",
  "/admin/sources": "Nguồn dữ liệu",
  "/admin/transport": "Di chuyển mẫu",
  "/admin/accommodation": "Khu vực lưu trú",
  "/admin/ai": "AI & Giới hạn",
  "/admin/journeys": "Hành trình",
  "/admin/services": "Dịch vụ",
  "/admin/orders": "Đơn hàng",
  "/admin/payments": "Thanh toán",
  "/admin/documents": "Hồ sơ PDF",
  "/admin/email": "Email giao dịch",
  "/admin/audit": "Nhật ký kiểm toán",
  "/admin/settings": "Cài đặt",
} as const;

export const ROLE_LABELS: Record<string, string> = {
  super_admin: "Quản trị cấp cao",
  operations_manager: "Quản lý vận hành",
  content_editor: "Biên tập viên",
  customer_support: "Hỗ trợ khách hàng",
  traveler: "Khách hàng",
};

export const ROLE_DESCRIPTIONS: Record<string, string> = {
  super_admin: "Toàn quyền quản trị hệ thống, nhân sự, phân quyền và cấu hình an toàn.",
  operations_manager: "Điều hành nội dung, duyệt xuất bản, vận hành khách hàng, đơn hàng và AI.",
  content_editor: "Biên tập bản nháp tri thức, ảnh, nguồn dữ liệu, di chuyển và khu vực lưu trú.",
  customer_support: "Hỗ trợ khách hàng, thu hồi phiên đăng nhập, tra cứu đơn hàng và hành trình.",
};

export const PERMISSION_LABELS: Record<string, string> = {
  "customers.read": "Xem khách hàng",
  "customers.manage": "Khóa/mở khách hàng",
  "sessions.revoke": "Thu hồi phiên",
  "staff.read": "Xem nhân sự",
  "staff.manage": "Quản lý nhân sự",
  "roles.manage": "Sửa vai trò",
  "knowledge.read": "Xem tri thức",
  "knowledge.edit": "Biên tập tri thức",
  "knowledge.publish": "Xuất bản tri thức",
  "media.manage": "Quản lý ảnh",
  "sources.manage": "Quản lý nguồn",
  "transport.manage": "Quản lý di chuyển",
  "accommodation.manage": "Quản lý lưu trú",
  "ai.read": "Xem AI",
  "ai.manage": "Cấu hình AI",
  "journeys.read": "Xem hành trình",
  "services.manage": "Quản lý dịch vụ",
  "orders.read": "Xem đơn hàng",
  "orders.manage": "Hủy đơn chờ",
  "payments.read": "Xem thanh toán",
  "payments.reconcile": "Đối soát thanh toán",
  "documents.read": "Xem hồ sơ PDF",
  "documents.download": "Tải hồ sơ PDF",
  "email.read": "Xem email",
  "email.manage": "Đối soát email",
  "email.retry": "Gửi lại email",
  "audit.read": "Xem nhật ký",
  "settings.read": "Xem cài đặt",
  "settings.manage": "Sửa cài đặt",
};

export const STATUS_LABELS: Record<string, string> = {
  active: "Đang hoạt động",
  published: "Đã xuất bản",
  approved: "Đã duyệt",
  in_review: "Chờ duyệt",
  under_review: "Đang rà soát",
  draft: "Bản nháp",
  rejected: "Bị từ chối",
  archived: "Đã lưu trữ",
  superseded: "Đã thay thế",
  withdrawn: "Đã gỡ",
  suspended: "Đã tạm khóa",
  pending_payment: "Chờ thanh toán",
  paid: "Đã nhận VietQR",
  paid_demo: "Đã thanh toán mô phỏng",
  manual_review: "Đang đối soát",
  cancelled: "Đã hủy",
  succeeded_demo: "Thành công mô phỏng",
  success: "Thành công",
  verified: "Đã xác minh",
  delivered: "Đã giao",
  provider_accepted: "Đã tiếp nhận",
  processing: "Đang xử lý",
  pending: "Đang chờ",
  ready: "Sẵn sàng",
  retry_scheduled: "Chờ thử lại",
  uncertain_delivery: "Chưa rõ kết quả",
  failed: "Thất bại",
  declined: "Bị từ chối",
  restricted: "Bị hạn chế",
  timeout: "Quá thời gian",
  expired: "Đã hết hạn",
  unknown: "Chưa rõ",
  neutral: "Chưa rõ",
};

/** Simulated payment attempt outcomes. */
export const OUTCOME_LABELS: Record<string, string> = {
  success: "Thành công",
  declined: "Bị từ chối",
  cancelled: "Đã hủy",
  timeout: "Quá thời gian",
};

/** Workflow transition verbs; the keys are the API `action` values. */
export const ACTION_LABELS: Record<string, string> = {
  submit: "Gửi duyệt",
  approve: "Phê duyệt",
  publish: "Xuất bản",
  reject: "Từ chối",
  archive: "Lưu trữ",
  withdraw: "Gỡ hiển thị",
};

const AUDIT_ACTION_LABELS: Record<string, string> = {
  "admin.ai_config.activated": "Kích hoạt cấu hình AI",
  "admin.ai_config.created": "Tạo cấu hình AI",
  "admin.customer.active": "Mở khóa khách hàng",
  "admin.customer.suspended": "Tạm khóa khách hàng",
  "admin.customer.sessions_revoked": "Thu hồi phiên khách",
  "admin.staff.active": "Kích hoạt nhân sự",
  "admin.staff.suspended": "Tạm khóa nhân sự",
  "admin.staff.sessions_revoked": "Thu hồi phiên nhân sự",
  "admin.staff.created": "Tạo nhân sự",
  "admin.staff.roles_updated": "Đổi vai trò nhân sự",
  "admin.role.updated": "Sửa quyền vai trò",
  "admin.document.travel_pack_downloaded": "Tải hồ sơ PDF",
  "admin.email.reconciled": "Đối soát email",
  "admin.email.retry_requested": "Gửi lại email",
  "admin.order.cancelled": "Hủy đơn hàng",
  "admin.payments.sepay.reconciled": "Đối soát VietQR",
  "admin.payments.sepay.resolved": "Ghi kết quả xử lý VietQR",
  "admin.payments.sepay.history_checked": "So với lịch sử SePay",
  "admin.service_catalog.created": "Tạo phiên bản dịch vụ",
  "admin.setting.updated": "Sửa cài đặt",
  "cms.accommodation_draft_created": "Tạo nháp lưu trú",
  "cms.transport_draft_created": "Tạo nháp di chuyển",
  "cms.editorial_draft_created": "Tạo bản nháp",
  "cms.editorial_draft_updated": "Sửa bản nháp",
  "cms.editorial_submitted": "Gửi duyệt bản nháp",
  "cms.editorial_approved": "Duyệt bản nháp",
  "cms.editorial_rejected": "Từ chối bản nháp",
  "cms.editorial_rejectd": "Từ chối bản nháp",
  "cms.catalog_published": "Xuất bản nội dung",
  "cms.catalog_rolled_back": "Khôi phục phiên bản",
  "cms.media_uploaded": "Tải ảnh lên",
  "cms.media_replaced": "Thay ảnh",
  "cms.media_metadata_updated": "Sửa thông tin ảnh",
  "cms.media_storage_checked": "Kiểm tra lưu trữ",
  "cms.source_governance_updated": "Sửa quyền nguồn",
  "commerce.sepay.conflicting_duplicate": "Giao dịch VietQR trùng",
};

const AUDIT_ACTION_FAMILIES: Array<[prefix: string, noun: string]> = [
  ["admin.service_catalog.", "dịch vụ"],
  ["cms.accommodation_", "khu lưu trú"],
  ["cms.transport_", "tuyến mẫu"],
  ["cms.media_", "ảnh"],
];

export const ENTITY_LABELS: Record<string, string> = {
  admin_ai_config: "Cấu hình AI",
  admin_auth: "Đăng nhập quản trị",
  admin_role: "Vai trò",
  atelier_session: "Hành trình",
  auth_action_token: "Liên kết xác thực",
  cms_accommodation_area: "Khu vực lưu trú",
  cms_catalog_publication: "Bản xuất bản",
  cms_editorial_entry: "Bản biên tập",
  cms_media_asset: "Ảnh",
  cms_source_governance: "Nguồn dữ liệu",
  cms_transport_template: "Tuyến di chuyển mẫu",
  customer_account: "Tài khoản khách",
  email_otp_challenge: "Mã OTP",
  email_outbox_message: "Email",
  media_storage: "Kho ảnh",
  refresh_session: "Phiên đăng nhập",
  service_bank_transfer: "Giao dịch VietQR",
  service_catalog_version: "Phiên bản dịch vụ",
  service_order: "Đơn hàng",
  staff_account: "Tài khoản nhân sự",
  system_setting: "Cài đặt",
  travel_dossier: "Hồ sơ PDF",
  user: "Tài khoản",
};

export const CLUSTER_LABELS: Record<string, string> = {
  dalat: "Đà Lạt",
  "da-lat": "Đà Lạt",
  hanoi: "Hà Nội",
  "ha-noi": "Hà Nội",
  danang: "Đà Nẵng",
  hoian: "Hội An",
  "hoi-an": "Hội An",
  "danang-hoian": "Đà Nẵng – Hội An",
  "da-nang-hoi-an": "Đà Nẵng – Hội An",
  "sa-pa": "Sa Pa",
  "phu-quoc": "Phú Quốc",
};

export const SETTING_LABELS: Record<string, { name: string; description: string }> = {
  "operations.maintenance_banner": {
    name: "Thông báo bảo trì",
    description: "Thông báo chỉ hiển thị trong trang quản trị, không ảnh hưởng khách hàng.",
  },
  "cms.require_distinct_reviewer": {
    name: "Người duyệt riêng",
    description: "Người duyệt xuất bản phải khác tác giả bản nháp.",
  },
  "ai.runtime_kill_switch": {
    name: "Tắt AI khẩn cấp",
    description: "Trợ lý ADORA chỉ trả lời bằng dữ liệu nội bộ. Công tắc này không bao giờ bật AI bên ngoài.",
  },
  "email.delivery_boundary": {
    name: "Phạm vi gửi email",
    description: "Cấu hình gửi email được đặt khi triển khai.",
  },
  "commerce.demo_boundary": {
    name: "Chế độ thanh toán",
    description: "Cấu hình thanh toán được đặt khi triển khai, không đổi được từ trang quản trị.",
  },
  "privacy.external_ai_allowlist": {
    name: "Dữ liệu gửi AI",
    description: "Chặn thông tin cá nhân và dữ liệu nguồn thô gửi sang dịch vụ AI.",
  },
};

/** The running delivery state reported by the backend, never a guess when it is unknown. */
export const EMAIL_PROFILE_LABELS: Record<string, string> = {
  operational: "Đang gửi thật qua Brevo",
  controlled_live_test: "Gửi thử qua Brevo (có giới hạn)",
  brevo: "Đã nối Brevo, chưa bật gửi",
  local_sink: "Lưu nội bộ, chưa gửi đến hộp thư thật",
  disabled: "Đã tắt",
};

export const COMMERCE_MODE_LABELS: Record<string, string> = {
  sepay_commercial: "VietQR thu tiền thật",
  "isolated-demo-payment-v1": "Mô phỏng, không thu tiền",
};

export const SETTING_CATEGORY_LABELS: Record<string, string> = {
  editable: "Chỉnh được",
  readonly_deployment: "Theo triển khai",
  security_critical: "Bảo mật",
};

export function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? "Trạng thái khác";
}

export function roleLabel(code: string, fallback = "Vai trò khác"): string {
  return ROLE_LABELS[code] ?? fallback;
}

export function permissionLabel(key: string): string {
  return PERMISSION_LABELS[key] ?? "Quyền khác";
}

/** Accepts both `dalat` and `cluster:dalat`; unknown identifiers are returned unchanged. */
export function clusterLabel(value: string | null | undefined): string {
  if (!value) return "—";
  return CLUSTER_LABELS[value.replace(/^cluster:/, "")] ?? value;
}

export function entityLabel(entityType: string): string {
  return ENTITY_LABELS[entityType] ?? "Đối tượng khác";
}

/** An unmapped action keeps its code so that an audit record never loses its identity. */
export function auditActionLabel(action: string): string {
  const known = AUDIT_ACTION_LABELS[action];
  if (known) return known;
  for (const [prefix, noun] of AUDIT_ACTION_FAMILIES) {
    if (!action.startsWith(prefix)) continue;
    const verb = ACTION_LABELS[action.slice(prefix.length)];
    if (verb) return `${verb} ${noun}`;
  }
  return action;
}

export const STATUS_TONE_MAP: Record<string, "success" | "warn" | "danger" | "neutral" | "info"> = {
  active: "success",
  published: "success",
  paid_demo: "success",
  succeeded_demo: "success",
  success: "success",
  paid: "success",
  ready: "success",
  verified: "success",
  delivered: "success",
  provider_accepted: "info",
  approved: "info",
  processing: "info",
  in_review: "warn",
  under_review: "warn",
  pending_payment: "warn",
  manual_review: "warn",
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

let adminRecovery: Promise<boolean> | null = null;

/**
 * Several panels load at once, and only the first may spend the single-use refresh token when the
 * short access token runs out. The others wait here for that renewed session instead of failing.
 */
function recoverAdminSession(): Promise<boolean> {
  adminRecovery ??= new Promise((resolve) => setTimeout(resolve, 300))
    .then(fetchAdminSession)
    .then((session) => session.authenticated)
    .catch(() => false)
    .finally(() => {
      adminRecovery = null;
    });
  return adminRecovery;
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
  let res = await fetch(`/api/admin?${params.toString()}`, init);
  if (res.status === 401 && (await recoverAdminSession())) {
    // A 401 means nothing was executed, so repeating the request once is safe.
    res = await fetch(`/api/admin?${params.toString()}`, init);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new AdminApiError(
      res.status,
      String(data?.message ?? data?.detail ?? "Không thể hoàn tất thao tác. Thử lại sau."),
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
      String(data?.message ?? data?.detail ?? "Không thể tải ảnh lên. Kiểm tra tệp rồi thử lại."),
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
      String(data?.message ?? data?.detail ?? "Không thể tải lô ảnh lên. Kiểm tra tệp rồi thử lại."),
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
      String(data?.message ?? data?.detail ?? "Không thể thay ảnh. Kiểm tra tệp rồi thử lại."),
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
