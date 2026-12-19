import assert from "node:assert/strict";
import test from "node:test";
import { bankDisplayName, catalogSchema, orderSchema, paymentSchema, formatDemoVnd, orderLabel, orderStatusLabel } from "./commerce-contract.ts";

test("illustrative catalog uses VND integers and rejects unsupported claims", () => {
  const sample = { contract: "adora-demo-service-catalog-v1", sku: "ADORA-PLANNING-DEMO", name: "Synthetic service", description: "Demo only",
    category: "adora_owned_planning", demo_only: true, currency: "VND", amount_vnd: 100000, price_version: "fixture-v1",
    available: true, exclusions: "No payment or booking", tax_status: "undetermined", configuration_sha256: "a".repeat(64) };
  assert.equal(catalogSchema.parse(sample).amount_vnd, 100000);
  for (const patch of [{ amount_vnd: 1.5 }, { currency: "USD" }, { tax_status: "tax-inclusive" }])
    assert.equal(catalogSchema.safeParse({ ...sample, ...patch }).success, false);
  assert.match(formatDemoVnd(100000), /100/);
});
test("order boundary cannot accept paid or fulfilled states", () => {
  assert.equal(orderSchema.safeParse({ status: "paid", amount_vnd: 100000 }).success, false);
  assert.equal(orderSchema.safeParse({ status: "fulfilled", payment_execution_enabled: true }).success, false);
});

test("order labels distinguish demo-paid from cancellation and real settlement", () => {
  assert.match(orderStatusLabel("paid_demo"), /mô phỏng.*không thu tiền thật/);
  assert.equal(orderStatusLabel("cancelled"), "Đã hủy");
  assert.match(orderStatusLabel("pending_payment"), /Chờ thanh toán/);
  assert.match(orderStatusLabel("paid"), /Đã nhận chuyển khoản VietQR/);
});

test("customer VietQR status matches commercial charges to the verified QR host", () => {
  const payment = {
    status: "pending", charge_amount: 2000, received_amount: 0, expires_at: "2026-12-13T14:00:00Z",
    payment_reference: "ADORA0000000000000000", qr_url: "https://vietqr.app/img?amount=2000",
    bank: "MB", account_number: "0000000000", account_name: "ADORA TEST",
    journey_id: "8f6f2a52-6c1e-4d7a-9d55-0a1b2c3d4e5f",
  };
  assert.equal(paymentSchema.parse(payment).charge_amount, 2000);
  const commercial = { ...payment, charge_amount: 145225, qr_url: "https://vietqr.app/img?amount=145225" };
  assert.equal(paymentSchema.parse(commercial).charge_amount, 145225);
  assert.equal(paymentSchema.safeParse({ ...payment, charge_amount: 100000 }).success, false);
  assert.equal(paymentSchema.safeParse({ ...payment, qr_url: "https://example.invalid/qr" }).success, false);
  const refunded = { ...payment, status: "refunded", qr_url: null, received_amount: 2000, transferred_amount: 2000, refunded_amount: 2000 };
  assert.equal(paymentSchema.parse(refunded).refunded_amount, 2000);
  assert.equal(paymentSchema.safeParse({ ...payment, received_amount: 2000 }).success, false);
});

test("an unpaid order past its deadline is labelled expired", () => {
  const order = { status: "pending_payment", payment_mode: "sepay_commercial", payment_expires_at: "2026-12-13T14:00:00Z" } as const;
  assert.equal(orderLabel(order, Date.parse("2026-12-13T14:00:00Z")), "Đã hết hạn thanh toán");
  assert.equal(orderLabel(order, Date.parse("2026-12-13T13:59:00Z")), "Chờ thanh toán");
  assert.equal(orderLabel({ ...order, status: "manual_review" }, Date.now()), "Đang đối soát chuyển khoản");
  assert.equal(orderLabel({ ...order, payment_mode: "simulated" }, Date.now()), "Chờ thanh toán");
});

test("the payment screen names the bank as customers know it", () => {
  assert.equal(bankDisplayName("ICB"), "VietinBank");
  assert.equal(bankDisplayName("MB"), "MB");
  assert.equal(bankDisplayName(null), "—");
});
