import assert from "node:assert/strict";
import test from "node:test";

import { deliveryNotice, nextPollDelayMs } from "./verification-status.ts";

test("each delivery state has one honest, actionable notice", () => {
  assert.match(deliveryNotice("queued", "a@example.com").text, /đang xử lý.*a@example\.com/);
  const accepted = deliveryNotice("accepted", "a@example.com");
  assert.equal(accepted.tone, "info");
  assert.match(accepted.text, /kiểm tra hộp thư/);
  assert.doesNotMatch(accepted.text, /đã nhận được|đã đến/);
  for (const state of ["failed", "expired"] as const) {
    assert.equal(deliveryNotice(state, "").tone, "error");
    assert.match(deliveryNotice(state, "").text, /Gửi lại mã/);
  }
  assert.equal(deliveryNotice("verified", "").tone, "success");
  assert.match(deliveryNotice("none", "").text, /yêu cầu mã mới/);
});

test("polling continues only while the state can change", () => {
  assert.equal(nextPollDelayMs({ status: "queued" }), 3000);
  assert.equal(nextPollDelayMs({ status: "failed" }), 10000);
  assert.equal(nextPollDelayMs({ status: "accepted", expires_in_seconds: 20 }), 21000);
  for (const status of ["none", "expired", "verified"] as const) assert.equal(nextPollDelayMs({ status }), null);
});
