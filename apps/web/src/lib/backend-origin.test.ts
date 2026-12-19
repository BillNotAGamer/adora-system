import assert from "node:assert/strict";
import test from "node:test";

import {
  buildBackendHeaders,
  CLOUD_BACKEND_TIMEOUT_MS,
  resolveBackendConfig,
  resolveRequestBackend,
  resolveRequestOrigin,
  trustedClientIp,
  verifyAttestedBackend,
} from "./backend-origin.ts";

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
  const req = new Request("https://adora-system-five.vercel.app/api/customer", {
    headers: {
      host: "adora-system-five.vercel.app",
      "x-forwarded-host": "adora-system-five.vercel.app",
      "x-forwarded-proto": "https",
    },
  });

  const verified = await verifyAttestedBackend(req, {
    ADORA_BACKEND_BASE_URL: "https://adora-api.onrender.com",
    ADORA_ORIGIN_AUTH_SECRET: STRONG_SECRET,
  });
  assert.equal(verified.target, "https://adora-api.onrender.com");
  assert.equal(verified.origin, "https://adora-system-five.vercel.app");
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
      "x-forwarded-host": "adora-system-five.vercel.app",
      "x-forwarded-proto": "https",
    },
  });
  assert.equal(resolveRequestOrigin(req), "https://adora-system-five.vercel.app");
});

test("academic access gate artifacts and passcode env requirements are permanently removed while preserving origin auth", async () => {
  const fs = await import("node:fs");
  const path = await import("node:path");
  const webRoot = process.cwd();

  const removedFiles = [
    "src/proxy.ts",
    "src/lib/demo-access-gate.ts",
    "src/app/demo-access/page.tsx",
    "src/app/api/demo-access/route.ts",
  ];
  for (const rel of removedFiles) {
    assert.equal(fs.existsSync(path.resolve(webRoot, rel)), false, `${rel} must be removed`);
  }

  const nextConfigSource = fs.readFileSync(path.resolve(webRoot, "next.config.ts"), "utf8");
  assert.equal(nextConfigSource.includes('source: "/demo-access"'), true);
  assert.equal(nextConfigSource.includes('destination: "/"'), true);

  // Origin authentication between BFF and remote HTTPS backend remains enforced without any gate env vars
  const remote = resolveBackendConfig({
    ADORA_BACKEND_BASE_URL: "https://adora-api.onrender.com",
    ADORA_ORIGIN_AUTH_SECRET: STRONG_SECRET,
  });
  assert.equal(remote.isRemoteHttps, true);
  assert.equal(remote.originAuthToken, STRONG_SECRET);
  assert.equal(CLOUD_BACKEND_TIMEOUT_MS >= 45000 && CLOUD_BACKEND_TIMEOUT_MS <= 55000, true);
});

test("visitor address is forwarded only from Vercel's own headers and only with the origin token", () => {
  const request = new Request("https://adora-system-five.vercel.app/api/customer", {
    headers: {
      "x-forwarded-for": "6.6.6.6",
      "x-adora-client-ip": "6.6.6.6",
      "x-vercel-forwarded-for": "203.0.113.7",
      "x-real-ip": "203.0.113.7",
    },
  });
  const cloud = {
    VERCEL: "1",
    ADORA_BACKEND_BASE_URL: "https://adora-api.onrender.com",
    ADORA_ORIGIN_AUTH_SECRET: STRONG_SECRET,
  };
  assert.equal(trustedClientIp(request, cloud), "203.0.113.7");
  assert.equal(
    buildBackendHeaders(resolveRequestBackend(request, cloud))["X-Adora-Client-IP"],
    "203.0.113.7",
  );
  // Outside Vercel the same headers are plain client input.
  assert.equal(trustedClientIp(request, {}), null);
  // Without the origin secret the API would ignore it, so it is not sent.
  assert.equal(
    buildBackendHeaders({ ...resolveBackendConfig({ ADORA_DEMO_API_BASE_URL: "http://127.0.0.1:8160" }), clientIp: "203.0.113.7" })[
      "X-Adora-Client-IP"
    ],
    undefined,
  );
});
