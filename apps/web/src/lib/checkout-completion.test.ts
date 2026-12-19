import assert from "node:assert/strict";
import test from "node:test";

import { completionView } from "./checkout-completion.ts";

test("a commercial VietQR order shows the fee received and never reads as a trial or simulation", () => {
  const view = completionView(
    { id: "order-1", status: "paid", payment_mode: "sepay_commercial", received_amount: 135_500 },
    135_500,
    null,
  );

  assert.ok(view);
  assert.equal(view.kind, "vietqr");
  assert.deepEqual(
    [view.receipt?.action, view.receipt?.targetId, view.receipt?.filename],
    ["payment-receipt", "order-1", "adora-vietqr-order-1.pdf"],
  );
  assert.doesNotMatch(JSON.stringify(view), /mô phỏng|demo|thử nghiệm/i);
  assert.match(view.paymentSummary, /135\.500\u00a0₫/);
  assert.match(view.disclosure, /không phải vé, đặt chỗ hay hóa đơn thuế/);
});

test("a retired 2,000 VND trial order still reads as a trial", () => {
  const view = completionView(
    { id: "order-4", status: "paid", payment_mode: "sepay_demo", received_amount: 2000 },
    100_000,
    null,
  );
  assert.match(view?.disclosure ?? "", /thử nghiệm bằng tiền thật/);
  assert.match(view?.paymentSummary ?? "", /2\.000\u00a0₫/);
});

test("a simulated order keeps its simulated labels and receipt", () => {
  const view = completionView({ id: "order-2", status: "paid_demo" }, 100_000, "sim-9");

  assert.ok(view);
  assert.equal(view.kind, "simulated");
  assert.match(view.paymentSummary, /không thu tiền thật/);
  assert.match(view.dossierFilename, /DEMO/);
  assert.deepEqual(
    [view.receipt?.action, view.receipt?.targetId, view.receipt?.filename],
    ["receipt", "sim-9", "adora-demo-sim-9.pdf"],
  );
  assert.equal(completionView({ id: "order-2", status: "paid_demo" }, 100_000, null)?.receipt, null);
});

test("unfinished orders have no completion view", () => {
  for (const status of ["pending_payment", "cancelled", "manual_review"]) {
    assert.equal(completionView({ id: "order-3", status }, 100_000, "sim-1"), null);
  }
});
