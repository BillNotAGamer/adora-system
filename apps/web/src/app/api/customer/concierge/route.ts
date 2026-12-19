import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import {
  buildBackendHeaders,
  CLOUD_BACKEND_TIMEOUT_MS,
  isSecureOrigin,
  verifyAttestedBackend,
} from "@/lib/backend-origin";

export const maxDuration = 60;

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
            ? "Cuộc trò chuyện vừa được cập nhật. Đang tải lại."
            : status === 429
              ? "Bạn gửi yêu cầu hơi nhanh. Vui lòng đợi vài giây rồi thử lại."
              : "Chưa kết nối được Trợ lý ADORA. Vui lòng thử lại."),
    },
    { status, headers: NO_STORE },
  );
}

async function resolveBackend(request: Request) {
  return verifyAttestedBackend(request);
}

function cookieSecurity(origin: string) {
  return isSecureOrigin(origin);
}

interface GuestTokenBag {
  latest: string | null;
  byId: Record<string, string>;
}

function parseGuestBag(raw?: string): GuestTokenBag {
  if (!raw) return { latest: null, byId: {} };
  if (raw.startsWith("{")) {
    try {
      const parsed = JSON.parse(raw) as { latest?: unknown; byId?: unknown };
      const byId: Record<string, string> = {};
      if (parsed.byId && typeof parsed.byId === "object") {
        for (const [k, v] of Object.entries(parsed.byId as Record<string, unknown>)) {
          if (UUID_PATTERN.test(k) && typeof v === "string" && v.length > 0 && v.length <= 200) {
            byId[k] = v;
          }
        }
      }
      const latest = typeof parsed.latest === "string" && parsed.latest.length > 0 ? parsed.latest : null;
      return { latest, byId };
    } catch {
      return { latest: null, byId: {} };
    }
  }
  return { latest: raw, byId: {} };
}

function serializeGuestBag(bag: GuestTokenBag): string {
  const entries = Object.entries(bag.byId).slice(-8);
  return JSON.stringify({
    latest: bag.latest,
    byId: Object.fromEntries(entries),
  });
}

async function handle(request: Request) {
  try {
    const jar = await cookies();
    const { config, target, origin } = await resolveBackend(request);

    if (request.method !== "GET" && request.headers.get("origin") !== origin) {
      return fail(403, "Yêu cầu không hợp lệ.");
    }

    const query = new URL(request.url).searchParams;
    const action = query.get("action") ?? "status";
    const id = query.get("id");
    if (id && !UUID_PATTERN.test(id)) {
      return fail(422, "Mã hội thoại không hợp lệ.");
    }

    const access = jar.get(ACCESS)?.value;
    const guestBag = parseGuestBag(jar.get(GUEST)?.value);
    const guest = (id ? guestBag.byId[id] : undefined) ?? guestBag.latest;

    const upstreamHeaders: Record<string, string> = buildBackendHeaders(config);
    if (access) upstreamHeaders.Authorization = `Bearer ${access}`;
    if (guest) upstreamHeaders["X-Adora-Concierge-Guest"] = guest;

    // Validate expected customer guard when authenticated mutation is sent
    const expectedCustomer = request.headers.get("x-adora-expected-customer");
    if (expectedCustomer && access) {
      const me = await fetch(`${target}/api/v1/auth/me`, {
        cache: "no-store",
        headers: buildBackendHeaders(config, { Authorization: `Bearer ${access}` }),
        signal: AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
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
    } else if (action === "destinations" && request.method === "GET") {
      upstreamPath = "/api/v1/concierge/destinations";
    } else if (action === "media" && request.method === "GET" && id) {
      const rawVariant = query.get("variant") ?? "card";
      const safeVariant =
        rawVariant === "thumbnail" || rawVariant === "card" || rawVariant === "hero"
          ? rawVariant
          : "card";
      const rawVersion = query.get("v");
      const versionParam = rawVersion && /^\d+$/.test(rawVersion) ? `&v=${rawVersion}` : "";
      const upstreamMedia = await fetch(
        `${target}/api/v1/concierge/media/${id}?variant=${safeVariant}${versionParam}`,
        {
          cache: "no-store",
          redirect: "error",
          headers: buildBackendHeaders(config),
          signal: AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
        },
      );
      if (!upstreamMedia.ok) return fail(upstreamMedia.status);
      const mime = upstreamMedia.headers.get("Content-Type") ?? "";
      if (!["image/webp", "image/jpeg", "image/png"].includes(mime.split(";")[0]!.trim())) {
        return fail(502);
      }
      const bytes = await upstreamMedia.arrayBuffer();
      const respHeaders: Record<string, string> = {
        "Content-Type": mime,
        "X-Content-Type-Options": "nosniff",
        // Published photos are the same for everyone and change address with each version.
        // One hour keeps pages fast and still lets a withdrawn photo disappear the same hour.
        "Cache-Control": versionParam
          ? "public, max-age=600, s-maxage=3600"
          : "private, no-store, must-revalidate",
      };
      for (const h of [
        "etag",
        "x-adora-media-provider",
        "x-adora-media-version",
        "x-adora-media-variant",
      ]) {
        const val = upstreamMedia.headers.get(h);
        if (val) respHeaders[h] = val;
      }
      return new NextResponse(bytes, {
        status: 200,
        headers: respHeaders,
      });
    } else if (action === "destination-detail" && request.method === "GET") {
      const slug = query.get("slug") ?? "";
      if (!/^[a-z0-9-]{2,80}$/.test(slug)) {
        return fail(422, "Mã điểm đến không hợp lệ.");
      }
      upstreamPath = `/api/v1/concierge/destinations/${slug}`;
    } else if (action === "list" && request.method === "GET") {
      upstreamPath = "/api/v1/concierge/conversations";
    } else if (action === "get" && request.method === "GET" && id) {
      upstreamPath = `/api/v1/concierge/conversations/${id}`;
    } else if (action === "alternatives" && request.method === "GET" && id) {
      upstreamPath = `/api/v1/concierge/conversations/${id}/alternatives`;
    } else if (action === "create" && request.method === "POST") {
      upstreamPath = "/api/v1/concierge/conversations";
    } else if (action === "workspace" && request.method === "POST" && id) {
      upstreamPath = `/api/v1/concierge/conversations/${id}/workspace`;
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
    } else if (
      (action === "confirm-proposal" || action === "dismiss-proposal") &&
      request.method === "POST" &&
      id
    ) {
      const proposalId = query.get("proposal_id") ?? "";
      if (!/^[A-Za-z0-9_-]{4,64}$/.test(proposalId)) {
        return fail(422, "Mã đề xuất không hợp lệ.");
      }
      const verb = action === "confirm-proposal" ? "confirm" : "dismiss";
      upstreamPath = `/api/v1/concierge/conversations/${id}/proposals/${proposalId}/${verb}`;
    } else if (action === "rename" && request.method === "PATCH" && id) {
      upstreamPath = `/api/v1/concierge/conversations/${id}`;
      upstreamMethod = "PATCH";
    } else if (action === "delete" && request.method === "DELETE" && id) {
      upstreamPath = `/api/v1/concierge/conversations/${id}`;
      upstreamMethod = "DELETE";
    } else {
      return fail(405, "Thao tác không được hỗ trợ.");
    }

    let bodyText: string | undefined;
    if (upstreamMethod === "POST" || upstreamMethod === "PATCH") {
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
      signal: isStream ? request.signal : AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
    });

    if (!upstream.ok) {
      let detailMsg: string | undefined;
      if (upstream.status === 422 || upstream.status === 409) {
        try {
          const parsed = (await upstream.json()) as {
            detail?: string;
            error?: { message?: string };
          };
          const candidate =
            typeof parsed.detail === "string"
              ? parsed.detail
              : typeof parsed.error?.message === "string"
                ? parsed.error.message
                : undefined;
          if (candidate && candidate.length <= 240) {
            detailMsg = candidate;
          }
        } catch {
          // ignore non-JSON upstream error body
        }
      }
      return fail(upstream.status, detailMsg);
    }

    if (isStream) {
      if (!upstream.body) return fail(502);
      return new NextResponse(upstream.body, {
        status: 200,
        headers: {
          "Cache-Control": "no-store, no-transform",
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
      const createdId = typeof payload.id === "string" ? payload.id : null;
      const nextBag: GuestTokenBag = {
        latest: issuedGuestToken,
        byId: { ...guestBag.byId },
      };
      if (createdId && UUID_PATTERN.test(createdId)) {
        nextBag.byId[createdId] = issuedGuestToken;
      }
      response.cookies.set(GUEST, serializeGuestBag(nextBag), {
        ...guestCookieOptions,
        maxAge: 86400 * 7,
      });
    } else if (action === "attach") {
      // Remove attached conversation token from anonymous cookie bag
      const nextById = { ...guestBag.byId };
      const removed = id ? nextById[id] : undefined;
      if (id) delete nextById[id];
      const remaining = Object.values(nextById);
      const nextLatest =
        guestBag.latest && guestBag.latest !== removed
          ? guestBag.latest
          : (remaining[remaining.length - 1] ?? null);
      if (nextLatest || remaining.length > 0) {
        response.cookies.set(GUEST, serializeGuestBag({ latest: nextLatest, byId: nextById }), {
          ...guestCookieOptions,
          maxAge: 86400 * 7,
        });
      } else {
        response.cookies.set(GUEST, "", {
          ...guestCookieOptions,
          maxAge: 0,
        });
      }
    }

    return response;
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      return fail(499, "Yêu cầu đã được hủy.");
    }
    return fail(503);
  }
}

export const GET = handle;
export const POST = handle;
export const PATCH = handle;
export const DELETE = handle;
