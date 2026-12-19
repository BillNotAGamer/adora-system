/**
 * What the checkout completion page shows for a finished order. `paid_demo` is a simulated order;
 * `paid` is a VietQR order whose real transfer was confirmed. Every other status has no receipt yet.
 */

export interface CompletedOrderInput {
  id: string;
  status: string;
  received_amount?: number | null;
}

export interface CompletionReceipt {
  action: "receipt" | "payment-receipt";
  targetId: string;
  filename: string;
  buttonLabel: string;
  downloadedMessage: string;
}

export interface CompletionView {
  kind: "simulated" | "vietqr";
  paymentStepLabel: string;
  eyebrow: string;
  disclosure: string;
  paymentSummary: string;
  receipt: CompletionReceipt | null;
}

const vnd = (amount: number) => `${new Intl.NumberFormat("vi-VN").format(amount)}\u00a0₫`;

export function completionView(
  order: CompletedOrderInput,
  amountVnd: number,
  simulatedReceiptId: string | null,
): CompletionView | null {
  if (order.status === "paid_demo") {
    return {
      kind: "simulated",
      paymentStepLabel: "Thanh toán mô phỏng",
      eyebrow: "Đơn mô phỏng đã hoàn tất",
      disclosure: "Mô phỏng — không phải vé hay hóa đơn thuế",
      paymentSummary: `${vnd(amountVnd)} · mô phỏng, không thu tiền thật`,
      receipt: simulatedReceiptId
        ? {
            action: "receipt",
            targetId: simulatedReceiptId,
            filename: `adora-demo-${simulatedReceiptId}.pdf`,
            buttonLabel: "Tải biên nhận mô phỏng",
            downloadedMessage: "Đã tải biên nhận thanh toán mô phỏng (PDF).",
          }
        : null,
    };
  }
  if (order.status === "paid") {
    const received = order.received_amount ? vnd(order.received_amount) : null;
    return {
      kind: "vietqr",
      paymentStepLabel: "Chuyển khoản VietQR",
      eyebrow: "Đã nhận chuyển khoản VietQR",
      disclosure: "Chuyển khoản thử nghiệm bằng tiền thật — không phải vé hay hóa đơn thuế",
      paymentSummary: received
        ? `giá dịch vụ ${vnd(amountVnd)} · số tiền thử nghiệm đã nhận ${received}`
        : `giá dịch vụ ${vnd(amountVnd)} · đã nhận chuyển khoản thử nghiệm`,
      receipt: {
        action: "payment-receipt",
        targetId: order.id,
        filename: `adora-vietqr-${order.id}.pdf`,
        buttonLabel: "Tải biên nhận VietQR",
        downloadedMessage: "Đã tải biên nhận chuyển khoản VietQR (PDF).",
      },
    };
  }
  return null;
}
