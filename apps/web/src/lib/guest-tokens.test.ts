import assert from "node:assert/strict";
import test from "node:test";

import {
  addGuestToken,
  CONCIERGE_GUEST_COOKIE,
  dropGuestToken,
  needsSessionRenewal,
  readGuestBag,
  refusedStatus,
  serializeGuestBag,
} from "./guest-tokens.ts";

const A = "00000000-0000-4000-8000-00000000000a";
const B = "00000000-0000-4000-8000-00000000000b";

test("two cookies of the same name never hide each other's drafts", () => {
  const first = encodeURIComponent(serializeGuestBag({ latest: "token-a", byId: { [A]: "token-a" } }));
  const second = encodeURIComponent(serializeGuestBag({ latest: "token-b", byId: { [B]: "token-b" } }));
  const bag = readGuestBag(
    `other=1; ${CONCIERGE_GUEST_COOKIE}=${first}; ${CONCIERGE_GUEST_COOKIE}=${second}`,
    CONCIERGE_GUEST_COOKIE,
  );
  assert.deepEqual(bag.byId, { [A]: "token-a", [B]: "token-b" });
  assert.deepEqual(readGuestBag(null, CONCIERGE_GUEST_COOKIE), { latest: null, byId: {} });
});

test("attaching one draft keeps the proofs of the others", () => {
  const bag = addGuestToken(addGuestToken({ latest: null, byId: {} }, A, "token-a"), B, "token-b");
  assert.deepEqual(dropGuestToken(bag, B), { latest: "token-a", byId: { [A]: "token-a" } });
  assert.deepEqual(dropGuestToken({ latest: "token-a", byId: { [A]: "token-a" } }, A), {
    latest: null,
    byId: {},
  });
});

test("an expired access cookie asks for renewal instead of reading as a guest", () => {
  const base = {
    hasAccess: false,
    hasRefresh: true,
    expectedCustomer: null,
    guestTokenForDraft: undefined,
  };
  assert.equal(needsSessionRenewal(base), true);
  assert.equal(needsSessionRenewal({ ...base, hasAccess: true }), false);
  assert.equal(needsSessionRenewal({ ...base, guestTokenForDraft: "proof" }), false);
  assert.equal(needsSessionRenewal({ ...base, hasRefresh: false }), false);
  assert.equal(needsSessionRenewal({ ...base, hasRefresh: false, expectedCustomer: A }), true);
});

test("a leftover proof for a claimed draft asks for renewal, not 'not found'", () => {
  const expired = { hasAccess: false, hasRefresh: true };
  assert.equal(refusedStatus(404, expired), 401);
  assert.equal(refusedStatus(403, expired), 401);
  assert.equal(refusedStatus(409, expired), 409);
  assert.equal(refusedStatus(404, { hasAccess: true, hasRefresh: true }), 404);
  assert.equal(refusedStatus(404, { hasAccess: false, hasRefresh: false }), 404);
});
