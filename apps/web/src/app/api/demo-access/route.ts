import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { isSecureOrigin, resolveRequestOrigin } from "@/lib/backend-origin";
import {
  DEMO_GATE_COOKIE,
  DEMO_GATE_TTL_SECONDS,
  evaluateDemoGateConfig,
  mintDemoGateCookie,
  verifyDemoGateCookie,
  verifyDemoPasscode,
} from "@/lib/demo-access-gate";

const NO_STORE = { "Cache-Control": "no-store" };

export async function GET() {
  const gate = evaluateDemoGateConfig();
  if (gate.status === "disabled") {
    return NextResponse.json({ enabled: false, unlocked: true }, { status: 200, headers: NO_STORE });
  }
  if (gate.status === "misconfigured") {
    return NextResponse.json(
      { enabled: true, unlocked: false, misconfigured: true },
      { status: 503, headers: NO_STORE },
    );
  }
  const jar = await cookies();
  const unlocked = verifyDemoGateCookie(jar.get(DEMO_GATE_COOKIE)?.value, gate.signingKey);
  return NextResponse.json({ enabled: true, unlocked }, { status: 200, headers: NO_STORE });
}

export async function POST(request: Request) {
  const gate = evaluateDemoGateConfig();
  if (gate.status === "disabled") {
    return NextResponse.json({ unlocked: true }, { status: 200, headers: NO_STORE });
  }
  if (gate.status === "misconfigured") {
    return NextResponse.json(
      { message: "Cổng truy cập trình diễn chưa được cấu hình đầy đủ trên máy chủ." },
      { status: 503, headers: NO_STORE },
    );
  }

  const expectedOrigin = resolveRequestOrigin(request);
  const incomingOrigin = request.headers.get("origin");
  if (incomingOrigin && incomingOrigin !== expectedOrigin) {
    return NextResponse.json({ message: "Origin không hợp lệ." }, { status: 403, headers: NO_STORE });
  }

  let passcode = "";
  try {
    const raw = await request.text();
    if (raw.length > 512) {
      return NextResponse.json({ message: "Yêu cầu quá lớn." }, { status: 413, headers: NO_STORE });
    }
    const parsed = JSON.parse(raw) as { passcode?: unknown };
    if (typeof parsed.passcode === "string") {
      passcode = parsed.passcode;
    }
  } catch {
    return NextResponse.json({ message: "Dữ liệu không hợp lệ." }, { status: 400, headers: NO_STORE });
  }

  if (!verifyDemoPasscode(passcode, gate.passcode)) {
    return NextResponse.json(
      { message: "Mã truy cập trình diễn không chính xác." },
      { status: 401, headers: NO_STORE },
    );
  }

  const token = mintDemoGateCookie(gate.signingKey);
  const response = NextResponse.json({ unlocked: true }, { status: 200, headers: NO_STORE });
  response.cookies.set(DEMO_GATE_COOKIE, token, {
    httpOnly: true,
    secure: isSecureOrigin(expectedOrigin),
    sameSite: "lax",
    path: "/",
    maxAge: DEMO_GATE_TTL_SECONDS,
  });
  return response;
}

export async function DELETE(request: Request) {
  const expectedOrigin = resolveRequestOrigin(request);
  const incomingOrigin = request.headers.get("origin");
  if (incomingOrigin && incomingOrigin !== expectedOrigin) {
    return NextResponse.json({ message: "Origin không hợp lệ." }, { status: 403, headers: NO_STORE });
  }
  const response = NextResponse.json({ unlocked: false }, { status: 200, headers: NO_STORE });
  response.cookies.set(DEMO_GATE_COOKIE, "", {
    httpOnly: true,
    secure: isSecureOrigin(expectedOrigin),
    sameSite: "lax",
    path: "/",
    maxAge: 0,
  });
  return response;
}
