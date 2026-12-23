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

test("registration always continues to email verification and never falls back to a local sink", async () => {
  const fs = await import("node:fs");
  const path = await import("node:path");
  const read = (file: string) => fs.readFileSync(path.resolve(process.cwd(), "src", file), "utf8");
  const pages = ["register", "verify-email", "login", "forgot-password"].map((name) => `app/${name}/page.tsx`);
  for (const file of ["app/api/customer/route.ts", ...pages, "components/concierge/live-concierge-experience.tsx"]) {
    const source = read(file);
    for (const phrase of ["local_sink", "local-sink", "tạm chưa bật", "vẫn có thể đăng nhập", "đăng nhập ngay và xác minh"]) {
      assert.equal(source.includes(phrase), false, `${file} must not contain ${phrase}`);
    }
  }
  assert.equal(read("app/register/page.tsx").includes('buildAuthHref("/verify-email"'), true);
  assert.equal(read("app/login/page.tsx").includes("requires_verification"), true);
  // The verification page renders one notice region, so messages cannot contradict each other.
  assert.equal(read("app/verify-email/page.tsx").split("data-v2a-verify-notice").length - 1, 1);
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
