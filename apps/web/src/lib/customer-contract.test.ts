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
