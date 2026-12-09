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
const SURVEY_GUEST = "adora_survey_guest";
const CONCIERGE_GUEST = "adora_concierge_guest";
const NO_STORE = { "Cache-Control": "no-store" };
const UUID_PATTERN = /^[0-9a-f-]{36}$/i;

interface TokenBag {
  latest: string | null;
  byId: Record<string, string>;
}

function parseBag(raw?: string): TokenBag {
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
      const latest =
        typeof parsed.latest === "string" && parsed.latest.length > 0 ? parsed.latest : null;
      return { latest, byId };
    } catch {
      return { latest: null, byId: {} };
    }
  }
  return { latest: raw, byId: {} };
}

function serializeBag(bag: TokenBag): string {
  const entries = Object.entries(bag.byId).slice(-8);
  return JSON.stringify({
    latest: bag.latest,
    byId: Object.fromEntries(entries),
  });
}

function fail(status: number, message?: string, detail?: unknown) {
  const defaultMsg =
    status === 401
      ? "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
      : status === 409
        ? "Lựa chọn hiện tại có xung đột thời lượng hoặc trạng thái."
        : "Không thể kết nối dịch vụ Khám phá ADORA. Vui lòng thử lại.";
  return NextResponse.json(
    detail !== undefined ? { message: message ?? defaultMsg, detail } : { message: message ?? defaultMsg },
    { status, headers: NO_STORE },
  );
}

async function handle(request: Request) {
  try {
    const jar = await cookies();
    const { config, target, origin } = await verifyAttestedBackend(request);

    if (request.method !== "GET" && request.headers.get("origin") !== origin) {
      return fail(403, "Origin không hợp lệ.");
    }

    const query = new URL(request.url).searchParams;
    const action = query.get("action") ?? "taxonomy";
    const id = query.get("id");
    if (id && !UUID_PATTERN.test(id)) {
      return fail(422, "Mã khảo sát không hợp lệ.");
    }

    const access = jar.get(ACCESS)?.value;
    const surveyBag = parseBag(jar.get(SURVEY_GUEST)?.value);
    const guest = (id ? surveyBag.byId[id] : undefined) ?? surveyBag.latest;

    const upstreamHeaders: Record<string, string> = buildBackendHeaders(config);
    if (access) upstreamHeaders.Authorization = `Bearer ${access}`;
    if (guest) upstreamHeaders["X-Adora-Survey-Guest"] = guest;

    let upstreamPath = "";
    const upstreamMethod = request.method;

    if (action === "taxonomy" && request.method === "GET") {
      upstreamPath = "/api/v1/discovery-surveys/taxonomy";
    } else if (action === "create" && request.method === "POST") {
      upstreamPath = "/api/v1/discovery-surveys";
    } else if (action === "get" && request.method === "GET" && id) {
      upstreamPath = `/api/v1/discovery-surveys/${id}`;
    } else if (action === "stages" && request.method === "PATCH" && id) {
      upstreamPath = `/api/v1/discovery-surveys/${id}/stages`;
    } else if (action === "complete" && request.method === "POST" && id) {
      upstreamPath = `/api/v1/discovery-surveys/${id}/complete`;
    } else if (action === "select-destination" && request.method === "POST" && id) {
      upstreamPath = `/api/v1/discovery-surveys/${id}/select-destination`;
    } else if (action === "activities" && request.method === "GET" && id) {
      upstreamPath = `/api/v1/discovery-surveys/${id}/activities`;
    } else if (action === "select-activities" && request.method === "PUT" && id) {
      upstreamPath = `/api/v1/discovery-surveys/${id}/select-activities`;
    } else if (action === "validate-selection" && request.method === "POST" && id) {
      upstreamPath = `/api/v1/discovery-surveys/${id}/validate-selection`;
    } else if (action === "confirm-and-compose" && request.method === "POST" && id) {
      upstreamPath = `/api/v1/discovery-surveys/${id}/confirm-and-compose`;
    } else if (action === "attach" && request.method === "POST" && id) {
      if (!access) return fail(401);
      upstreamPath = `/api/v1/discovery-surveys/${id}/attach`;
    } else {
      return fail(405, "Thao tác không được hỗ trợ.");
    }

    let bodyText: string | undefined;
    if (["POST", "PATCH", "PUT"].includes(upstreamMethod)) {
      bodyText = await request.text();
      if (bodyText.length > 24000) return fail(413, "Nội dung vượt quá giới hạn cho phép.");
      upstreamHeaders["Content-Type"] = "application/json";
    }

    const upstream = await fetch(`${target}${upstreamPath}`, {
      method: upstreamMethod,
      headers: upstreamHeaders,
      body: bodyText,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
    });

    if (!upstream.ok) {
      let detail: unknown;
      let msg: string | undefined;
      try {
        const parsed = (await upstream.json()) as {
          detail?: unknown;
          error?: { message?: string };
        };
        detail = parsed.detail;
        if (typeof parsed.detail === "string") {
          msg = parsed.detail;
        } else if (
          parsed.detail &&
          typeof parsed.detail === "object" &&
          typeof (parsed.detail as { message_vi?: unknown }).message_vi === "string"
        ) {
          msg = (parsed.detail as { message_vi: string }).message_vi;
        } else if (typeof parsed.error?.message === "string") {
          msg = parsed.error.message;
        }
      } catch {
        // ignore non-JSON upstream error
      }
      return fail(upstream.status, msg, detail);
    }

    const payload = (await upstream.json()) as Record<string, unknown>;
    let issuedSurveyToken: string | null = null;
    if (action === "create" && typeof payload.guest_token === "string" && payload.guest_token) {
      issuedSurveyToken = payload.guest_token;
      delete payload.guest_token;
    }

    let issuedConvToken: string | null = null;
    let composedConvId: string | null = null;
    if (action === "confirm-and-compose") {
      composedConvId =
        typeof payload.conversation_id === "string" ? payload.conversation_id : null;
      const compObj = payload.composition as Record<string, unknown> | undefined;
      if (compObj && typeof compObj.conversation_guest_token === "string") {
        issuedConvToken = compObj.conversation_guest_token;
        delete compObj.conversation_guest_token;
      }
    }

    const response = NextResponse.json(payload, { status: upstream.status, headers: NO_STORE });
    const secure = isSecureOrigin(origin);

    if (issuedSurveyToken && typeof payload.id === "string" && UUID_PATTERN.test(payload.id)) {
      const updatedBag: TokenBag = {
        latest: issuedSurveyToken,
        byId: { ...surveyBag.byId, [payload.id]: issuedSurveyToken },
      };
      response.cookies.set(SURVEY_GUEST, serializeBag(updatedBag), {
        httpOnly: true,
        secure,
        sameSite: "strict",
        path: "/api/customer",
        maxAge: 7 * 24 * 3600,
      });
    }

    if (issuedConvToken && composedConvId && UUID_PATTERN.test(composedConvId)) {
      const existingConciergeBag = parseBag(jar.get(CONCIERGE_GUEST)?.value);
      const updatedConciergeBag: TokenBag = {
        latest: issuedConvToken,
        byId: { ...existingConciergeBag.byId, [composedConvId]: issuedConvToken },
      };
      response.cookies.set(CONCIERGE_GUEST, serializeBag(updatedConciergeBag), {
        httpOnly: true,
        secure,
        sameSite: "strict",
        path: "/api/customer",
        maxAge: 7 * 24 * 3600,
      });
    }

    return response;
  } catch {
    return fail(503);
  }
}

export const GET = handle;
export const POST = handle;
export const PATCH = handle;
export const PUT = handle;
