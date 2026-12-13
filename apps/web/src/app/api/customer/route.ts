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
const REFRESH = "adora_customer_refresh";
const NO_STORE = { "Cache-Control": "no-store" };

function fail(status: number, message?: string) {
  const defaultMsg =
    status === 401
      ? "Phiên đã hết hạn hoặc thông tin đăng nhập không đúng."
      : status === 429
        ? "Bạn thao tác hơi nhanh. Vui lòng đợi một lát rồi thử lại."
        : status === 400
          ? "Liên kết không hợp lệ hoặc đã hết hạn."
          : "Không thể hoàn tất yêu cầu. Kiểm tra thông tin hoặc thử lại sau.";
  return NextResponse.json({ message: message ?? defaultMsg }, { status, headers: NO_STORE });
}

async function backend(request: Request) {
  return verifyAttestedBackend(request);
}

function cookieOptionsFor(origin: string) {
  return { httpOnly: true, secure: isSecureOrigin(origin), sameSite: "strict" as const, path: "/api/customer" };
}

async function handle(request: Request) {
  try {
    const jar = await cookies();
    const { config, target, origin } = await backend(request);
    if (request.method !== "GET" && request.headers.get("origin") !== origin) return fail(403);
    const hdr = (extra?: Record<string, string>) => buildBackendHeaders(config, extra);
    const query = new URL(request.url).searchParams;
    const id = query.get("id");
    if (id && !/^[0-9a-f-]{36}$/.test(id)) return fail(422);
    const resource = query.get("resource");
    const options = {
      cache: "no-store" as const,
      redirect: "error" as const,
      signal: AbortSignal.timeout(CLOUD_BACKEND_TIMEOUT_MS),
    };
    const access = jar.get(ACCESS)?.value;
    const clientUa = request.headers.get("user-agent") ?? "";

    if (resource === "journeys" || resource === "commerce") {
      if (!access) return fail(401);
      const identity = await fetch(`${target}/api/v1/auth/me`, {
        ...options,
        headers: hdr({ Authorization: `Bearer ${access}` }),
      });
      if (!identity.ok) return fail(identity.status);
      const actualCustomer = await identity.json();
      // This header is a stale-tab guard, never an authorization claim; FastAPI still filters ownership.
      if (request.headers.get("x-adora-expected-customer") !== actualCustomer.id) return fail(401);
      let resourcePath = `/reference-journeys${id ? `/${id}` : ""}`;
      if (resource === "commerce") {
        const action = query.get("action");
        if (action === "catalog" && request.method === "GET" && !id) {
          resourcePath = "/service-commerce/catalog";
        } else if (action === "quotes" && request.method === "POST" && !id) {
          resourcePath = "/service-commerce/quotes";
        } else if (
          action === "orders" &&
          ["GET", "POST"].includes(request.method) &&
          !(id && request.method === "POST")
        ) {
          resourcePath = `/service-commerce/orders${id ? `/${id}` : ""}`;
        } else if (action === "cancel" && request.method === "POST" && id) {
          resourcePath = `/service-commerce/orders/${id}/cancel`;
        } else if (action === "simulations" && ["GET", "POST"].includes(request.method) && id) {
          resourcePath = `/service-commerce/orders/${id}/simulations`;
        } else if (action === "complete-simulation" && request.method === "POST" && id) {
          resourcePath = `/service-commerce/simulations/${id}/complete`;
        } else if (action === "receipt" && request.method === "GET" && id) {
          resourcePath = `/service-commerce/simulations/${id}/receipt`;
        } else if (action === "travel-pack" && request.method === "GET" && id) {
          resourcePath = `/service-commerce/orders/${id}/travel-pack`;
        } else if (id && request.method === "GET" && ["payment", "payment-events", "payment-receipt"].includes(action ?? "")) {
          const suffix = action === "payment-events" ? "/events" : action === "payment-receipt" ? "/receipt" : "";
          resourcePath = `/service-commerce/orders/${id}/payment${suffix}`;
        } else {
          return fail(405);
        }
      }
      if (!["GET", "POST", "PUT", "DELETE"].includes(request.method)) return fail(405);
      const body = ["POST", "PUT"].includes(request.method) ? await request.text() : undefined;
      if (body && body.length > 18000) return fail(413);
      const upstream = await fetch(`${target}/api/v1${resourcePath}`, {
        ...options,
        signal: AbortSignal.any([options.signal, request.signal]),
        method: request.method,
        headers: hdr({ Authorization: `Bearer ${access}`, "Content-Type": "application/json" }),
        body,
      });
      if (!upstream.ok) return fail(upstream.status);
      const action = query.get("action");
      if (resource === "commerce" && action === "payment-events") {
        if (!upstream.headers.get("Content-Type")?.startsWith("text/event-stream")) return fail(502);
        return new NextResponse(upstream.body, {
          headers: { "Cache-Control": "no-store, no-transform", "Content-Type": "text/event-stream", "X-Accel-Buffering": "no" },
        });
      }
      if (resource === "commerce" && ["receipt", "travel-pack", "payment-receipt"].includes(action ?? "")) {
        if (!upstream.headers.get("Content-Type")?.startsWith("application/pdf")) return fail(502);
        const pdf = await upstream.arrayBuffer();
        if (pdf.byteLength > (action === "receipt" ? 64000 : 2097152)) {
          return fail(502);
        }
        return new NextResponse(pdf, {
          headers: {
            ...NO_STORE,
            "Content-Type": "application/pdf",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": upstream.headers.get("Content-Disposition") ?? `attachment; filename="adora-${id}.pdf"`,
          },
        });
      }
      return new NextResponse(upstream.status === 204 ? null : await upstream.text(), {
        status: upstream.status,
        headers: { ...NO_STORE, "Content-Type": "application/json" },
      });
    }

    if (request.method === "GET") {
      const action = new URL(request.url).searchParams.get("action");
      if (action === "email-status") {
        const st = await fetch(`${target}/api/v1/auth/email-delivery-status`, {
          ...options,
          headers: hdr(),
        });
        if (!st.ok) {
          return NextResponse.json(
            { email_delivery_mode: "local_sink", external_delivery_enabled: false },
            { headers: NO_STORE },
          );
        }
        return NextResponse.json(await st.json(), { headers: NO_STORE });
      }
      if (!access) {
        return NextResponse.json(
          { user: null, can_restore: Boolean(jar.get(REFRESH)?.value) },
          { headers: NO_STORE },
        );
      }
      const profile = await fetch(`${target}/api/v1/auth/me`, {
        ...options,
        headers: hdr({ Authorization: `Bearer ${access}` }),
      });
      if (profile.status === 401) {
        return NextResponse.json(
          { user: null, can_restore: Boolean(jar.get(REFRESH)?.value) },
          { headers: NO_STORE },
        );
      }
      return profile.ok
        ? NextResponse.json({ user: await profile.json(), can_restore: false }, { headers: NO_STORE })
        : fail(profile.status);
    }

    if (request.method !== "POST") return fail(405);
    const raw = await request.text();
    if (raw.length > 8000) return fail(413);
    const body = JSON.parse(raw) as Record<string, unknown>;
    const allowedActions = [
      "register",
      "login",
      "restore",
      "logout",
      "verify-email",
      "verify-email-otp",
      "resend-verification",
      "resend-verification-otp",
      "update-pending-email",
      "forgot-password",
      "reset-password",
      "change-password",
    ];
    if (typeof body.action !== "string" || !allowedActions.includes(body.action)) return fail(422);

    const allowedKeys = new Set([
      "action",
      "email",
      "password",
      "display_name",
      "token",
      "otp_code",
      "new_email",
      "current_password",
      "new_password",
    ]);
    if (Object.keys(body).some((key) => !allowedKeys.has(key))) return fail(422);

    const cookieOptions = cookieOptionsFor(origin);
    const refresh = jar.get(REFRESH)?.value;

    // Account verification & password recovery endpoints (never return credentials/tokens)
    if (body.action === "verify-email") {
      const upstream = await fetch(`${target}/api/v1/auth/verify-email`, {
        ...options,
        method: "POST",
        headers: hdr({ "Content-Type": "application/json" }),
        body: JSON.stringify({ token: body.token }),
      });
      if (!upstream.ok) return fail(upstream.status);
      return NextResponse.json(await upstream.json(), { status: 200, headers: NO_STORE });
    }

    if (body.action === "verify-email-otp") {
      const upstreamHeaders = hdr({ "Content-Type": "application/json" });
      if (access) upstreamHeaders.Authorization = `Bearer ${access}`;
      const upstream = await fetch(`${target}/api/v1/auth/verify-email-otp`, {
        ...options,
        method: "POST",
        headers: upstreamHeaders,
        body: JSON.stringify({ email: body.email, otp_code: body.otp_code }),
      });
      if (!upstream.ok) {
        if (upstream.status === 429) {
          return fail(
            429,
            "Bạn đã nhập sai quá số lần cho phép hoặc thao tác quá nhanh. Vui lòng yêu cầu mã OTP mới hoặc đợi giây lát.",
          );
        }
        if (upstream.status === 400) {
          return fail(
            400,
            "Mã OTP 6 chữ số không chính xác, đã hết hạn hoặc đã bị thay thế bởi mã mới hơn.",
          );
        }
        return fail(upstream.status);
      }
      return NextResponse.json(await upstream.json(), { status: 200, headers: NO_STORE });
    }

    if (body.action === "resend-verification") {
      const upstreamHeaders = hdr({ "Content-Type": "application/json" });
      if (access) upstreamHeaders.Authorization = `Bearer ${access}`;
      const upstream = await fetch(`${target}/api/v1/auth/resend-verification`, {
        ...options,
        method: "POST",
        headers: upstreamHeaders,
        body: JSON.stringify(body.email ? { email: body.email } : {}),
      });
      if (!upstream.ok) return fail(upstream.status);
      return NextResponse.json(await upstream.json(), { status: 202, headers: NO_STORE });
    }

    if (body.action === "resend-verification-otp") {
      const upstreamHeaders = hdr({ "Content-Type": "application/json" });
      if (access) upstreamHeaders.Authorization = `Bearer ${access}`;
      const upstream = await fetch(`${target}/api/v1/auth/resend-verification-otp`, {
        ...options,
        method: "POST",
        headers: upstreamHeaders,
        body: JSON.stringify(body.email ? { email: body.email } : {}),
      });
      if (!upstream.ok) return fail(upstream.status);
      return NextResponse.json(await upstream.json(), { status: 202, headers: NO_STORE });
    }

    if (body.action === "update-pending-email") {
      if (!access) return fail(401);
      const expectedCustomer = request.headers.get("x-adora-expected-customer");
      if (expectedCustomer) {
        const identity = await fetch(`${target}/api/v1/auth/me`, {
          ...options,
          headers: hdr({ Authorization: `Bearer ${access}` }),
        });
        if (!identity.ok) return fail(401);
        const actual = (await identity.json()) as { id?: string };
        if (actual.id !== expectedCustomer) return fail(401);
      }
      const upstream = await fetch(`${target}/api/v1/auth/update-pending-email`, {
        ...options,
        method: "POST",
        headers: hdr({
          "Content-Type": "application/json",
          Authorization: `Bearer ${access}`,
        }),
        body: JSON.stringify({
          new_email: body.new_email,
          current_password: body.current_password,
        }),
      });
      if (!upstream.ok) {
        if (upstream.status === 401) {
          return fail(401, "Mật khẩu hiện tại không chính xác.");
        }
        if (upstream.status === 409) {
          return fail(
            409,
            "Không thể cập nhật email (email đã được sử dụng hoặc tài khoản đã xác minh).",
          );
        }
        return fail(upstream.status);
      }
      const upstreamMode = upstream.headers.get("x-adora-email-delivery-mode") ?? "local_sink";
      const externalDelivered = upstreamMode === "brevo";
      return NextResponse.json(
        {
          user: await upstream.json(),
          external_email_delivered: externalDelivered,
          message: externalDelivered
            ? "Đã cập nhật địa chỉ email chưa xác minh và gửi mã OTP 6 chữ số mới tới hộp thư vừa cập nhật."
            : "Đã cập nhật địa chỉ email chưa xác minh. Tuy nhiên, hệ thống email ra bên ngoài hiện chưa kích hoạt (chế độ lưu nội bộ), nên mã OTP mới chưa thể gửi tới hộp thư thật.",
        },
        { status: 200, headers: NO_STORE },
      );
    }

    if (body.action === "forgot-password") {
      const upstream = await fetch(`${target}/api/v1/auth/forgot-password`, {
        ...options,
        method: "POST",
        headers: hdr({ "Content-Type": "application/json" }),
        body: JSON.stringify({ email: body.email }),
      });
      if (!upstream.ok) return fail(upstream.status);
      return NextResponse.json(await upstream.json(), { status: 202, headers: NO_STORE });
    }

    if (body.action === "reset-password") {
      const upstream = await fetch(`${target}/api/v1/auth/reset-password`, {
        ...options,
        method: "POST",
        headers: hdr({ "Content-Type": "application/json" }),
        body: JSON.stringify({ token: body.token, new_password: body.new_password }),
      });
      if (!upstream.ok) return fail(upstream.status);
      const response = NextResponse.json(await upstream.json(), { status: 200, headers: NO_STORE });
      response.cookies.set(ACCESS, "", { ...cookieOptions, maxAge: 0 });
      response.cookies.set(REFRESH, "", { ...cookieOptions, maxAge: 0 });
      return response;
    }

    if (body.action === "change-password") {
      if (!access) return fail(401);
      const expectedCustomer = request.headers.get("x-adora-expected-customer");
      if (expectedCustomer) {
        const identity = await fetch(`${target}/api/v1/auth/me`, {
          ...options,
          headers: hdr({ Authorization: `Bearer ${access}` }),
        });
        if (!identity.ok) return fail(401);
        const actual = (await identity.json()) as { id?: string };
        if (actual.id !== expectedCustomer) return fail(401);
      }
      const upstream = await fetch(`${target}/api/v1/auth/change-password`, {
        ...options,
        method: "POST",
        headers: hdr({
          "Content-Type": "application/json",
          Authorization: `Bearer ${access}`,
          Origin: origin,
          ...(clientUa ? { "X-Adora-Client-UA": clientUa } : {}),
        }),
        body: JSON.stringify({
          current_password: body.current_password,
          new_password: body.new_password,
          client_type: "web",
        }),
      });
      if (!upstream.ok) {
        if (upstream.status === 401) {
          return fail(401, "Mật khẩu hiện tại không chính xác.");
        }
        if (upstream.status === 422) {
          return fail(422, "Mật khẩu mới phải khác mật khẩu hiện tại và đạt tiêu chuẩn bảo mật.");
        }
        return fail(upstream.status);
      }
      const auth = await upstream.json();
      const response = NextResponse.json(
        {
          user: auth.user,
          can_restore: false,
          message: "Đã đổi mật khẩu và thu hồi toàn bộ phiên trên các thiết bị khác.",
        },
        { headers: NO_STORE },
      );
      response.cookies.set(ACCESS, auth.access_token, { ...cookieOptions, maxAge: auth.expires_in });
      const refreshCookie = upstream.headers
        .getSetCookie()
        .find((value) => value.startsWith("adora_refresh="));
      if (!refreshCookie) return fail(502);
      response.cookies.set(
        REFRESH,
        refreshCookie.slice("adora_refresh=".length).split(";")[0]!,
        { ...cookieOptions, maxAge: 86400 * 7 },
      );
      return response;
    }

    if (body.action === "restore" && !refresh) return fail(401);
    if (body.action === "logout" && !refresh) {
      const response = NextResponse.json({ user: null, can_restore: false }, { headers: NO_STORE });
      response.cookies.set(ACCESS, "", { ...cookieOptions, maxAge: 0 });
      response.cookies.set(REFRESH, "", { ...cookieOptions, maxAge: 0 });
      return response;
    }

    const action = body.action === "restore" ? "refresh" : body.action;
    const payload =
      action === "register"
        ? { email: body.email, password: body.password, display_name: body.display_name }
        : action === "login"
          ? { email: body.email, password: body.password, client_type: "web" }
          : action === "refresh"
            ? { client_type: "web" }
            : {};

    const upstream = await fetch(`${target}/api/v1/auth/${action}`, {
      ...options,
      method: "POST",
      headers: hdr({
        "Content-Type": "application/json",
        Origin: origin,
        ...(clientUa ? { "X-Adora-Client-UA": clientUa } : {}),
        ...(refresh ? { Cookie: `adora_refresh=${refresh}` } : {}),
      }),
      body: JSON.stringify(payload),
    });

    // Keep the established internal API contract; hide account-existence differences at the customer boundary.
    if (action === "register" && [201, 409].includes(upstream.status)) {
      const upstreamMode = upstream.headers.get("x-adora-email-delivery-mode") ?? "local_sink";
      const externalDelivered = upstreamMode === "brevo";
      return NextResponse.json(
        {
          external_email_delivered: externalDelivered,
          email_delivery_mode: upstreamMode,
          message: externalDelivered
            ? "Yêu cầu đăng ký đã được tiếp nhận. Nếu email hợp lệ, chúng tôi đã gửi hướng dẫn xác minh tài khoản — bạn có thể đăng nhập ngay để tiếp tục."
            : "Yêu cầu đăng ký đã được tiếp nhận vào hệ thống. Lưu ý: dịch vụ gửi email xác minh ra hộp thư thật (Brevo) hiện chưa được kích hoạt trên máy chủ, nên chưa có email hay mã OTP nào được gửi tới hộp thư cá nhân của bạn. Bạn vẫn có thể đăng nhập ngay để sử dụng các tính năng lập kế hoạch.",
        },
        { status: 202, headers: NO_STORE },
      );
    }
    if (!upstream.ok) return fail(upstream.status);

    const auth = action === "logout" ? null : await upstream.json();
    const response = NextResponse.json(
      { user: action === "logout" ? null : auth.user, can_restore: false },
      { headers: NO_STORE },
    );
    if (action === "logout") {
      response.cookies.set(ACCESS, "", { ...cookieOptions, maxAge: 0 });
      response.cookies.set(REFRESH, "", { ...cookieOptions, maxAge: 0 });
    } else {
      response.cookies.set(ACCESS, auth.access_token, { ...cookieOptions, maxAge: auth.expires_in });
      const refreshCookie = upstream.headers
        .getSetCookie()
        .find((value) => value.startsWith("adora_refresh="));
      if (!refreshCookie) return fail(502);
      response.cookies.set(
        REFRESH,
        refreshCookie.slice("adora_refresh=".length).split(";")[0]!,
        { ...cookieOptions, maxAge: 86400 * 7 },
      );
    }
    return response;
  } catch {
    return fail(503);
  }
}

export const GET = handle;
export const POST = handle;
export const PUT = handle;
export const DELETE = handle;
