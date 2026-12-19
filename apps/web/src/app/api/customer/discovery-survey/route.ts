import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import {
  buildBackendHeaders,
  CLOUD_BACKEND_TIMEOUT_MS,
  isSecureOrigin,
  verifyAttestedBackend,
} from "@/lib/backend-origin";
import {
  addGuestToken,
  CONCIERGE_GUEST_COOKIE,
  dropGuestToken,
  needsSessionRenewal,
  readGuestBag,
  refusedStatus,
  SURVEY_GUEST_COOKIE,
  writeGuestBag,
} from "@/lib/guest-tokens";

export const maxDuration = 60;

const ACCESS = "adora_customer_access";
const REFRESH = "adora_customer_refresh";
const NO_STORE = { "Cache-Control": "no-store" };
const UUID_PATTERN = /^[0-9a-f-]{36}$/i;

function fail(status: number, message?: string, detail?: unknown) {
  const defaultMsg =
    status === 401
      ? "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
      : status === 409
        ? "Lựa chọn hiện tại đang xung đột. Vui lòng kiểm tra lại."
        : status === 404
          ? "Không tìm thấy khảo sát này. Khảo sát có thể đã hết hạn hoặc thuộc tài khoản khác."
        : "Chưa kết nối được mục Khám phá. Vui lòng thử lại.";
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
      return fail(403, "Yêu cầu không hợp lệ.");
    }

    const query = new URL(request.url).searchParams;
    const action = query.get("action") ?? "taxonomy";
    const id = query.get("id");
    if (id && !UUID_PATTERN.test(id)) {
      return fail(422, "Mã khảo sát không hợp lệ.");
    }

    const access = jar.get(ACCESS)?.value;
    const surveyBag = readGuestBag(request.headers.get("cookie"), SURVEY_GUEST_COOKIE);
    const guest = (id ? surveyBag.byId[id] : undefined) ?? surveyBag.latest;

    if (
      action !== "taxonomy" &&
      needsSessionRenewal({
        hasAccess: Boolean(access),
        hasRefresh: Boolean(jar.get(REFRESH)?.value),
        expectedCustomer: null,
        guestTokenForDraft: id ? surveyBag.byId[id] : undefined,
      })
    ) {
      return fail(401);
    }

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
      const status = refusedStatus(upstream.status, {
        hasAccess: Boolean(access),
        hasRefresh: Boolean(jar.get(REFRESH)?.value),
      });
      if (status !== upstream.status) return fail(status);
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

    if (issuedSurveyToken && typeof payload.id === "string") {
      const bag = addGuestToken(surveyBag, payload.id, issuedSurveyToken);
      writeGuestBag(response, SURVEY_GUEST_COOKIE, bag, secure);
    } else if (id && action === "attach") {
      writeGuestBag(response, SURVEY_GUEST_COOKIE, dropGuestToken(surveyBag, id), secure);
    }
    if (issuedConvToken && composedConvId) {
      const held = readGuestBag(request.headers.get("cookie"), CONCIERGE_GUEST_COOKIE);
      const bag = addGuestToken(held, composedConvId, issuedConvToken);
      writeGuestBag(response, CONCIERGE_GUEST_COOKIE, bag, secure);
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
