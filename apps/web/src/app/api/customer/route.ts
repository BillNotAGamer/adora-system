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
// Sealed by FastAPI; lets this browser follow its own OTP without disclosing whether an email exists.
const VERIFICATION = "adora_customer_verification";
const TICKET_HEADER = "x-adora-verification-ticket";
const VERIFICATION_MAX_AGE = 86400;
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

type SessionUser = { id: string; email: string; email_verified: boolean };

/** An account counts as signed in only after its email is verified. */
function sessionState(user: SessionUser) {
  return user.email_verified
    ? { user, can_restore: false }
    : { user: null, can_restore: false, pending_verification: { id: user.id, email: user.email } };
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
    const ticket = jar.get(VERIFICATION)?.value;
    const ticketHeader: Record<string, string> = ticket ? { [TICKET_HEADER]: ticket } : {};
    const keepTicket = (response: NextResponse, upstream: Response) => {
      const next = upstream.headers.get(TICKET_HEADER);
      if (next) {
        response.cookies.set(VERIFICATION, next, {
          ...cookieOptionsFor(origin),
          maxAge: VERIFICATION_MAX_AGE,
        });
      }
      return response;
    };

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
      if (action === "verification-status") {
        if (!ticket) return NextResponse.json({ status: "none" }, { headers: NO_STORE });
        const progress = await fetch(`${target}/api/v1/auth/verification-status`, {
          ...options,
          headers: hdr(ticketHeader),
        });
        if (progress.status === 404) return NextResponse.json({ status: "none" }, { headers: NO_STORE });
        return progress.ok
          ? NextResponse.json(await progress.json(), { headers: NO_STORE })
          : fail(progress.status);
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
        ? NextResponse.json(sessionState((await profile.json()) as SessionUser), { headers: NO_STORE })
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
      // The emailed code is the proof; a stale or different session must not get in its way.
      const upstream = await fetch(`${target}/api/v1/auth/verify-email-otp`, {
        ...options,
        method: "POST",
        headers: hdr({ "Content-Type": "application/json", ...ticketHeader }),
        body: JSON.stringify({ email: body.email, otp_code: body.otp_code }),
      });
      if (!upstream.ok) {
        if (upstream.status === 429) {
          return fail(
            429,
            "Bạn nhập sai quá nhiều lần hoặc quá nhanh. Đợi một lát hoặc yêu cầu mã OTP mới.",
          );
        }
        if (upstream.status === 400) {
          return fail(
            400,
            "Mã OTP không đúng, đã hết hạn hoặc đã được thay bằng mã mới.",
          );
        }
        return fail(upstream.status);
      }
      const response = NextResponse.json(
        { verified: true, message: "Đăng ký thành công. Email của bạn đã được xác minh." },
        { status: 200, headers: NO_STORE },
      );
      response.cookies.set(VERIFICATION, "", { ...cookieOptions, maxAge: 0 });
      return response;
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
      const upstream = await fetch(`${target}/api/v1/auth/resend-verification-otp`, {
        ...options,
        method: "POST",
        headers: hdr({ "Content-Type": "application/json", ...ticketHeader }),
        body: JSON.stringify({ email: body.email }),
      });
      if (!upstream.ok) {
        return upstream.status === 503
          ? fail(503, "ADORA chưa gửi được mã xác minh lúc này. Vui lòng thử lại sau ít phút.")
          : fail(upstream.status);
      }
      return keepTicket(
        NextResponse.json({ status: "queued" }, { status: 202, headers: NO_STORE }),
        upstream,
      );
    }

    if (body.action === "update-pending-email") {
      if (!access) return fail(401);
      const expectedCustomer = request.headers.get("x-adora-expected-customer");
      if (expectedCustomer) {
        const identity = await fetch(`${target}/api/v1/auth/me`, {
          ...options,
          headers: hdr({ Authorization: `Bearer ${access}` }),
        });
        if (!identity.ok) return fail(identity.status);
        const actual = (await identity.json()) as { id?: string };
        if (actual.id !== expectedCustomer) return fail(401);
      }
      const upstream = await fetch(`${target}/api/v1/auth/update-pending-email`, {
        ...options,
        method: "POST",
        headers: hdr({
          "Content-Type": "application/json",
          Authorization: `Bearer ${access}`,
          ...ticketHeader,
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
            "Không thể đổi email: email đã được dùng hoặc tài khoản đã xác minh.",
          );
        }
        return fail(upstream.status);
      }
      return keepTicket(
        NextResponse.json(sessionState((await upstream.json()) as SessionUser), {
          status: 200,
          headers: NO_STORE,
        }),
        upstream,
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
        if (!identity.ok) return fail(identity.status);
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
          return fail(422, "Mật khẩu mới phải khác mật khẩu cũ và đủ điều kiện.");
        }
        return fail(upstream.status);
      }
      const auth = await upstream.json();
      const response = NextResponse.json(
        {
          ...sessionState(auth.user),
          message: "Đã đổi mật khẩu và đăng xuất các thiết bị khác.",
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
      const response = keepTicket(
        NextResponse.json({ requires_verification: true }, { status: 202, headers: NO_STORE }),
        upstream,
      );
      // A leftover session must not stand in for the account being registered.
      response.cookies.set(ACCESS, "", { ...cookieOptions, maxAge: 0 });
      response.cookies.set(REFRESH, "", { ...cookieOptions, maxAge: 0 });
      return response;
    }
    if (!upstream.ok) {
      const failure =
        action === "register" && upstream.status === 503
          ? fail(503, "ADORA chưa thể gửi mã xác minh nên chưa tạo tài khoản. Vui lòng thử lại sau ít phút.")
          : fail(upstream.status);
      if (action === "refresh" && upstream.status === 401) {
        // This credential can never work again; keeping it would block the browser as a guest too.
        failure.cookies.set(ACCESS, "", { ...cookieOptions, maxAge: 0 });
        failure.cookies.set(REFRESH, "", { ...cookieOptions, maxAge: 0 });
      }
      return failure;
    }

    const auth = action === "logout" ? null : await upstream.json();
    const requiresVerification = action === "login" && !auth.user.email_verified;
    const response = NextResponse.json(
      action === "logout"
        ? { user: null, can_restore: false }
        : {
            ...sessionState(auth.user),
            ...(requiresVerification ? { requires_verification: true } : {}),
          },
      { headers: NO_STORE },
    );
    if (requiresVerification) {
      // Accounts created before verification was required receive a code as soon as they sign in.
      const sent = await fetch(`${target}/api/v1/auth/resend-verification-otp`, {
        ...options,
        method: "POST",
        headers: hdr({ "Content-Type": "application/json" }),
        body: JSON.stringify({ email: auth.user.email }),
      }).catch(() => null);
      if (sent?.ok) keepTicket(response, sent);
      else response.cookies.set(VERIFICATION, "", { ...cookieOptions, maxAge: 0 });
    }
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
