import assert from "node:assert/strict";
import test from "node:test";

import {
  computeBudgetBreakdown,
  coverageBadgeVi,
  formatBudgetVnd,
} from "./discovery-survey.ts";

test("computeBudgetBreakdown distinguishes total_group from per_person cleanly", () => {
  const group = computeBudgetBreakdown(9_000_000, "total_group", 3);
  assert.equal(group.groupVnd, 9_000_000);
  assert.equal(group.perPersonVnd, 3_000_000);

  const perPerson = computeBudgetBreakdown(3_500_000, "per_person", 4);
  assert.equal(perPerson.groupVnd, 14_000_000);
  assert.equal(perPerson.perPersonVnd, 3_500_000);

  const empty = computeBudgetBreakdown(null, "total_group", 2);
  assert.equal(empty.groupVnd, null);
  assert.equal(empty.perPersonVnd, null);
});

test("coverageBadgeVi truthfully distinguishes itinerary-ready from unavailable categories", () => {
  assert.equal(coverageBadgeVi("itinerary_ready").tone, "ready");
  assert.equal(coverageBadgeVi("unavailable_in_current_dataset").tone, "empty");
  assert.match(coverageBadgeVi("unavailable_in_current_dataset").label, /Chưa có dữ liệu/);
});

test("formatBudgetVnd handles null honestly without fabricating prices", () => {
  assert.equal(formatBudgetVnd(null), "Chưa xác định");
  assert.match(formatBudgetVnd(100_000), /100\.000 VND|100,000 VND/);
});
