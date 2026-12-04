"use client";

import { ArrowRight, CheckCircle2, MailCheck, RefreshCw, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState, type FormEvent } from "react";

import { AuthStage } from "@/components/account/auth-stage";

function VerifyEmailInner() {
  const params = useSearchParams();
  const initialToken = params.get("token")?.trim() ?? "";
  const tokenRef = useRef<string>(initialToken);
  const consumedOnceRef = useRef(false);

  const [status, setStatus] = useState<"idle" | "verifying" | "verified" | "invalid">(
    initialToken ? "verifying" : "idle",
  );
  const [message, setMessage] = useState("");
  const [resendEmail, setResendEmail] = useState("");
  const [resendBusy, setResendBusy] = useState(false);
  const [resendMessage, setResendMessage] = useState("");

  useEffect(() => {
    // Immediately strip sensitive single-use token from browser URL bar & history.
    if (typeof window !== "undefined" && window.location.search.includes("token=")) {
      window.history.replaceState(null, "", window.location.pathname);
    }

    if (!tokenRef.current || consumedOnceRef.current) return;
    consumedOnceRef.current = true;

    void fetch("/api/customer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "verify-email", token: tokenRef.current }),
    })
      .then(async (resp) => {
        tokenRef.current = "";
        if (!resp.ok) {
          setStatus("invalid");
          setMessage("Liên kết xác minh không hợp lệ, đã được sử dụng hoặc đã hết hạn.");
          return;
        }
        const data = (await resp.json()) as { message?: string };
        setStatus("verified");
        setMessage(data.message ?? "Địa chỉ email của bạn đã được xác minh thành công.");
      })
      .catch(() => {
        tokenRef.current = "";
        setStatus("invalid");
        setMessage("Chưa thể kết nối máy chủ xác minh. Vui lòng thử gửi lại liên kết.");
      });
  }, []);

  const handleResend = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setResendBusy(true);
    setResendMessage("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "resend-verification",
          ...(resendEmail.trim() ? { email: resendEmail.trim() } : {}),
        }),
      });
      const data = (await resp.json()) as { message?: string };
      setResendMessage(
        data.message ??
          "Nếu email này thuộc tài khoản chưa xác minh, chúng tôi đã gửi liên kết mới.",
      );
      setResendEmail("");
    } catch {
      setResendMessage("Chưa thể gửi lại liên kết xác minh lúc này. Vui lòng thử lại sau.");
    } finally {
      setResendBusy(false);
    }
  };

  return (
    <AuthStage
      eyebrow="Xác minh thành viên"
      headline="Bảo vệ địa chỉ email và lịch sử hành trình của bạn."
      subtitle="Liên kết xác minh chỉ sử dụng một lần, hết hạn tự động và được xử lý an toàn mà không lưu token trong thanh địa chỉ."
      imageSrc="/images/home/highland-coffee-ritual.webp"
      imageCaption="Ảnh tư liệu buổi sáng cao nguyên Đà Lạt · ADORA"
    >
      <div data-v2a-verify-page>
        <p className="v2a-eyebrow">Xác minh địa chỉ email</p>
        <h2 className="v2a-serif mt-2 text-[1.9rem] leading-[1.12] text-[var(--v2a-ink)]">
          Trạng thái xác minh
        </h2>

        {status === "verifying" ? (
          <div className="v2a-banner v2a-banner--info mt-5 flex items-center gap-2.5" role="status">
            <MailCheck className="size-4 shrink-0" aria-hidden="true" />
            <span>Đang xác minh liên kết một lần của bạn…</span>
          </div>
        ) : null}

        {status === "verified" ? (
          <div className="mt-5 grid gap-4" data-v2a-verify-success>
            <div className="v2a-banner v2a-banner--success flex items-start gap-2.5" role="status">
              <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <span>{message}</span>
            </div>
            <div className="flex flex-wrap gap-3">
              <Link href="/account" className="v2a-btn-primary flex-1" data-v2a-verify-to-account>
                Mở Tài khoản cá nhân
                <ArrowRight className="size-3.5" aria-hidden="true" />
              </Link>
              <Link href="/login?verified=1" className="v2a-btn-outline">
                Đăng nhập
              </Link>
            </div>
          </div>
        ) : null}

        {status === "invalid" ? (
          <div className="v2a-banner v2a-banner--error mt-5 flex items-start gap-2.5" role="alert" data-v2a-verify-invalid>
            <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>{message}</span>
          </div>
        ) : null}

        {status !== "verified" ? (
          <form onSubmit={handleResend} className="mt-6 grid gap-4" data-v2a-resend-form>
            <p className="text-sm leading-6 text-[var(--v2a-ink-muted)]">
              Cần liên kết xác minh mới? Nhập email tài khoản của bạn để nhận liên kết mới (mọi liên kết cũ sẽ tự động bị thu hồi).
            </p>
            <div className="v2a-field">
              <label htmlFor="verify-resend-email" className="v2a-label">
                Địa chỉ email tài khoản
              </label>
              <input
                id="verify-resend-email"
                type="email"
                required
                maxLength={254}
                placeholder="ban@example.com"
                value={resendEmail}
                onChange={(e) => setResendEmail(e.target.value)}
                className="v2a-input"
                data-v2a-resend-email
              />
            </div>
            <button
              type="submit"
              disabled={resendBusy || !resendEmail.trim()}
              className="v2a-btn-primary w-full"
              data-v2a-resend-submit
            >
              <RefreshCw className="size-3.5" aria-hidden="true" />
              {resendBusy ? "Đang gửi liên kết…" : "Gửi lại liên kết xác minh"}
            </button>
          </form>
        ) : null}

        {resendMessage ? (
          <div className="v2a-banner v2a-banner--info mt-4" role="status" data-v2a-resend-status>
            {resendMessage}
          </div>
        ) : null}

        <div className="mt-6 border-t border-[var(--v2a-hairline)] pt-5 text-sm text-[var(--v2a-ink-muted)]">
          <Link href="/login" className="font-semibold text-[var(--v2a-obsidian)] underline underline-offset-4">
            Quay lại trang Đăng nhập
          </Link>
        </div>
      </div>
    </AuthStage>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-dvh bg-[#f6f2ea] p-8 text-sm text-[#565d58]">
          Đang tải trang xác minh email…
        </div>
      }
    >
      <VerifyEmailInner />
    </Suspense>
  );
}
