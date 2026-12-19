import { NextResponse } from "next/server";
import {
  buildBackendHeaders,
  CLOUD_BACKEND_TIMEOUT_MS,
  resolveRequestBackend,
  resolveRequestOrigin,
} from "@/lib/backend-origin";
import { parseReferenceResult } from "@/lib/reference-planning";
import {
  discoverySchema,
  intentRecommendationSchema,
  intentResponseSchema,
  rankedSchema,
  smartRequestSchema,
} from "@/lib/smart-travel";

export const maxDuration = 60;

async function handle(request: Request) {
  const headers = { "Cache-Control": "no-store" };
  try {
    const expectedOrigin = resolveRequestOrigin(request);
    if (request.method !== "GET" && request.headers.get("origin") !== expectedOrigin) {
      return NextResponse.json({ message: "Yêu cầu không hợp lệ." }, { status: 403, headers });
    }
    const action = new URL(request.url).searchParams.get("action") ?? "discovery";
    if (
      !(
        (action === "discovery" && request.method === "GET") ||
        (["recommend", "compose", "intent-recommend"].includes(action) && request.method === "POST")
      )
    ) {
      return NextResponse.json({}, { status: 405, headers });
    }
    const raw = request.method === "POST" ? await request.text() : null;
    if (raw && raw.length > 6000) return NextResponse.json({}, { status: 413, headers });
    const body = raw
      ? (action === "intent-recommend" ? intentRecommendationSchema : smartRequestSchema).parse(
          JSON.parse(raw),
        )
      : null;
    const config = resolveRequestBackend(request);
    const target = `${config.origin}/api/v1/smart-travel/${action}`;
    const response = await fetch(target, {
      method: request.method,
      ...(body ? { body: JSON.stringify(body) } : {}),
      headers: buildBackendHeaders(config, { "Content-Type": "application/json" }),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
    });
    if (!response.ok) {
      return NextResponse.json(
        { message: "Dữ liệu tham chiếu tạm thời chưa sẵn sàng." },
        { status: response.status, headers },
      );
    }
    const text = await response.text();
    if (text.length > 1500000) throw new Error("bounded response required");
    const value =
      action === "compose"
        ? parseReferenceResult(JSON.parse(text))
        : action === "recommend"
          ? rankedSchema.parse(JSON.parse(text))
          : action === "intent-recommend"
            ? intentResponseSchema.parse(JSON.parse(text))
            : discoverySchema.parse(JSON.parse(text));
    return NextResponse.json(value, { headers });
  } catch {
    return NextResponse.json(
      { message: "Dữ liệu tham chiếu chưa sẵn sàng. Vui lòng thử lại sau." },
      { status: 503, headers },
    );
  }
}

export const GET = handle;
export const POST = handle;
