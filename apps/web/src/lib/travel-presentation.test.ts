import test from "node:test";
import assert from "node:assert/strict";
import { travelDate, travelTimestamp } from "./travel-presentation.ts";

test("Vietnamese date display preserves ISO date identity and explicit local timezone", () => {
  assert.equal(travelDate("2026-12-10"), "10/12/2026");
  assert.equal(travelDate("bad"), "Ngày chưa xác định");
  assert.equal(travelTimestamp("2026-12-09T18:30:00Z"), "01:30 10/12/2026 (UTC+7)");
  assert.equal(travelTimestamp("bad"), "Thời điểm chưa xác định");
});
