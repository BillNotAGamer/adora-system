import { createHash, createHmac, timingSafeEqual } from "node:crypto";

export const DEMO_GATE_COOKIE = "adora_demo_gate";
export const DEMO_GATE_TTL_SECONDS = 6 * 60 * 60; // 6 hours max session window
const MIN_PASSCODE_LENGTH = 12;

export type DemoGateConfigState =
  | { status: "disabled" }
  | { status: "misconfigured"; reason: string }
  | { status: "enabled"; passcode: string; signingKey: Buffer };

export function evaluateDemoGateConfig(
  env: Record<string, string | undefined> = process.env,
): DemoGateConfigState {
  const enabledRaw = (env.ADORA_DEMO_ACCESS_GATE_ENABLED || "").trim().toLowerCase();
  if (enabledRaw !== "true" && enabledRaw !== "1") {
    return { status: "disabled" };
  }
  const passcode = (env.ADORA_DEMO_ACCESS_PASSCODE || "").trim();
  if (passcode.length < MIN_PASSCODE_LENGTH) {
    return {
      status: "misconfigured",
      reason: "ADORA_DEMO_ACCESS_PASSCODE (>=12 chars) is required when demo gate is enabled",
    };
  }
  const cookieSecret = (env.ADORA_DEMO_ACCESS_COOKIE_SECRET || "").trim();
  const keyMaterial =
    cookieSecret.length >= 24
      ? cookieSecret
      : `adora-demo-gate-hmac-v1:${passcode}`;
  const signingKey = createHash("sha256").update(keyMaterial, "utf8").digest();
  return { status: "enabled", passcode, signingKey };
}

export function verifyDemoPasscode(candidate: string, expectedPasscode: string): boolean {
  const trimmed = candidate.trim();
  if (!trimmed || !expectedPasscode) return false;
  const a = createHash("sha256").update(trimmed, "utf8").digest();
  const b = createHash("sha256").update(expectedPasscode, "utf8").digest();
  return timingSafeEqual(a, b);
}

export function mintDemoGateCookie(
  signingKey: Buffer,
  nowUnixSec: number = Math.floor(Date.now() / 1000),
  ttlSeconds: number = DEMO_GATE_TTL_SECONDS,
): string {
  const exp = nowUnixSec + ttlSeconds;
  const payload = `v1.${exp}`;
  const sig = createHmac("sha256", signingKey).update(payload, "utf8").digest("hex");
  return `${payload}.${sig}`;
}

export function verifyDemoGateCookie(
  token: string | undefined,
  signingKey: Buffer,
  nowUnixSec: number = Math.floor(Date.now() / 1000),
): boolean {
  if (!token) return false;
  const parts = token.split(".");
  if (parts.length !== 3) return false;
  const [ver, expRaw, sigHex] = parts;
  if (ver !== "v1" || !expRaw || !/^\d+$/.test(expRaw) || !sigHex || !/^[a-f0-9]{64}$/.test(sigHex)) {
    return false;
  }
  const exp = Number(expRaw);
  if (!Number.isFinite(exp) || exp <= nowUnixSec) return false;
  const payload = `${ver}.${expRaw}`;
  const expectedHex = createHmac("sha256", signingKey).update(payload, "utf8").digest("hex");
  const providedBuf = Buffer.from(sigHex, "hex");
  const expectedBuf = Buffer.from(expectedHex, "hex");
  if (providedBuf.length !== expectedBuf.length) return false;
  return timingSafeEqual(providedBuf, expectedBuf);
}

export function sanitizeDemoNextPath(raw: string | null | undefined): string {
  if (!raw) return "/";
  const trimmed = raw.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//") || trimmed.includes("\\")) {
    return "/";
  }
  if (trimmed.startsWith("/demo-access") || trimmed.startsWith("/api/")) {
    return "/";
  }
  return trimmed;
}
