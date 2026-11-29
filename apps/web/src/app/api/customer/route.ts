import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { loopbackPreviewUrl } from "@/lib/reference-planning";

const ACCESS = "adora_customer_access";
const REFRESH = "adora_customer_refresh";
const headers = { "Cache-Control": "no-store" };
const fail = (status: number) => NextResponse.json({ message: status === 401 ? "Phiên đã hết hạn. Vui lòng đăng nhập." : "Không thể hoàn tất yêu cầu. Kiểm tra thông tin hoặc thử lại sau." }, { status, headers });

async function backend(request: Request) {
  const target = new URL(loopbackPreviewUrl(process.env.ADORA_DEMO_API_BASE_URL)).origin;
  const token = process.env.ADORA_CUSTOMER_LOCAL_ATTESTATION;
  if (!token) throw new Error("Local customer runtime not configured");
  const proof = await fetch(`${target}/api/v1/demo-planning/runtime`, { cache: "no-store",
    headers: { "X-Adora-Local-Attestation": token }, signal: AbortSignal.timeout(3000) });
  if (!proof.ok || (await proof.json()).local_disposable !== true) throw new Error("Local runtime rejected");
  const origin = new URL(request.url); origin.host = request.headers.get("host") ?? origin.host;
  return { target, origin: origin.origin };
}

async function handle(request: Request) {
  try {
    const jar = await cookies();
    const { target, origin } = await backend(request);
    if (request.method !== "GET" && request.headers.get("origin") !== origin) return fail(403);
    const query = new URL(request.url).searchParams;
    const id = query.get("id");
    if (id && !/^[0-9a-f-]{36}$/.test(id)) return fail(422);
    const resource = query.get("resource");
    const options = { cache: "no-store" as const, redirect: "error" as const, signal: AbortSignal.timeout(query.get("action") === "travel-pack" ? 30000 : 8000) };
    const access = jar.get(ACCESS)?.value;
    if (resource === "journeys" || resource === "commerce") {
      if (!access) return fail(401);
      const identity = await fetch(`${target}/api/v1/auth/me`, { ...options, headers: { Authorization: `Bearer ${access}` } });
      if (!identity.ok) return fail(identity.status);
      const actualCustomer = await identity.json();
      // This header is a stale-tab guard, never an authorization claim; FastAPI still filters ownership.
      if (request.headers.get("x-adora-expected-customer") !== actualCustomer.id) return fail(401);
      let resourcePath = `/reference-journeys${id ? `/${id}` : ""}`;
      if (resource === "commerce") {
        const action = query.get("action");
        if (action === "catalog" && request.method === "GET" && !id) resourcePath = "/service-commerce/catalog";
        else if (action === "quotes" && request.method === "POST" && !id) resourcePath = "/service-commerce/quotes";
        else if (action === "orders" && ["GET", "POST"].includes(request.method) && !(id && request.method === "POST")) resourcePath = `/service-commerce/orders${id ? `/${id}` : ""}`;
        else if (action === "cancel" && request.method === "POST" && id) resourcePath = `/service-commerce/orders/${id}/cancel`;
        else if (action === "simulations" && ["GET", "POST"].includes(request.method) && id) resourcePath = `/service-commerce/orders/${id}/simulations`;
        else if (action === "complete-simulation" && request.method === "POST" && id) resourcePath = `/service-commerce/simulations/${id}/complete`;
        else if (action === "receipt" && request.method === "GET" && id) resourcePath = `/service-commerce/simulations/${id}/receipt`;
        else if (action === "travel-pack" && request.method === "GET" && id) resourcePath = `/service-commerce/orders/${id}/travel-pack`;
        else return fail(405);
      }
      if (!["GET", "POST", "PUT", "DELETE"].includes(request.method)) return fail(405);
      const body = ["POST", "PUT"].includes(request.method) ? await request.text() : undefined;
      if (body && body.length > 18000) return fail(413);
      const upstream = await fetch(`${target}/api/v1${resourcePath}`, {
        ...options, method: request.method, headers: { "Authorization": `Bearer ${access}`, "Content-Type": "application/json" }, body,
      });
      if (!upstream.ok) return fail(upstream.status);
      if (resource === "commerce" && ["receipt", "travel-pack"].includes(query.get("action") ?? "")) {
        if (!upstream.headers.get("Content-Type")?.startsWith("application/pdf")) return fail(502);
        const pdf = await upstream.arrayBuffer();
        if (pdf.byteLength > (query.get("action") === "travel-pack" ? 2097152 : 64000)) return fail(502);
        return new NextResponse(pdf, { headers: { ...headers, "Content-Type": "application/pdf",
          "X-Content-Type-Options": "nosniff", "Content-Disposition": `attachment; filename="${query.get("action") === "travel-pack" ? "ADORA-Travel-Pack-DEMO" : "adora-demo"}-${id}.pdf"` } });
      }
      return new NextResponse(upstream.status === 204 ? null : await upstream.text(), { status: upstream.status,
        headers: { ...headers, "Content-Type": "application/json" } });
    }
    if (request.method === "GET") {
      if (!access) return NextResponse.json({ user: null, can_restore: Boolean(jar.get(REFRESH)?.value) }, { headers });
      const profile = await fetch(`${target}/api/v1/auth/me`, { ...options, headers: { Authorization: `Bearer ${access}` } });
      if (profile.status === 401) return NextResponse.json({ user: null, can_restore: Boolean(jar.get(REFRESH)?.value) }, { headers });
      return profile.ok ? NextResponse.json({ user: await profile.json(), can_restore: false }, { headers }) : fail(profile.status);
    }
    if (request.method !== "POST") return fail(405);
    const raw = await request.text();
    if (raw.length > 8000) return fail(413);
    const body = JSON.parse(raw);
    if (!["register", "login", "restore", "logout"].includes(body.action)) return fail(422);
    if (Object.keys(body).some(key => !["action", "email", "password", "display_name"].includes(key))) return fail(422);
    const refresh = jar.get(REFRESH)?.value;
    if (["restore", "logout"].includes(body.action) && !refresh) return fail(401);
    const action = body.action === "restore" ? "refresh" : body.action;
    const payload = action === "register" ? { email: body.email, password: body.password, display_name: body.display_name }
      : action === "login" ? { email: body.email, password: body.password, client_type: "web" }
      : action === "refresh" ? { client_type: "web" } : {};
    const upstream = await fetch(`${target}/api/v1/auth/${action}`, { ...options, method: "POST",
      headers: { "Content-Type": "application/json", Origin: origin,
        ...(refresh ? { Cookie: `adora_refresh=${refresh}` } : {}) }, body: JSON.stringify(payload) });
    // Keep the established internal API contract; hide account-existence differences at the customer boundary.
    if (action === "register" && [201, 409].includes(upstream.status))
      return NextResponse.json({ message: "Yêu cầu đã được tiếp nhận. Hãy đăng nhập để tiếp tục." }, { status: 202, headers });
    if (!upstream.ok) return fail(upstream.status);
    const auth = action === "logout" ? null : await upstream.json();
    const response = NextResponse.json({ user: action === "logout" ? null : auth.user, can_restore: false }, { headers });
    const secure = new URL(origin).protocol === "https:" || !["127.0.0.1", "localhost", "[::1]"].includes(new URL(origin).hostname);
    const cookieOptions = { httpOnly: true, secure, sameSite: "strict" as const, path: "/api/customer" };
    if (action === "logout") {
      response.cookies.set(ACCESS, "", { ...cookieOptions, maxAge: 0 });
      response.cookies.set(REFRESH, "", { ...cookieOptions, maxAge: 0 });
    } else {
      response.cookies.set(ACCESS, auth.access_token, { ...cookieOptions, maxAge: auth.expires_in });
      const refreshCookie = upstream.headers.getSetCookie().find(value => value.startsWith("adora_refresh="));
      if (!refreshCookie) return fail(502);
      response.cookies.set(REFRESH, refreshCookie.slice("adora_refresh=".length).split(";")[0]!, { ...cookieOptions, maxAge: 86400 * 7 });
    }
    return response;
  } catch { return fail(503); }
}

export const GET = handle;
export const POST = handle;
export const PUT = handle;
export const DELETE = handle;
