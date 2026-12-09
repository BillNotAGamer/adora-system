import {
  buildBackendHeaders,
  CLOUD_BACKEND_TIMEOUT_MS,
  resolveBackendConfig,
  resolveRequestOrigin,
  type ResolvedBackendConfig,
} from "@/lib/backend-origin";
import { parseReferenceResult, referenceRequestSchema } from "@/lib/reference-planning";

export const maxDuration = 60;

export async function POST(request: Request) {
  const headers = { "Cache-Control": "no-store" };
  const error = (status: number, message: string) => Response.json({ message }, { status, headers });
  const expectedOrigin = resolveRequestOrigin(request);
  if (request.headers.get("origin") && request.headers.get("origin") !== expectedOrigin)
    return error(403, "Yêu cầu không hợp lệ.");
  if (!request.headers.get("content-type")?.startsWith("application/json"))
    return error(415, "Cần dữ liệu JSON.");
  let config: ResolvedBackendConfig;
  try {
    config = resolveBackendConfig();
  } catch {
    return error(503, "Bản xem trước dữ liệu thực chưa được cấu hình trên máy chủ.");
  }
  const target = `${config.origin}/api/v1/demo-planning/preview`;
  try {
    const text = await request.text();
    if (text.length > 12000) return error(413, "Yêu cầu quá dài.");
    const body = referenceRequestSchema.safeParse(JSON.parse(text));
    if (!body.success) return error(422, "Vui lòng kiểm tra các lựa chọn hành trình.");
    const response = await fetch(target, {
      method: "POST",
      cache: "no-store",
      redirect: "error",
      headers: buildBackendHeaders(config, { "Content-Type": "application/json" }),
      body: JSON.stringify(body.data),
      signal: AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
    });
    if (!response.ok) return error(503, "Nguồn tham chiếu chưa sẵn sàng. Không có hành trình giả được thay thế.");
    const raw = await response.text();
    if (raw.length > 300000) return error(502, "Kết quả chưa được xác thực.");
    return Response.json(parseReferenceResult(JSON.parse(raw)), { headers });
  } catch {
    return error(503, "Không thể xác thực hành trình. Hãy thử lại khi dịch vụ sẵn sàng.");
  }
}
