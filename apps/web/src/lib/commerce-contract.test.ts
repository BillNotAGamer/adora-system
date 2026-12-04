import assert from "node:assert/strict";
import test from "node:test";
import { catalogSchema, orderSchema, formatDemoVnd, orderStatusLabel } from "./commerce-contract.ts";

test("illustrative catalog uses VND integers and refuses public/unsupported claims", () => {
  const sample = { contract: "adora-demo-service-catalog-v1", sku: "ADORA-PLANNING-DEMO", name: "Synthetic service", description: "Demo only",
    category: "adora_owned_planning", demo_only: true, currency: "VND", amount_vnd: 100000, price_version: "fixture-v1",
    available: true, exclusions: "No payment or booking", tax_status: "undetermined", configuration_sha256: "a".repeat(64) };
  assert.equal(catalogSchema.parse(sample).amount_vnd, 100000);
  for (const patch of [{ amount_vnd: 1.5 }, { currency: "USD" }, { demo_only: false }, { tax_status: "tax-inclusive" }])
    assert.equal(catalogSchema.safeParse({ ...sample, ...patch }).success, false);
  assert.match(formatDemoVnd(100000), /100/);
});
test("order boundary cannot accept paid or fulfilled states", () => {
  assert.equal(orderSchema.safeParse({ status: "paid", amount_vnd: 100000 }).success, false);
  assert.equal(orderSchema.safeParse({ status: "fulfilled", payment_execution_enabled: true }).success, false);
});

test("order labels distinguish demo-paid from cancellation and real settlement", () => {
  assert.match(orderStatusLabel("paid_demo"), /DEMO.*không thu tiền thật/);
  assert.equal(orderStatusLabel("cancelled"), "Đã huỷ");
  assert.match(orderStatusLabel("pending_payment"), /chưa thanh toán/);
});
