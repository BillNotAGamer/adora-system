import assert from "node:assert/strict";
import test from "node:test";

import {
  buildBackendHeaders,
  resolveBackendConfig,
  resolveRequestOrigin,
} from "./backend-origin.ts";
import {
  evaluateDemoGateConfig,
  mintDemoGateCookie,
  sanitizeDemoNextPath,
  verifyDemoGateCookie,
  verifyDemoPasscode,
} from "./demo-access-gate.ts";

const STRONG_SECRET = "adora-origin-auth-test-secret-0123456789abcdef";

test("resolveBackendConfig allows local loopback without origin secret and enforces HTTPS + secret for remote", () => {
  const local = resolveBackendConfig({ ADORA_DEMO_API_BASE_URL: "http://127.0.0.1:8160" });
  assert.equal(local.origin, "http://127.0.0.1:8160");
  assert.equal(local.isRemoteHttps, false);
  assert.equal(local.originAuthToken, null);

  // Remote HTTP is strictly rejected
  assert.throws(() =>
    resolveBackendConfig({
      ADORA_BACKEND_BASE_URL: "http://demo-api.example.com",
      ADORA_ORIGIN_AUTH_SECRET: STRONG_SECRET,
    }),
  );

  // Remote HTTPS without origin secret fails closed
  assert.throws(() =>
    resolveBackendConfig({
      ADORA_BACKEND_BASE_URL: "https://demo-api.example.com",
    }),
  );

  // Remote HTTPS with embedded credentials or path is rejected
  assert.throws(() =>
    resolveBackendConfig({
      ADORA_BACKEND_BASE_URL: "https://user:pass@demo-api.example.com",
      ADORA_ORIGIN_AUTH_SECRET: STRONG_SECRET,
    }),
  );

  // Remote HTTPS with strong origin secret succeeds and prioritizes ADORA_BACKEND_BASE_URL
  const remote = resolveBackendConfig({
    ADORA_BACKEND_BASE_URL: "https://adora-demo-api.example.com/",
    ADORA_DEMO_API_BASE_URL: "http://127.0.0.1:8160",
    ADORA_ORIGIN_AUTH_SECRET: STRONG_SECRET,
  });
  assert.equal(remote.origin, "https://adora-demo-api.example.com");
  assert.equal(remote.isRemoteHttps, true);
  assert.equal(remote.originAuthToken, STRONG_SECRET);

  const headers = buildBackendHeaders(remote, { "Content-Type": "application/json" });
  assert.equal(headers["X-Adora-Origin-Token"], STRONG_SECRET);
  assert.equal(headers["ngrok-skip-browser-warning"], undefined);

  const ngrokCfg = resolveBackendConfig({
    ADORA_BACKEND_BASE_URL: "https://adora-demo.ngrok-free.app",
    ADORA_ORIGIN_AUTH_SECRET: STRONG_SECRET,
  });
  assert.equal(buildBackendHeaders(ngrokCfg)["ngrok-skip-browser-warning"], "1");
});

test("resolveRequestOrigin respects Vercel x-forwarded-proto and x-forwarded-host", () => {
  const req = new Request("http://internal-host:3000/api/customer", {
    headers: {
      host: "internal-host:3000",
      "x-forwarded-host": "adora-system-five.vercel.app",
      "x-forwarded-proto": "https",
    },
  });
  assert.equal(resolveRequestOrigin(req), "https://adora-system-five.vercel.app");
});

test("demo access gate fails closed when misconfigured and validates HMAC cookies in constant time", () => {
  assert.equal(evaluateDemoGateConfig({}).status, "disabled");
  assert.equal(
    evaluateDemoGateConfig({ ADORA_DEMO_ACCESS_GATE_ENABLED: "true", ADORA_DEMO_ACCESS_PASSCODE: "short" }).status,
    "misconfigured",
  );

  const cfg = evaluateDemoGateConfig({
    ADORA_DEMO_ACCESS_GATE_ENABLED: "true",
    ADORA_DEMO_ACCESS_PASSCODE: "AdoraInstructorDemo!2026",
  });
  assert.equal(cfg.status, "enabled");
  if (cfg.status !== "enabled") return;

  assert.equal(verifyDemoPasscode("AdoraInstructorDemo!2026", cfg.passcode), true);
  assert.equal(verifyDemoPasscode("WrongPasscode!2026", cfg.passcode), false);

  const now = 1_800_000_000;
  const cookie = mintDemoGateCookie(cfg.signingKey, now, 3600);
  assert.equal(verifyDemoGateCookie(cookie, cfg.signingKey, now + 100), true);
  assert.equal(verifyDemoGateCookie(cookie, cfg.signingKey, now + 3601), false);
  assert.equal(verifyDemoGateCookie(`${cookie.slice(0, -1)}0`, cfg.signingKey, now + 100), false);

  assert.equal(sanitizeDemoNextPath("/destinations/ha-noi"), "/destinations/ha-noi");
  assert.equal(sanitizeDemoNextPath("//evil.example.com"), "/");
  assert.equal(sanitizeDemoNextPath("/api/admin"), "/");
});
