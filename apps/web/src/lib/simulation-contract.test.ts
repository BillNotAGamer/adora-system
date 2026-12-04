import assert from "node:assert/strict";
import test from "node:test";
import { simulationSchema } from "./simulation-contract.ts";

test("synthetic transaction boundary never accepts real settlement or false receipts", () => {
  const row = { id: "00000000-0000-4000-8000-000000000001", order_id: "00000000-0000-4000-8000-000000000002", mode: "isolated-demo-payment-v1", amount_vnd: 100000, currency: "VND", outcome: "success", status: "succeeded_demo", expires_at: "2026-11-29", completed_at: "2026-11-29", event_token: null, receipt_available: true };
  assert.equal(simulationSchema.safeParse(row).success, true);
  for (const change of [{ status: "paid" }, { mode: "real-provider" }, { currency: "USD" }, { status: "declined" }, { amount_vnd: 0 }]) assert.equal(simulationSchema.safeParse({ ...row, ...change }).success, false);
});
