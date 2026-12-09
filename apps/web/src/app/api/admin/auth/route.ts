import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import {
  buildBackendHeaders,
  CLOUD_BACKEND_TIMEOUT_MS,
  isSecureOrigin,
  resolveBackendConfig,
  resolveRequestOrigin,
  type ResolvedBackendConfig,
} from "@/lib/backend-origin";

export const maxDuration = 60;

const ADMIN_ACCESS = "adora_admin_access";
const ADMIN_REFRESH = "adora_admin_refresh";
const NO_STORE = { "Cache-Control": "no-store" };

function resolveOrigin(request: Request): {
  config: ResolvedBackendConfig;
  target: string;
  origin: string;
} {
  const config = resolveBackendConfig();
  return { config, target: config.origin, origin: resolveRequestOrigin(request) };
}

function adminCookieOptions(origin: string) {
  return { httpOnly: true, secure: isSecureOrigin(origin), sameSite: "strict" as const, path: "/api/admin" };
}

function errorResponse(status: number, message: string) {
  return NextResponse.json({ message }, { status, headers: NO_STORE });
}

async function parseErrorDetail(upstream: Response, fallback: string): Promise<string> {
  try {
    const data = await upstream.json();
    if (typeof data?.detail === "string" && data.detail.trim()) return data.detail;
    if (typeof data?.message === "string" && data.message.trim()) return data.message;
  } catch {
    // ignore parse failure
  }
  return fallback;
}

function normalizeStaff(raw: unknown) {
  if (!raw || typeof raw !== "object") return null;
  const r = raw as Record<string, unknown>;
  const roles = Array.isArray(r.roles)
    ? r.roles
    : Array.isArray(r.admin_roles)
      ? r.admin_roles
      : [];
  const permissions = Array.isArray(r.permissions) ? r.permissions : [];
  return {
    id: String(r.id ?? ""),
    email: String(r.email ?? ""),
    display_name: String(r.display_name ?? ""),
    status: String(r.status ?? "active"),
    roles: roles.map(String),
    permissions: permissions.map(String),
  };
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
    headers: buildBackendHeaders(config, {
      "Content-Type": "application/json",
      Origin: origin,
    }),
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

export async function GET(request: Request) {
  try {
    const jar = await cookies();
    const { config, target, origin } = resolveOrigin(request);
    let access = jar.get(ADMIN_ACCESS)?.value;
    const refresh = jar.get(ADMIN_REFRESH)?.value;
    let rotated: { accessToken: string; refreshToken: string; expiresIn: number } | null = null;

    if (!access && refresh) {
      rotated = await tryRefresh(config, target, origin, refresh);
      if (rotated) access = rotated.accessToken;
    }

    if (!access) {
      return NextResponse.json({ authenticated: false, staff: null }, { status: 200, headers: NO_STORE });
    }

    let upstream = await fetch(`${target}/api/v1/admin/auth/me`, {
      cache: "no-store",
      headers: buildBackendHeaders(config, { Authorization: `Bearer ${access}` }),
      signal: AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
    });

    if (upstream.status === 401 && refresh && !rotated) {
      rotated = await tryRefresh(config, target, origin, refresh);
      if (rotated) {
        access = rotated.accessToken;
        upstream = await fetch(`${target}/api/v1/admin/auth/me`, {
          cache: "no-store",
          headers: buildBackendHeaders(config, { Authorization: `Bearer ${access}` }),
          signal: AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
        });
      }
    }

    if (!upstream.ok) {
      const resp = NextResponse.json(
        { authenticated: false, staff: null },
        { status: 200, headers: NO_STORE },
      );
      if (upstream.status === 401 || upstream.status === 403) {
        resp.cookies.delete({ name: ADMIN_ACCESS, path: "/api/admin" });
        resp.cookies.delete({ name: ADMIN_REFRESH, path: "/api/admin" });
      }
      return resp;
    }

    const staff = normalizeStaff(await upstream.json());
    const resp = NextResponse.json({ authenticated: true, staff }, { status: 200, headers: NO_STORE });
    if (rotated) {
      const opts = adminCookieOptions(origin);
      resp.cookies.set(ADMIN_ACCESS, rotated.accessToken, { ...opts, maxAge: rotated.expiresIn });
      resp.cookies.set(ADMIN_REFRESH, rotated.refreshToken, { ...opts, maxAge: 60 * 60 * 12 });
    }
    return resp;
  } catch {
    return errorResponse(503, "Không thể kết nối máy chủ quản trị.");
  }
}

export async function POST(request: Request) {
  try {
    const jar = await cookies();
    const { config, target, origin } = resolveOrigin(request);
    if (request.headers.get("origin") !== origin) {
      return errorResponse(403, "Yêu cầu khác nguồn không được phép.");
    }

    const action = new URL(request.url).searchParams.get("action") ?? "login";
    const opts = adminCookieOptions(origin);

    if (action === "login") {
      const rawBody = await request.text();
      if (rawBody.length > 4096) return errorResponse(413, "Dữ liệu đăng nhập vượt giới hạn.");
      let parsedBody: Record<string, unknown> = {};
      try {
        parsedBody = JSON.parse(rawBody);
      } catch {
        return errorResponse(422, "Dữ liệu đăng nhập không hợp lệ.");
      }
      const upstream = await fetch(`${target}/api/v1/admin/auth/login`, {
        method: "POST",
        cache: "no-store",
        headers: buildBackendHeaders(config, {
          "Content-Type": "application/json",
          "User-Agent": request.headers.get("user-agent") ?? "",
        }),
        body: JSON.stringify({
          email: parsedBody.email,
          password: parsedBody.password,
          client_type: "api",
        }),
        signal: AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
      });
      if (!upstream.ok) {
        const msg = await parseErrorDetail(
          upstream,
          "Thông tin đăng nhập quản trị không hợp lệ hoặc tài khoản không có quyền.",
        );
        return errorResponse(upstream.status, msg);
      }
      const data = await upstream.json();
      const resp = NextResponse.json(
        {
          authenticated: true,
          staff: normalizeStaff(data.staff),
        },
        { status: 200, headers: NO_STORE },
      );
      resp.cookies.set(ADMIN_ACCESS, String(data.access_token), {
        ...opts,
        maxAge: Number(data.expires_in ?? 900),
      });
      if (typeof data.refresh_token === "string" && data.refresh_token.length > 0) {
        resp.cookies.set(ADMIN_REFRESH, data.refresh_token, {
          ...opts,
          maxAge: 60 * 60 * 12,
        });
      }
      return resp;
    }

    if (action === "refresh") {
      const refreshToken = jar.get(ADMIN_REFRESH)?.value;
      if (!refreshToken) return errorResponse(401, "Phiên quản trị đã hết hạn.");
      const rotated = await tryRefresh(config, target, origin, refreshToken);
      if (!rotated) {
        const resp = errorResponse(401, "Không thể làm mới phiên quản trị.");
        resp.cookies.delete({ name: ADMIN_ACCESS, path: "/api/admin" });
        resp.cookies.delete({ name: ADMIN_REFRESH, path: "/api/admin" });
        return resp;
      }
      const resp = NextResponse.json({ refreshed: true }, { status: 200, headers: NO_STORE });
      resp.cookies.set(ADMIN_ACCESS, rotated.accessToken, { ...opts, maxAge: rotated.expiresIn });
      resp.cookies.set(ADMIN_REFRESH, rotated.refreshToken, { ...opts, maxAge: 60 * 60 * 12 });
      return resp;
    }

    if (action === "logout") {
      const refreshToken = jar.get(ADMIN_REFRESH)?.value;
      if (refreshToken) {
        await fetch(`${target}/api/v1/admin/auth/logout`, {
          method: "POST",
          cache: "no-store",
          headers: buildBackendHeaders(config, { "Content-Type": "application/json", Origin: origin }),
          body: JSON.stringify({ refresh_token: refreshToken }),
          signal: AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
        }).catch(() => undefined);
      }
      const resp = NextResponse.json({ authenticated: false }, { status: 200, headers: NO_STORE });
      resp.cookies.delete({ name: ADMIN_ACCESS, path: "/api/admin" });
      resp.cookies.delete({ name: ADMIN_REFRESH, path: "/api/admin" });
      return resp;
    }

    return errorResponse(405, "Hành động xác thực không được hỗ trợ.");
  } catch {
    return errorResponse(503, "Không thể hoàn tất yêu cầu xác thực quản trị.");
  }
}
