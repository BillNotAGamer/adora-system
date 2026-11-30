import { createHash } from "node:crypto";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { loopbackPreviewUrl } from "@/lib/reference-planning";

const ACCESS = "adora_customer_access";
const REFRESH = "adora_customer_refresh";
const NO_STORE = { "Cache-Control": "no-store" };
const UUID_RE = /^[0-9a-f-]{36}$/i;

function fail(status: number, message?: string) {
  return NextResponse.json(
    {
      message:
        message ??
        (status === 401
          ? "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
          : status === 404
            ? "Không tìm thấy dữ liệu thuộc tài khoản của bạn."
            : "Không thể tải hoặc cập nhật dữ liệu tài khoản ADORA."),
    },
    { status, headers: NO_STORE },
  );
}

async function resolveBackend(request: Request) {
  const target = new URL(loopbackPreviewUrl(process.env.ADORA_DEMO_API_BASE_URL)).origin;
  const token = process.env.ADORA_CUSTOMER_LOCAL_ATTESTATION;
  if (!token) throw new Error("Local account runtime not configured");
  const proof = await fetch(`${target}/api/v1/demo-planning/runtime`, {
    cache: "no-store",
    headers: { "X-Adora-Local-Attestation": token },
    signal: AbortSignal.timeout(3000),
  });
  if (!proof.ok || (await proof.json()).local_disposable !== true) {
    throw new Error("Local runtime attestation rejected");
  }
  const url = new URL(request.url);
  url.host = request.headers.get("host") ?? url.host;
  return { target, origin: url.origin };
}

function cookieOptionsFor(origin: string) {
  const parsed = new URL(origin);
  const secure =
    parsed.protocol === "https:" ||
    !["127.0.0.1", "localhost", "[::1]"].includes(parsed.hostname);
  return { httpOnly: true, secure, sameSite: "strict" as const, path: "/api/customer" };
}

async function handle(request: Request) {
  try {
    const jar = await cookies();
    const { target, origin } = await resolveBackend(request);
    if (request.method !== "GET" && request.headers.get("origin") !== origin) {
      return fail(403, "Origin không hợp lệ.");
    }

    const access = jar.get(ACCESS)?.value;
    if (!access) return fail(401);

    const expectedCustomer = request.headers.get("x-adora-expected-customer");
    if (expectedCustomer) {
      const me = await fetch(`${target}/api/v1/auth/me`, {
        cache: "no-store",
        headers: { Authorization: `Bearer ${access}` },
        signal: AbortSignal.timeout(5000),
      });
      if (!me.ok) return fail(401);
      const actual = (await me.json()) as { id?: string };
      if (actual.id !== expectedCustomer) return fail(401);
    }

    const query = new URL(request.url).searchParams;
    const section = query.get("section") ?? "overview";
    const id = query.get("id");
    if (id && !UUID_RE.test(id)) return fail(422, "Mã định danh không hợp lệ.");

    const refresh = jar.get(REFRESH)?.value;
    const currentSessionHash = refresh
      ? createHash("sha256").update(refresh, "utf8").digest("hex")
      : null;

    const upstreamHeaders: Record<string, string> = {
      Authorization: `Bearer ${access}`,
    };
    if (currentSessionHash) {
      upstreamHeaders["X-Adora-Current-Session-Hash"] = currentSessionHash;
    }

    let upstreamPath = "";
    const upstreamMethod = request.method;
    const forwardParams = new URLSearchParams();
    for (const key of ["q", "kind", "status", "type", "limit", "offset"]) {
      const value = query.get(key);
      if (value !== null && value !== "") forwardParams.set(key, value);
    }
    const qs = forwardParams.toString() ? `?${forwardParams.toString()}` : "";

    if (section === "overview" && request.method === "GET") {
      upstreamPath = "/api/v1/account/overview";
    } else if (section === "profile" && (request.method === "GET" || request.method === "PATCH")) {
      upstreamPath = "/api/v1/account/profile";
    } else if (section === "sessions" && request.method === "GET" && !id) {
      upstreamPath = "/api/v1/account/sessions";
    } else if (section === "sessions" && request.method === "DELETE" && id) {
      upstreamPath = `/api/v1/account/sessions/${id}`;
    } else if (section === "revoke-others" && request.method === "POST") {
      upstreamPath = "/api/v1/account/sessions/revoke-others";
    } else if (section === "journeys" && request.method === "GET" && !id) {
      upstreamPath = `/api/v1/account/journeys${qs}`;
    } else if (section === "journeys" && (request.method === "PATCH" || request.method === "DELETE") && id) {
      upstreamPath = `/api/v1/account/journeys/${id}`;
    } else if (section === "conversations" && request.method === "GET") {
      upstreamPath = `/api/v1/account/conversations${qs}`;
    } else if (section === "orders" && request.method === "GET") {
      upstreamPath = `/api/v1/account/orders${qs}`;
    } else if (section === "documents" && request.method === "GET") {
      upstreamPath = `/api/v1/account/documents${qs}`;
    } else {
      return fail(405, "Thao tác tài khoản không được hỗ trợ.");
    }

    let bodyText: string | undefined;
    if (request.method === "PATCH" || request.method === "POST") {
      bodyText = await request.text();
      if (bodyText.length > 8000) return fail(413, "Dữ liệu vượt quá giới hạn.");
      upstreamHeaders["Content-Type"] = "application/json";
    }

    const upstream = await fetch(`${target}${upstreamPath}`, {
      method: upstreamMethod,
      headers: upstreamHeaders,
      body: bodyText,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(10000),
    });

    if (!upstream.ok) return fail(upstream.status);
    if (upstream.status === 204) {
      return new NextResponse(null, { status: 204, headers: NO_STORE });
    }

    const payload = (await upstream.json()) as Record<string, unknown>;
    if (section === "revoke-others" && typeof payload.access_token === "string") {
      const freshAccess = payload.access_token;
      const expiresIn = typeof payload.expires_in === "number" ? payload.expires_in : 900;
      delete payload.access_token;
      const response = NextResponse.json(payload, { status: 200, headers: NO_STORE });
      response.cookies.set(ACCESS, freshAccess, {
        ...cookieOptionsFor(origin),
        maxAge: expiresIn,
      });
      return response;
    }

    return NextResponse.json(payload, { status: upstream.status, headers: NO_STORE });
  } catch {
    return fail(503);
  }
}

export const GET = handle;
export const POST = handle;
export const PATCH = handle;
export const DELETE = handle;
