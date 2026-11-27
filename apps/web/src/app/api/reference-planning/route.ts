import { loopbackPreviewUrl, parseReferenceResult, referenceRequestSchema } from "@/lib/reference-planning";

export async function POST(request: Request) {
  const headers = { "Cache-Control": "no-store" };
  const error = (status: number, message: string) => Response.json({ message }, { status, headers });
  // Next may normalize request.url to localhost; the incoming Host preserves browser origin.
  const expectedOrigin = new URL(request.url);
  expectedOrigin.host = request.headers.get("host") ?? expectedOrigin.host;
  if (request.headers.get("origin") && request.headers.get("origin") !== expectedOrigin.origin)
    return error(403, "Yêu cầu không hợp lệ.");
  if (!request.headers.get("content-type")?.startsWith("application/json"))
    return error(415, "Cần dữ liệu JSON.");
  let target: string;
  try { target = loopbackPreviewUrl(process.env.ADORA_DEMO_API_BASE_URL); }
  catch { return error(503, "Bản xem trước dữ liệu thực chưa được bật trên máy này."); }
  try {
    const text = await request.text();
    if (text.length > 12000) return error(413, "Yêu cầu quá dài.");
    const body = referenceRequestSchema.safeParse(JSON.parse(text));
    if (!body.success) return error(422, "Vui lòng kiểm tra các lựa chọn hành trình.");
    const response = await fetch(target, { method: "POST", cache: "no-store", redirect: "error",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(body.data),
      signal: AbortSignal.timeout(8000) });
    if (!response.ok) return error(503, "Nguồn tham chiếu chưa sẵn sàng. Không có hành trình giả được thay thế.");
    const raw = await response.text();
    if (raw.length > 300000) return error(502, "Kết quả chưa được xác thực.");
    return Response.json(parseReferenceResult(JSON.parse(raw)), { headers });
  } catch { return error(503, "Không thể xác thực hành trình. Hãy thử lại khi dịch vụ cục bộ sẵn sàng."); }
}
