import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import {
  buildBackendHeaders,
  CLOUD_BACKEND_TIMEOUT_MS,
  isSecureOrigin,
  resolveRequestBackend,
  resolveRequestOrigin,
  type ResolvedBackendConfig,
} from "@/lib/backend-origin";

export const maxDuration = 60;

const ADMIN_ACCESS = "adora_admin_access";
const ADMIN_REFRESH = "adora_admin_refresh";
const NO_STORE = { "Cache-Control": "no-store" };

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const ROLE_CODE_RE = /^[a-z][a-z0-9_]{2,40}$/;
const SETTING_KEY_RE = /^[a-z][a-z0-9_.]{2,80}$/;

function resolveOrigin(request: Request): {
  config: ResolvedBackendConfig;
  target: string;
  origin: string;
} {
  const config = resolveRequestBackend(request);
  return { config, target: config.origin, origin: resolveRequestOrigin(request) };
}

function adminCookieOptions(origin: string) {
  return { httpOnly: true, secure: isSecureOrigin(origin), sameSite: "strict" as const, path: "/api/admin" };
}

function fail(status: number, message: string) {
  return NextResponse.json({ message }, { status, headers: NO_STORE });
}

function resolveAllowedAdminPath(rawPath: string): string | null {
  const cleaned = rawPath.replace(/^\/+/, "").replace(/\/+$/, "");
  if (!cleaned || cleaned.includes("..") || cleaned.includes("\\")) return null;
  const segs = cleaned.split("/");

  // Exact static allowlist
  const staticPaths = new Set([
    "overview",
    "customers",
    "staff",
    "roles",
    "knowledge/catalog",
    "knowledge/coverage",
    "knowledge/pilot-places",
    "knowledge/entries",
    "knowledge/publications",
    "knowledge/publish",
    "media",
    "media/status",
    "media/check-storage",
    "media/entities",
    "media/upload",
    "media/upload-batch",
    "sources",
    "transport/templates",
    "accommodation/areas",
    "ai/overview",
    "ai/configs",
    "journeys",
    "services",
    "orders",
    "payments",
    "payments/sepay",
    "payments/sepay/summary",
    "payments/sepay/history-check",
    "documents",
    "email/overview",
    "email/messages",
    "email/templates",
    "audit",
    "settings",
  ]);
  if (staticPaths.has(cleaned)) return `/api/v1/admin/${cleaned}`;

  // Dynamic allowlisted patterns
  const [s0 = "", s1 = "", s2 = "", s3 = ""] = segs;
  if (s0 === "customers" && segs.length === 2 && UUID_RE.test(s1)) {
    return `/api/v1/admin/customers/${s1}`;
  }
  if (
    s0 === "customers" &&
    segs.length === 3 &&
    UUID_RE.test(s1) &&
    (s2 === "status" || s2 === "revoke-sessions")
  ) {
    return `/api/v1/admin/customers/${s1}/${s2}`;
  }
  if (
    s0 === "staff" &&
    segs.length === 3 &&
    UUID_RE.test(s1) &&
    (s2 === "roles" || s2 === "status" || s2 === "revoke-sessions")
  ) {
    return `/api/v1/admin/staff/${s1}/${s2}`;
  }
  if (s0 === "roles" && segs.length === 2 && ROLE_CODE_RE.test(s1)) {
    return `/api/v1/admin/roles/${s1}`;
  }
  if (s0 === "knowledge" && s1 === "entries" && segs.length === 3 && UUID_RE.test(s2)) {
    return `/api/v1/admin/knowledge/entries/${s2}`;
  }
  if (
    s0 === "knowledge" &&
    s1 === "entries" &&
    segs.length === 4 &&
    UUID_RE.test(s2) &&
    (s3 === "submit" || s3 === "review")
  ) {
    return `/api/v1/admin/knowledge/entries/${s2}/${s3}`;
  }
  if (
    s0 === "knowledge" &&
    s1 === "publications" &&
    segs.length === 4 &&
    /^\d+$/.test(s2) &&
    s3 === "rollback"
  ) {
    return `/api/v1/admin/knowledge/publications/${s2}/rollback`;
  }
  if (s0 === "media" && segs.length === 2 && UUID_RE.test(s1)) {
    return `/api/v1/admin/media/${s1}`;
  }
  if (
    s0 === "media" &&
    segs.length === 3 &&
    UUID_RE.test(s1) &&
    (s2 === "transition" || s2 === "preview" || s2 === "replace" || s2 === "revisions")
  ) {
    return `/api/v1/admin/media/${s1}/${s2}`;
  }
  if (s0 === "sources" && segs.length === 2 && UUID_RE.test(s1)) {
    return `/api/v1/admin/sources/${s1}`;
  }
  if (
    s0 === "transport" &&
    s1 === "templates" &&
    segs.length === 4 &&
    UUID_RE.test(s2) &&
    s3 === "transition"
  ) {
    return `/api/v1/admin/transport/templates/${s2}/transition`;
  }
  if (
    s0 === "accommodation" &&
    s1 === "areas" &&
    segs.length === 4 &&
    UUID_RE.test(s2) &&
    s3 === "transition"
  ) {
    return `/api/v1/admin/accommodation/areas/${s2}/transition`;
  }
  if (
    s0 === "ai" &&
    s1 === "configs" &&
    segs.length === 4 &&
    UUID_RE.test(s2) &&
    s3 === "activate"
  ) {
    return `/api/v1/admin/ai/configs/${s2}/activate`;
  }
  if (
    s0 === "services" &&
    segs.length === 3 &&
    UUID_RE.test(s1) &&
    s2 === "transition"
  ) {
    return `/api/v1/admin/services/${s1}/transition`;
  }
  if (
    s0 === "orders" &&
    segs.length === 3 &&
    UUID_RE.test(s1) &&
    s2 === "cancel"
  ) {
    return `/api/v1/admin/orders/${s1}/cancel`;
  }
  if (
    s0 === "payments" && s1 === "sepay" && segs.length === 4 &&
    /^[1-9][0-9]{0,18}$/.test(s2) && ["reconcile", "resolve", "documents"].includes(s3 ?? "")
  ) {
    return `/api/v1/admin/payments/sepay/${s2}/${s3}`;
  }
  if (
    s0 === "documents" &&
    segs.length === 3 &&
    UUID_RE.test(s1) &&
    s2 === "travel-pack"
  ) {
    return `/api/v1/admin/documents/${s1}/travel-pack`;
  }
  if (s0 === "settings" && segs.length === 2 && SETTING_KEY_RE.test(s1)) {
    return `/api/v1/admin/settings/${s1}`;
  }
  if (s0 === "email" && s1 === "messages" && segs.length === 3 && UUID_RE.test(s2)) {
    return `/api/v1/admin/email/messages/${s2}`;
  }
  if (
    s0 === "email" &&
    s1 === "messages" &&
    segs.length === 4 &&
    UUID_RE.test(s2) &&
    (s3 === "retry" || s3 === "reconcile")
  ) {
    return `/api/v1/admin/email/messages/${s2}/${s3}`;
  }
  if (
    s0 === "email" &&
    s1 === "templates" &&
    segs.length === 4 &&
    ROLE_CODE_RE.test(s2) &&
    s3 === "preview"
  ) {
    return `/api/v1/admin/email/templates/${s2}/preview`;
  }

  return null;
}

async function tryRefresh(
  config: ResolvedBackendConfig,
  target: string,
  origin: string,
  refreshToken: string,
): Promise<{ accessToken: string; refreshToken: string; expiresIn: number } | null> {
  const res = await fetch(`${target}/api/v1/admin/auth/refresh`, {
    method: "POST",
    cache: "no-store",
    headers: buildBackendHeaders(config, { "Content-Type": "application/json", Origin: origin }),
    body: JSON.stringify({ refresh_token: refreshToken, client_type: "api" }),
    signal: AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
  });
  if (!res.ok) return null;
  const payload = await res.json();
  if (!payload?.access_token || !payload?.refresh_token) return null;
  return {
    accessToken: String(payload.access_token),
    refreshToken: String(payload.refresh_token),
    expiresIn: Number(payload.expires_in ?? 900),
  };
}

async function handle(request: Request) {
  try {
    const jar = await cookies();
    const { config, target, origin } = resolveOrigin(request);

    if (request.method !== "GET" && request.headers.get("origin") !== origin) {
      return fail(403, "Yêu cầu không hợp lệ.");
    }

    const url = new URL(request.url);
    const rawPath = url.searchParams.get("path") ?? "";
    const apiPath = resolveAllowedAdminPath(rawPath);
    if (!apiPath) {
      return fail(404, "Đường dẫn quản trị không hợp lệ.");
    }

    let access = jar.get(ADMIN_ACCESS)?.value;
    const refresh = jar.get(ADMIN_REFRESH)?.value;
    let rotated: { accessToken: string; refreshToken: string; expiresIn: number } | null = null;

    if (!access && refresh) {
      rotated = await tryRefresh(config, target, origin, refresh);
      if (rotated) access = rotated.accessToken;
    }
    if (!access) {
      return fail(401, "Vui lòng đăng nhập trang quản trị ADORA.");
    }

    const forwardParams = new URLSearchParams();
    url.searchParams.forEach((value, key) => {
      if (key !== "path") forwardParams.append(key, value);
    });
    const qs = forwardParams.toString();
    const upstreamUrl = `${target}${apiPath}${qs ? `?${qs}` : ""}`;

    const isMultipart = (request.headers.get("content-type") ?? "").includes("multipart/form-data");
    const bodyBuffer =
      request.method !== "GET" && request.method !== "HEAD"
        ? await request.arrayBuffer()
        : undefined;
    if (bodyBuffer && bodyBuffer.byteLength > (isMultipart ? 64 * 1024 * 1024 : 256 * 1024)) {
      return fail(413, "Kích thước dữ liệu vượt giới hạn an toàn.");
    }

    const forwardHeaders = (token: string): Record<string, string> => {
      const h: Record<string, string> = buildBackendHeaders(config, {
        Authorization: `Bearer ${token}`,
      });
      const ct = request.headers.get("content-type");
      if (ct) h["Content-Type"] = ct;
      return h;
    };

    const reqTimeoutMs = CLOUD_BACKEND_TIMEOUT_MS;

    let upstream = await fetch(upstreamUrl, {
      method: request.method,
      cache: "no-store",
      redirect: "error",
      headers: forwardHeaders(access),
      body: bodyBuffer,
      signal: AbortSignal.timeout(reqTimeoutMs),
    });

    if (upstream.status === 401 && refresh && !rotated) {
      rotated = await tryRefresh(config, target, origin, refresh);
      if (rotated) {
        access = rotated.accessToken;
        upstream = await fetch(upstreamUrl, {
          method: request.method,
          cache: "no-store",
          redirect: "error",
          headers: forwardHeaders(access),
          body: bodyBuffer,
          signal: AbortSignal.timeout(reqTimeoutMs),
        });
      }
    }

    const attachRotated = (resp: NextResponse) => {
      if (rotated) {
        const opts = adminCookieOptions(origin);
        resp.cookies.set(ADMIN_ACCESS, rotated.accessToken, { ...opts, maxAge: rotated.expiresIn });
        resp.cookies.set(ADMIN_REFRESH, rotated.refreshToken, { ...opts, maxAge: 60 * 60 * 12 });
      }
      return resp;
    };

    if (apiPath.endsWith("/preview") && upstream.ok) {
      const mime = upstream.headers.get("content-type") ?? "";
      if (!["image/webp", "image/jpeg", "image/png"].includes(mime.split(";")[0]!.trim())) {
        return attachRotated(fail(502, "Định dạng ảnh xem trước không hợp lệ."));
      }
      const bytes = await upstream.arrayBuffer();
      const resp = new NextResponse(bytes, {
        status: 200,
        headers: {
          "Content-Type": mime,
          "X-Content-Type-Options": "nosniff",
          "Cache-Control": "private, no-store, must-revalidate",
          "X-Adora-Media-Provider": upstream.headers.get("x-adora-media-provider") ?? "",
          "X-Adora-Media-Version": upstream.headers.get("x-adora-media-version") ?? "",
        },
      });
      return attachRotated(resp);
    }

    if (apiPath.endsWith("/travel-pack") && upstream.ok) {
      const pdf = await upstream.arrayBuffer();
      const resp = new NextResponse(pdf, {
        status: 200,
        headers: {
          ...NO_STORE,
          "Content-Type": "application/pdf",
          "X-Content-Type-Options": "nosniff",
          "Content-Disposition":
            upstream.headers.get("content-disposition") ?? 'attachment; filename="travel-dossier.pdf"',
          "X-Adora-Document-SHA256": upstream.headers.get("x-adora-document-sha256") ?? "",
        },
      });
      return attachRotated(resp);
    }

    const text = await upstream.text();
    let parsed: unknown = null;
    try {
      parsed = text ? JSON.parse(text) : {};
    } catch {
      parsed = { message: text || "Phản hồi không xác định từ máy chủ." };
    }

    if (!upstream.ok) {
      const detail =
        typeof (parsed as { detail?: unknown })?.detail === "string"
          ? (parsed as { detail: string }).detail
          : typeof (parsed as { message?: unknown })?.message === "string"
            ? (parsed as { message: string }).message
            : "Yêu cầu quản trị không thành công.";
      return attachRotated(NextResponse.json({ message: detail, detail }, { status: upstream.status, headers: NO_STORE }));
    }

    return attachRotated(NextResponse.json(parsed, { status: upstream.status, headers: NO_STORE }));
  } catch {
    return fail(503, "Không thể kết nối máy chủ quản trị.");
  }
}

export const GET = handle;
export const POST = handle;
export const PATCH = handle;
export const DELETE = handle;
