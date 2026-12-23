import assert from "node:assert/strict";
import test from "node:test";
import { loopbackPreviewUrl, parseReferenceResult, referenceRequestSchema } from "./reference-planning.ts";
import { INITIAL_REFERENCE_DRAFT } from "./reference-session.ts";

test("reference inputs are bounded, typed and reject unknown claims", () => {
  const input = INITIAL_REFERENCE_DRAFT.input;
  assert.equal(referenceRequestSchema.safeParse(input).success, true);
  for (const patch of [{ days: 8 }, { days: "3" }, { price: 0 }, { interests: [] }, { notes: "x".repeat(1001) }])
    assert.equal(referenceRequestSchema.safeParse({ ...input, ...patch }).success, false);
});
test("proxy target is explicit loopback only and cannot carry credentials", () => {
  assert.equal(loopbackPreviewUrl("http://127.0.0.1:8110"), "http://127.0.0.1:8110/api/v1/demo-planning/preview");
  for (const target of [undefined, "https://example.com", "http://user:password@localhost", "http://localhost/cloud", "http://localhost?key=secret"])
    assert.throws(() => loopbackPreviewUrl(target));
});
test("runtime responses must be honest, pinned and structurally valid", () => {
  const empty = { mode: "deterministic-preview", status: "partial", request: INITIAL_REFERENCE_DRAFT.input,
    batch: "coverage-20261126-final-v2", manifest_sha256: "fa7551ff3044a8d755aeaf17eb1f103baacfb7581e10dc6cff42b9db31286159",
    eligibility_version: "demo01-reference-v1", considered: 0, eligible: 0, rejection_counts: {},
    days: [1, 2, 3].map(day => ({ day, area: "unresolved", visits: [] })), warnings: [], total_price_vnd: null };
  assert.equal(parseReferenceResult(empty).status, "partial");
  for (const patch of [{ mode: "live-ai" }, { total_price_vnd: 0 }, { manifest_sha256: "unverified" }, { days: [] }])
    assert.throws(() => parseReferenceResult({ ...empty, ...patch }));
});
