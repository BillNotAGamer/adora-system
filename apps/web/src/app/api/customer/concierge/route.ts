import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { loopbackPreviewUrl } from "@/lib/reference-planning";

const ACCESS = "adora_customer_access";
const GUEST = "adora_concierge_guest";
const NO_STORE = { "Cache-Control": "no-store" };
const UUID_PATTERN = /^[0-9a-f-]{36}$/i;

function fail(status: number, message?: string) {
  return NextResponse.json(
    {
      message:
        message ??
        (status === 401
          ? "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
          : status === 409
            ? "Cuộc trò chuyện vừa được cập nhật. Đang đồng bộ lại trạng thái mới nhất."
            : status === 429
              ? "Bạn gửi yêu cầu hơi nhanh. Vui lòng đợi vài giây rồi thử lại."
              : "Không thể kết nối dịch vụ ADORA Concierge. Vui lòng thử lại."),
    },
    { status, headers: NO_STORE },
  );
}

async function resolveBackend(request: Request) {
  const target = new URL(loopbackPreviewUrl(process.env.ADORA_DEMO_API_BASE_URL)).origin;
  const token = process.env.ADORA_CUSTOMER_LOCAL_ATTESTATION;
  if (!token) throw new Error("Local concierge runtime not configured");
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

function cookieSecurity(origin: string) {
  const parsed = new URL(origin);
  return parsed.protocol === "https:" || !["127.0.0.1", "localhost", "[::1]"].includes(parsed.hostname);
}

async function handle(request: Request) {
  try {
    const jar = await cookies();
    const { target, origin } = await resolveBackend(request);

    if (request.method !== "GET" && request.headers.get("origin") !== origin) {
      return fail(403, "Origin không hợp lệ.");
    }

    const query = new URL(request.url).searchParams;
    const action = query.get("action") ?? "status";
    const id = query.get("id");
    if (id && !UUID_PATTERN.test(id)) {
      return fail(422, "Mã hội thoại không hợp lệ.");
    }

    const access = jar.get(ACCESS)?.value;
    const guest = jar.get(GUEST)?.value;

    const upstreamHeaders: Record<string, string> = {};
    if (access) upstreamHeaders.Authorization = `Bearer ${access}`;
    if (guest) upstreamHeaders["X-Adora-Concierge-Guest"] = guest;

    // Validate expected customer guard when authenticated mutation is sent
    const expectedCustomer = request.headers.get("x-adora-expected-customer");
    if (expectedCustomer && access) {
      const me = await fetch(`${target}/api/v1/auth/me`, {
        cache: "no-store",
        headers: { Authorization: `Bearer ${access}` },
        signal: AbortSignal.timeout(5000),
      });
      if (!me.ok) return fail(401);
      const profile = (await me.json()) as { id?: string };
      if (profile.id !== expectedCustomer) return fail(401);
    }

    let upstreamPath = "";
    let upstreamMethod = request.method;
    let isStream = false;

    if (action === "status" && request.method === "GET") {
      upstreamPath = "/api/v1/concierge/status";
    } else if (action === "list" && request.method === "GET") {
      upstreamPath = "/api/v1/concierge/conversations";
    } else if (action === "get" && request.method === "GET" && id) {
      upstreamPath = `/api/v1/concierge/conversations/${id}`;
    } else if (action === "create" && request.method === "POST") {
      upstreamPath = "/api/v1/concierge/conversations";
    } else if (action === "consent" && request.method === "POST" && id) {
      upstreamPath = `/api/v1/concierge/conversations/${id}/consent`;
    } else if (action === "message" && request.method === "POST" && id) {
      upstreamPath = `/api/v1/concierge/conversations/${id}/messages`;
    } else if (action === "stream" && request.method === "POST" && id) {
      upstreamPath = `/api/v1/concierge/conversations/${id}/messages/stream`;
      isStream = true;
    } else if (action === "attach" && request.method === "POST" && id) {
      if (!access) return fail(401);
      upstreamPath = `/api/v1/concierge/conversations/${id}/attach`;
    } else if (action === "save-journey" && request.method === "POST" && id) {
      if (!access) return fail(401);
      upstreamPath = `/api/v1/concierge/conversations/${id}/save-journey`;
    } else if (action === "delete" && request.method === "DELETE" && id) {
      upstreamPath = `/api/v1/concierge/conversations/${id}`;
      upstreamMethod = "DELETE";
    } else {
      return fail(405, "Thao tác không được hỗ trợ.");
    }

    let bodyText: string | undefined;
    if (upstreamMethod === "POST") {
      bodyText = await request.text();
      if (bodyText.length > 8000) return fail(413, "Nội dung vượt quá giới hạn cho phép.");
      upstreamHeaders["Content-Type"] = "application/json";
    }

    const upstream = await fetch(`${target}${upstreamPath}`, {
      method: upstreamMethod,
      headers: upstreamHeaders,
      body: bodyText,
      cache: "no-store",
      redirect: "error",
      signal: isStream ? request.signal : AbortSignal.timeout(25000),
    });

    if (!upstream.ok) {
      return fail(upstream.status);
    }

    if (isStream) {
      if (!upstream.body) return fail(502);
      return new NextResponse(upstream.body, {
        status: 200,
        headers: {
          ...NO_STORE,
          "Content-Type": "text/event-stream; charset=utf-8",
          "X-Accel-Buffering": "no",
        },
      });
    }

    if (upstream.status === 204) {
      return new NextResponse(null, { status: 204, headers: NO_STORE });
    }

    const payload = (await upstream.json()) as Record<string, unknown>;
    let issuedGuestToken: string | null = null;
    if (action === "create" && typeof payload.guest_token === "string" && payload.guest_token) {
      issuedGuestToken = payload.guest_token;
    }
    if ("guest_token" in payload) {
      payload.guest_token = null;
    }

    const response = NextResponse.json(payload, {
      status: upstream.status,
      headers: NO_STORE,
    });

    const secure = cookieSecurity(origin);
    const guestCookieOptions = {
      httpOnly: true,
      secure,
      sameSite: "strict" as const,
      path: "/api/customer/concierge",
    };

    if (issuedGuestToken) {
      response.cookies.set(GUEST, issuedGuestToken, {
        ...guestCookieOptions,
        maxAge: 86400 * 7,
      });
    } else if (action === "attach") {
      // Clear anonymous cookie once ownership is attached to an authenticated account
      response.cookies.set(GUEST, "", {
        ...guestCookieOptions,
        maxAge: 0,
      });
    }

    return response;
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      return fail(499, "Yêu cầu đã được huỷ.");
    }
    return fail(503);
  }
}

export const GET = handle;
export const POST = handle;
export const DELETE = handle;
