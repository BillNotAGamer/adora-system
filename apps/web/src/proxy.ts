import { NextResponse, type NextRequest } from "next/server";

import {
  DEMO_GATE_COOKIE,
  evaluateDemoGateConfig,
  sanitizeDemoNextPath,
  verifyDemoGateCookie,
} from "@/lib/demo-access-gate";

const PUBLIC_PATHS = new Set(["/demo-access", "/api/demo-access", "/favicon.ico", "/robots.txt"]);

export function proxy(request: NextRequest) {
  const gate = evaluateDemoGateConfig();
  if (gate.status === "disabled") {
    return NextResponse.next();
  }

  const { pathname, search } = request.nextUrl;
  if (
    pathname.startsWith("/_next/") ||
    pathname.startsWith("/fonts/") ||
    PUBLIC_PATHS.has(pathname)
  ) {
    return NextResponse.next();
  }

  // Fail closed when gate is enabled without valid server-side configuration
  if (gate.status === "misconfigured") {
    if (pathname.startsWith("/api/")) {
      return NextResponse.json(
        { message: "Instructor demonstration access gate is not configured." },
        { status: 503, headers: { "Cache-Control": "no-store" } },
      );
    }
    return new NextResponse(
      "ADORA instructor demonstration access gate is enabled but not configured.",
      { status: 503, headers: { "Cache-Control": "no-store", "Content-Type": "text/plain; charset=utf-8" } },
    );
  }

  const cookieVal = request.cookies.get(DEMO_GATE_COOKIE)?.value;
  if (verifyDemoGateCookie(cookieVal, gate.signingKey)) {
    return NextResponse.next();
  }

  if (pathname.startsWith("/api/")) {
    return NextResponse.json(
      { message: "Vui lòng xác thực mã truy cập trình diễn trước khi sử dụng hệ thống." },
      { status: 401, headers: { "Cache-Control": "no-store" } },
    );
  }

  const nextPath = sanitizeDemoNextPath(`${pathname}${search}`);
  const redirectUrl = request.nextUrl.clone();
  redirectUrl.pathname = "/demo-access";
  redirectUrl.search = nextPath !== "/" ? `?next=${encodeURIComponent(nextPath)}` : "";
  return NextResponse.redirect(redirectUrl);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|images/|fonts/).*)"],
};
