/** Single source of copy and timing for the email-verification step of registration. */

export type DeliveryStatus = "none" | "queued" | "accepted" | "failed" | "expired" | "verified";

export interface VerificationProgress {
  status: DeliveryStatus;
  resend_after_seconds?: number;
  expires_in_seconds?: number;
}

export interface VerificationNotice {
  tone: "info" | "error" | "success";
  text: string;
}

/** One notice per state. Nothing here claims that a message has reached the inbox. */
export function deliveryNotice(status: DeliveryStatus, email: string): VerificationNotice {
  const target = email.trim() || "email của bạn";
  switch (status) {
    case "queued":
      return {
        tone: "info",
        text: `ADORA đang xử lý yêu cầu gửi mã xác minh tới ${target}. Việc này thường chỉ mất vài giây.`,
      };
    case "accepted":
      return {
        tone: "info",
        text: `Hãy kiểm tra hộp thư ${target}, kể cả mục Thư rác, rồi nhập mã 6 chữ số để hoàn tất đăng ký. Email có thể đến chậm vài phút.`,
      };
    case "failed":
      return {
        tone: "error",
        text: "ADORA chưa gửi được mã xác minh. Vui lòng bấm “Gửi lại mã” để thử lại.",
      };
    case "expired":
      return {
        tone: "error",
        text: "Mã xác minh đã hết hiệu lực. Vui lòng bấm “Gửi lại mã” để nhận mã mới.",
      };
    case "verified":
      return { tone: "success", text: "Đăng ký thành công. Email của bạn đã được xác minh." };
    default:
      return {
        tone: "info",
        text: "Nhập email đã đăng ký và mã 6 chữ số ADORA đã gửi, hoặc yêu cầu mã mới.",
      };
  }
}

/** Delay before asking again, or null when the state can no longer change by itself. */
export function nextPollDelayMs(progress: VerificationProgress): number | null {
  if (progress.status === "queued") return 3000;
  if (progress.status === "failed") return 10000;
  if (progress.status === "accepted") return (progress.expires_in_seconds ?? 600) * 1000 + 1000;
  return null;
}
