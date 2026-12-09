import assert from "node:assert/strict";
import test from "node:test";

import {
  buildBackendHeaders,
  CLOUD_BACKEND_TIMEOUT_MS,
  resolveBackendConfig,
  resolveRequestOrigin,
  verifyAttestedBackend,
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
      ADORA_BACKEND_BASE_URL: "http://adora-api.onrender.com",
      ADORA_ORIGIN_AUTH_SECRET: STRONG_SECRET,
    }),
  );

  // Remote HTTPS without origin secret fails closed
  assert.throws(() =>
    resolveBackendConfig({
      ADORA_BACKEND_BASE_URL: "https://adora-api.onrender.com",
    }),
  );

  // Remote HTTPS with embedded credentials or path is rejected
  assert.throws(() =>
    resolveBackendConfig({
      ADORA_BACKEND_BASE_URL: "https://user:pass@adora-api.onrender.com",
      ADORA_ORIGIN_AUTH_SECRET: STRONG_SECRET,
    }),
  );

  // Remote HTTPS with strong origin secret succeeds and prioritizes ADORA_BACKEND_BASE_URL
  const remote = resolveBackendConfig({
    ADORA_BACKEND_BASE_URL: "https://adora-api.onrender.com/",
    ADORA_DEMO_API_BASE_URL: "http://127.0.0.1:8160",
    ADORA_ORIGIN_AUTH_SECRET: STRONG_SECRET,
  });
  assert.equal(remote.origin, "https://adora-api.onrender.com");
  assert.equal(remote.isRemoteHttps, true);
  assert.equal(remote.originAuthToken, STRONG_SECRET);

  const headers = buildBackendHeaders(remote, { "Content-Type": "application/json" });
  assert.equal(headers["X-Adora-Origin-Token"], STRONG_SECRET);
  assert.equal(headers["ngrok-skip-browser-warning"], undefined);
});

test("verifyAttestedBackend supports managed cloud HTTPS Render origin without local disposable token", async () => {
  const req = new Request("https://adora.name.vn/api/customer", {
    headers: {
      host: "adora.name.vn",
      "x-forwarded-host": "adora.name.vn",
      "x-forwarded-proto": "https",
    },
  });

  const verified = await verifyAttestedBackend(req, {
    ADORA_BACKEND_BASE_URL: "https://adora-api.onrender.com",
    ADORA_ORIGIN_AUTH_SECRET: STRONG_SECRET,
  });
  assert.equal(verified.target, "https://adora-api.onrender.com");
  assert.equal(verified.origin, "https://adora.name.vn");
  assert.equal(verified.config.isRemoteHttps, true);

  // Local loopback target still requires explicit local attestation token
  await assert.rejects(
    verifyAttestedBackend(req, {
      ADORA_DEMO_API_BASE_URL: "http://127.0.0.1:8160",
    }),
    /ADORA_CUSTOMER_LOCAL_ATTESTATION/,
  );
});

test("resolveRequestOrigin respects Vercel x-forwarded-proto and x-forwarded-host", () => {
  const req = new Request("http://internal-host:3000/api/customer", {
    headers: {
      host: "internal-host:3000",
      "x-forwarded-host": "adora.name.vn",
      "x-forwarded-proto": "https",
    },
  });
  assert.equal(resolveRequestOrigin(req), "https://adora.name.vn");
});

test("demo access gate fails closed when misconfigured and validates HMAC cookies in constant time", () => {
  assert.equal(evaluateDemoGateConfig({}).status, "disabled");
  assert.equal(
    evaluateDemoGateConfig({
      ADORA_DEMO_ACCESS_GATE_ENABLED: "true",
      ADORA_DEMO_ACCESS_PASSCODE: "short",
    }).status,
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

test("academic access gate proxy matcher exempts self-hosted WOFF2 fonts while gating app and API routes", async () => {
  const fs = await import("node:fs");
  const path = await import("node:path");
  const proxySource = fs.readFileSync(
    path.resolve(process.cwd(), "src/proxy.ts"),
    "utf8",
  );
  assert.equal(proxySource.includes('pathname.startsWith("/fonts/")'), true);
  assert.equal(proxySource.includes("images/|fonts/"), true);
  assert.equal(CLOUD_BACKEND_TIMEOUT_MS >= 45000 && CLOUD_BACKEND_TIMEOUT_MS <= 55000, true);
});
