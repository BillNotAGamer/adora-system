import type { ApiComponents } from "@adora/api-client";

export type Payment = ApiComponents["schemas"]["PaymentView"];
export type PaymentState = ApiComponents["schemas"]["AccountOrderItem"]["payment_state"];

const FINISHED = new Set(["paid", "cancelled", "refunded", "closed"]);
/** Bank reports can arrive a little after the deadline, so keep looking for a while. */
export const AFTER_EXPIRY_MS = 10 * 60_000;

export const PAYMENT_STATE_VI: Record<NonNullable<PaymentState>, string> = {
  pending: "Chờ thanh toán",
  expired: "Đã hết hạn thanh toán",
  manual_review: "Đang đối soát",
  paid: "Đã nhận chuyển khoản VietQR",
  cancelled: "Đã hủy",
  refunded: "Đã hoàn tiền",
  closed: "Đã đóng, không ghi nhận thanh toán",
  simulated: "Mô phỏng",
};

/**
 * Milliseconds until the next status read, or null when there is nothing left to wait for.
 * A lost connection only slows the checks down; it never ends them before the deadline.
 */
export function nextPollDelay(
  payment: Pick<Payment, "status" | "expires_at"> | null,
  failures: number,
  now: number,
): number | null {
  const backoff = Math.min(30_000, 5_000 * 2 ** Math.min(failures, 3));
  if (!payment) return backoff;
  if (FINISHED.has(payment.status)) return null;
  if (payment.status === "manual_review") return Math.max(60_000, backoff);
  const left = Date.parse(payment.expires_at) - now;
  if (left > 0) return Math.min(backoff, left + 1_000);
  return left > -AFTER_EXPIRY_MS ? Math.max(15_000, backoff) : null;
}

const vnd = (amount: number) => `${new Intl.NumberFormat("vi-VN").format(amount)}\u00a0₫`;

const REVIEW_REASONS: Record<string, string> = {
  underpaid: "Số tiền chuyển thấp hơn phí của đơn.",
  overpaid: "Số tiền chuyển cao hơn phí của đơn.",
  late: "Tiền được chuyển sau khi mã hết hạn.",
  early: "Thời điểm chuyển sớm hơn lúc tạo đơn.",
  additional: "Đơn đã được thanh toán trước khoản chuyển này.",
  ambiguous: "Nội dung chuyển khoản chưa khớp với một đơn duy nhất.",
  review: "Khoản chuyển cần nhân viên kiểm tra trước khi ghi nhận.",
};

/** What the customer should know about money that reached the bank for this order. */
export function transferSummary(payment: Payment): string | null {
  const transferred = payment.transferred_amount ?? 0;
  const refunded = payment.refunded_amount ?? 0;
  if (!transferred) return null;
  const parts = [];
  if (payment.status === "paid" && transferred > payment.received_amount) {
    parts.push(
      `Ngân hàng báo tổng cộng ${vnd(transferred)} cho đơn này, nhiều hơn phí ${vnd(payment.charge_amount)}.`,
    );
  } else if (payment.status !== "paid") {
    parts.push(
      `Ngân hàng báo đã nhận ${vnd(transferred)}. Phí của đơn là ${vnd(payment.charge_amount)}.`,
    );
  }
  if (payment.review_reason) {
    parts.push(REVIEW_REASONS[payment.review_reason] ?? "Khoản chuyển đang được kiểm tra.");
  }
  if (refunded) parts.push(`ADORA đã ghi nhận hoàn ${vnd(refunded)} theo chứng từ ngân hàng.`);
  return parts.length ? parts.join(" ") : null;
}
