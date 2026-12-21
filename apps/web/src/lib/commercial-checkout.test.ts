import assert from "node:assert/strict";
import { test } from "node:test";
import { bankDisplayName, commercialCheckoutAccess } from "./commerce-contract.ts";

const eligible: Parameters<typeof commercialCheckoutAccess>[0] = {
  claims: { payment_mode: "sepay_commercial" },
  service: { commercial_payment_available: true },
  payment_access: { mode: "payable", reason: "eligible", message_vi: "", order_id: null },
};

test("payment details show both supported banks by their public names", () => {
  assert.equal(bankDisplayName("STB"), "Sacombank");
  assert.equal(bankDisplayName("ICB"), "VietinBank");
});

test("only a consistent commercial quote can enable order creation", () => {
  assert.equal(commercialCheckoutAccess(eligible).payable, true);
  assert.equal(commercialCheckoutAccess({
    ...eligible, claims: { payment_mode: "sepay_demo" },
  }).payable, false);
  assert.equal(commercialCheckoutAccess({
    ...eligible, service: { commercial_payment_available: false },
  }).payable, false);
  assert.equal(commercialCheckoutAccess({ ...eligible, payment_access: null }).payable, false);
  assert.equal(commercialCheckoutAccess({
    ...eligible,
    vietqr_preview: { payable: false, amount_vnd: 1, size: 21, path: "M0 0z", notice_vi: "" },
  }).payable, false);
});

test("commercial checkout hides the legacy preview message and keeps real refusal details", () => {
  const legacy = commercialCheckoutAccess({
    ...eligible,
    payment_access: {
      mode: "preview", reason: "preview_account", message_vi: "Trình diễn", order_id: null,
    },
  });
  assert.equal(legacy.payable, false);
  assert.doesNotMatch(legacy.blockedMessage, /trình diễn/i);

  const pausedMessage = "ADORA đang tạm dừng nhận thanh toán mới.";
  const paused = commercialCheckoutAccess({
    ...eligible,
    payment_access: {
      mode: "preview", reason: "payments_paused", message_vi: pausedMessage, order_id: null,
    },
  });
  assert.equal(paused.payable, false);
  assert.equal(paused.blockedMessage, pausedMessage);

  const pending = commercialCheckoutAccess({
    ...eligible,
    payment_access: {
      mode: "preview", reason: "order_in_progress", message_vi: "",
      order_id: "00000000-0000-4000-8000-000000000001",
    },
  });
  assert.equal(pending.payable, false);
  assert.equal(pending.orderId, "00000000-0000-4000-8000-000000000001");
});
