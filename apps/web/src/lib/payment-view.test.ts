import assert from "node:assert/strict";
import test from "node:test";

import { AFTER_EXPIRY_MS, nextPollDelay, transferSummary, type Payment } from "./payment-view.ts";

const now = Date.parse("2026-12-20T03:00:00Z");
const at = (offset: number) => new Date(now + offset).toISOString();
const payment = (patch: Partial<Payment>): Payment => ({
  status: "pending", charge_amount: 148_500, received_amount: 0, transferred_amount: 0,
  refunded_amount: 0, review_reason: null, journey_id: "j", can_start_new_order: false,
  expires_at: at(900_000), payment_reference: null, transfer_description: null, qr_url: null,
  bank: null, account_number: null, account_name: null, ...patch,
});

test("the payment page keeps checking until the code expires, however many reads fail", () => {
  for (const failures of [0, 1, 5, 50]) {
    const delay = nextPollDelay(payment({}), failures, now);
    assert.ok(delay !== null && delay <= 30_000);
  }
  // Read again the moment the deadline passes so the page says expired on time.
  assert.equal(nextPollDelay(payment({ expires_at: at(2_000) }), 0, now), 3_000);
  assert.ok(nextPollDelay(payment({ status: "expired", expires_at: at(-1_000) }), 0, now));
  assert.equal(nextPollDelay(payment({ status: "expired", expires_at: at(-AFTER_EXPIRY_MS) }), 0, now), null);
  assert.ok(nextPollDelay(null, 9, now));
});

test("finished orders stop checking and reviews are followed slowly", () => {
  for (const status of ["paid", "cancelled", "refunded", "closed"] as const)
    assert.equal(nextPollDelay(payment({ status }), 0, now), null);
  assert.equal(nextPollDelay(payment({ status: "manual_review", expires_at: at(-9e6) }), 0, now), 60_000);
});

test("customers see the money the bank reported, not zero", () => {
  assert.equal(transferSummary(payment({})), null);
  const review = transferSummary(payment({ status: "manual_review", transferred_amount: 100_000, review_reason: "underpaid" }));
  assert.match(review ?? "", /100\.000\u00a0₫.*148\.500\u00a0₫.*thấp hơn/);
  const refunded = transferSummary(payment({ status: "refunded", transferred_amount: 148_500, refunded_amount: 148_500 }));
  assert.match(refunded ?? "", /hoàn 148\.500\u00a0₫ theo chứng từ ngân hàng/);
  assert.equal(transferSummary(payment({ status: "paid", received_amount: 148_500, transferred_amount: 148_500 })), null);
  const extra = transferSummary(payment({ status: "paid", received_amount: 148_500, transferred_amount: 297_000, review_reason: "additional" }));
  assert.match(extra ?? "", /tổng cộng 297\.000/);
});
