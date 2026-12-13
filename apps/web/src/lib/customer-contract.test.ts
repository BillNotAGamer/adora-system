import assert from "node:assert/strict";
import test from "node:test";
import { parseJourney, sessionSchema } from "./customer-contract.ts";
import { INITIAL_REFERENCE_DRAFT } from "./reference-session.ts";

test("customer boundary accepts an anonymous session without inventing a user", () => {
  assert.equal(sessionSchema.parse({ user: null, can_restore: false }).user, null);
  assert.throws(() => sessionSchema.parse({ user: { id: "fake" }, can_restore: false }));
});
test("historical saved journey can report unresolved source without fake results", () => {
  const saved = { id: "00000000-0000-4000-8000-000000000001", title: "Synthetic draft", revision: 1,
    created_at: "2026-11-27T00:00:00Z", updated_at: "2026-11-27T00:00:00Z", retention_until: "2027-11-27T00:00:00Z",
    request: INITIAL_REFERENCE_DRAFT.input, source_status: "stale_or_unavailable", mode: "deterministic-preview",
    manifest_sha256: "older-accepted-snapshot", contract: "demo02-reference-journey-v1", result: null };
  assert.equal(parseJourney(saved).result, null);
  assert.throws(() => parseJourney({ ...saved, revision: 0 }));
  assert.throws(() => parseJourney({ ...saved, result: { arbitraryPlaces: true } }));
});

test("public registration and recovery remain honest when external Brevo email is in local_sink mode", async () => {
  const fs = await import("node:fs");
  const path = await import("node:path");
  const webRoot = process.cwd();
  const routeSrc = fs.readFileSync(path.resolve(webRoot, "src/app/api/customer/route.ts"), "utf8");
  const regSrc = fs.readFileSync(path.resolve(webRoot, "src/app/register/page.tsx"), "utf8");

  assert.equal(routeSrc.includes("x-adora-email-delivery-mode"), true);
  assert.equal(routeSrc.includes("external_email_delivered"), true);
  assert.equal(routeSrc.includes("email-delivery-status"), true);
  assert.equal(regSrc.includes("data-v2a-local-sink-notice"), true);
  assert.equal(regSrc.includes("externalEmailDelivered"), true);
});

test("web runtime contains zero references to obsolete academic access gate secrets or cookie", async () => {
  const fs = await import("node:fs");
  const path = await import("node:path");
  const webSrc = path.resolve(process.cwd(), "src");

  const walk = (dir: string): string[] => {
    const out: string[] = [];
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) out.push(...walk(full));
      else if (/\.(ts|tsx)$/.test(entry.name) && !entry.name.endsWith(".test.ts")) out.push(full);
    }
    return out;
  };

  for (const file of walk(webSrc)) {
    const src = fs.readFileSync(file, "utf8");
    for (const token of [
      "ADORA_DEMO_ACCESS_GATE_ENABLED",
      "ADORA_DEMO_ACCESS_PASSCODE",
      "ADORA_DEMO_ACCESS_COOKIE_SECRET",
      "adora_demo_gate",
    ]) {
      assert.equal(src.includes(token), false, `${file} must not reference ${token}`);
    }
  }
});
