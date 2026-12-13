"use client";

import { ArrowLeft, CheckCircle2, Mail } from "lucide-react";
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { AuthStage } from "@/components/account/auth-stage";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [externalEmailEnabled, setExternalEmailEnabled] = useState<boolean | null>(null);

  useEffect(() => {
    let active = true;
    void fetch("/api/customer?action=email-status", { cache: "no-store", credentials: "same-origin" })
      .then(async (resp) => {
        if (!resp.ok || !active) return;
        const data = (await resp.json()) as { external_delivery_enabled?: boolean };
        if (active) setExternalEmailEnabled(Boolean(data.external_delivery_enabled));
      })
      .catch(() => {
        if (active) setExternalEmailEnabled(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setErrorMsg("");
    setNotice("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "forgot-password",
          email: email.trim(),
        }),
      });
      if (!resp.ok) {
        setErrorMsg(
          resp.status === 429
            ? "Bạn gửi yêu cầu hơi nhanh. Vui lòng đợi một phút rồi thử lại."
            : "Không thể gửi yêu cầu khôi phục lúc này. Vui lòng thử lại.",
        );
        return;
      }
      const data = (await resp.json()) as { message?: string };
      setNotice(
        data.message ??
          "Nếu email này gắn với tài khoản ADORA đang hoạt động, chúng tôi đã gửi hướng dẫn khôi phục mật khẩu.",
      );
      setEmail("");
    } catch {
      setErrorMsg("Chưa thể kết nối máy chủ ADORA. Vui lòng thử lại.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthStage
      eyebrow="Khôi phục tài khoản"
      headline="Lấy lại quyền truy cập an toàn và riêng tư."
      subtitle="Chúng tôi không bao giờ tiết lộ một địa chỉ email có tồn tại trong hệ thống hay không. Liên kết đặt lại chỉ dùng một lần và thu hồi toàn bộ phiên cũ."
      imageSrc="/images/home/dalat-pine-trail.webp"
      imageCaption="Ảnh tư liệu rừng thông Đà Lạt · Bảo mật tài khoản ADORA"
    >
      <div data-v2a-forgot-page>
        <p className="v2a-eyebrow">Quên mật khẩu</p>
        <h2 className="v2a-serif mt-2 text-[1.9rem] leading-[1.12] text-[var(--v2a-ink)]">
          Gửi hướng dẫn đặt lại mật khẩu
        </h2>
        <p className="mt-2 text-sm leading-6 text-[var(--v2a-ink-muted)]">
          Nhập địa chỉ email bạn dùng cho tài khoản ADORA. Liên kết đặt lại có thời hạn ngắn và chỉ sử dụng một lần.
        </p>

        {externalEmailEnabled === false ? (
          <div
            className="v2a-banner v2a-banner--info mt-4 text-xs leading-5"
            role="status"
            data-v2a-forgot-local-sink-banner
          >
            <strong>Lưu ý vận hành:</strong> Hệ thống gửi email ra bên ngoài hiện chưa kích hoạt (chế độ lưu nội bộ), nên email đặt lại mật khẩu chưa thể gửi tới hộp thư thật.
          </div>
        ) : null}

        {errorMsg ? (
          <div className="v2a-banner v2a-banner--error mt-4" role="alert">
            {errorMsg}
          </div>
        ) : null}

        {notice ? (
          <div className="v2a-banner v2a-banner--success mt-5 flex items-start gap-2.5" role="status" data-v2a-forgot-success>
            <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>{notice}</span>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-6 grid gap-4" data-v2a-forgot-form>
            <div className="v2a-field">
              <label htmlFor="forgot-email" className="v2a-label">
                Địa chỉ email
              </label>
              <input
                id="forgot-email"
                name="email"
                type="email"
                required
                maxLength={254}
                autoComplete="email"
                placeholder="ban@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="v2a-input"
                data-v2a-forgot-email
              />
            </div>

            <button
              type="submit"
              disabled={busy || !email.trim()}
              className="v2a-btn-primary mt-1 w-full"
              data-v2a-forgot-submit
            >
              <Mail className="size-4" aria-hidden="true" />
              {busy ? "Đang gửi yêu cầu…" : "Gửi hướng dẫn khôi phục"}
            </button>
          </form>
        )}

        <div className="mt-6 border-t border-[var(--v2a-hairline)] pt-5">
          <Link
            href="/login"
            className="inline-flex items-center gap-1.5 text-sm font-semibold text-[var(--v2a-obsidian)] underline underline-offset-4"
          >
            <ArrowLeft className="size-3.5" aria-hidden="true" />
            Quay lại trang Đăng nhập
          </Link>
        </div>
      </div>
    </AuthStage>
  );
}
