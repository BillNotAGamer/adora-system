import assert from "node:assert/strict";
import test from "node:test";

import { OWNER_FACTS, UNPUBLISHED, ownerFact } from "./owner-facts.ts";

test("a fact the owner has not supplied is shown as unpublished, never blank or guessed", () => {
  assert.equal(ownerFact(null), UNPUBLISHED);
  assert.equal(ownerFact("  "), UNPUBLISHED);
  assert.equal(ownerFact("9:00–17:00"), "9:00–17:00");
  for (const value of Object.values(OWNER_FACTS)) assert.ok(value === null || value.trim().length > 0);
});
