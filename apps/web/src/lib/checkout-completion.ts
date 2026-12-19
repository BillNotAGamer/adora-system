/**
 * What the checkout completion page shows for a finished order. `paid_demo` is a simulated order;
 * `paid` is a VietQR order whose real transfer was confirmed: `sepay_commercial` for the service fee,
 * `sepay_demo` for the retired fixed-amount trial. Every other status has no receipt yet.
 */

export interface CompletedOrderInput {
  id: string;
  status: string;
  payment_mode?: string;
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
  dossierFilename: string;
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
      dossierFilename: `ADORA-Travel-Pack-DEMO-${order.id}.pdf`,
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
    const trial = order.payment_mode === "sepay_demo";
    return {
      kind: "vietqr",
      paymentStepLabel: "Chuyển khoản VietQR",
      eyebrow: "Đã nhận chuyển khoản VietQR",
      disclosure: trial
        ? "Chuyển khoản thử nghiệm bằng tiền thật — không phải vé hay hóa đơn thuế"
        : "Phí dịch vụ ADORA — không phải vé, đặt chỗ hay hóa đơn thuế",
      paymentSummary: trial
        ? `giá dịch vụ ${vnd(amountVnd)} · số tiền thử nghiệm đã nhận ${received ?? "đang cập nhật"}`
        : `phí dịch vụ đã nhận ${received ?? vnd(amountVnd)}`,
      dossierFilename: `ADORA-Travel-Pack-${order.id}.pdf`,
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
