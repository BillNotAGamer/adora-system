import assert from "node:assert/strict";
import test from "node:test";

import {
  destinationHeroImage,
  formatMinutes,
  formatVnd,
  isNearBottom,
  modeBadgeCopy,
  parseSseBuffer,
} from "./concierge-v2.ts";

test("parseSseBuffer decodes chunked SSE frames and preserves trailing remainder", () => {
  const first =
    'event: status\ndata: {"mode":"live-ai","streaming_active":true}\n\n' +
    'event: delta\ndata: {"text":"Xin chào "}\n\n' +
    'event: delta\ndata: {"text":"Đà ';
  const r1 = parseSseBuffer(first);
  assert.equal(r1.frames.length, 2);
  assert.equal(r1.frames[0]?.event, "status");
  assert.deepEqual(r1.frames[1]?.data, { text: "Xin chào " });
  assert.ok(r1.remainder.includes("Đà "));

  const r2 = parseSseBuffer(r1.remainder + 'Lạt"}\n\n');
  assert.equal(r2.frames.length, 1);
  assert.deepEqual(r2.frames[0]?.data, { text: "Đà Lạt" });
  assert.equal(r2.remainder, "");
});

test("isNearBottom prevents forced autoscroll when user reads earlier messages", () => {
  assert.equal(isNearBottom(920, 400, 1400), true);
  assert.equal(isNearBottom(200, 400, 1400), false);
});

test("modeBadgeCopy distinguishes live AI from honest fallback states", () => {
  assert.equal(modeBadgeCopy("live-ai", "live-gemini-verified", true).tone, "live");
  assert.equal(
    modeBadgeCopy("fallback", "provider-authorization-required", false).tone,
    "fallback",
  );
  assert.equal(modeBadgeCopy("fallback", "security-guard-blocked", false).tone, "guard");
});

test("formatters keep unknown prices honest and format VND/durations cleanly", () => {
  assert.equal(formatVnd(null), "Chưa xác minh");
  assert.ok(formatVnd(900000).includes("900.000"));
  assert.equal(formatMinutes(0), "Nội vùng");
  assert.equal(formatMinutes(130), "2g 10p");
  assert.equal(destinationHeroImage("dalat"), "/images/discover/dalat-lake-dusk.webp");
});
