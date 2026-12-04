"use client";

import { ArrowRight, Check, CheckCircle2, Eye, EyeOff, KeyRound, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState, type FormEvent } from "react";

import { AuthStage } from "@/components/account/auth-stage";
import { broadcastCustomerAuthChange, evaluatePasswordPolicy } from "@/lib/account-client";

function ResetPasswordInner() {
  const params = useSearchParams();
  const initialToken = params.get("token")?.trim() ?? "";
  const tokenRef = useRef<string>(initialToken);
  const [hasToken, setHasToken] = useState(Boolean(initialToken));

  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [completed, setCompleted] = useState(false);

  useEffect(() => {
    // Strip single-use reset token from browser URL immediately.
    if (typeof window !== "undefined" && window.location.search.includes("token=")) {
      window.history.replaceState(null, "", window.location.pathname);
    }
  }, []);

  const pw = evaluatePasswordPolicy(newPassword);
  const passwordsMatch = Boolean(newPassword) && newPassword === confirmPassword;

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!tokenRef.current) {
      setErrorMsg("Thiếu mã khôi phục hợp lệ. Vui lòng yêu cầu liên kết đặt lại mới.");
      return;
    }
    if (!pw.allPassed) {
      setErrorMsg("Mật khẩu mới chưa đạt đủ tiêu chuẩn bảo mật.");
      return;
    }
    if (!passwordsMatch) {
      setErrorMsg("Mật khẩu xác nhận không trùng khớp.");
      return;
    }

    setBusy(true);
    setErrorMsg("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "reset-password",
          token: tokenRef.current,
          new_password: newPassword,
        }),
      });
      if (!resp.ok) {
        setErrorMsg("Liên kết đặt lại mật khẩu không hợp lệ, đã sử dụng hoặc đã hết hạn.");
        if (resp.status === 400) {
          tokenRef.current = "";
          setHasToken(false);
        }
        return;
      }
      tokenRef.current = "";
      setHasToken(false);
      setNewPassword("");
      setConfirmPassword("");
      broadcastCustomerAuthChange();
      setCompleted(true);
    } catch {
      setErrorMsg("Chưa thể cập nhật mật khẩu lúc này. Vui lòng thử lại.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthStage
      eyebrow="Thiết lập mật khẩu mới"
      headline="Cập nhật mật khẩu và thu hồi toàn bộ phiên cũ."
      subtitle="Sau khi hoàn tất, mọi phiên đăng nhập và token trước đó đều bị vô hiệu hoá ngay lập tức. Bạn sẽ đăng nhập lại chủ động bằng mật khẩu mới."
      imageSrc="/images/home/dalat-pine-trail.webp"
      imageCaption="Ảnh tư liệu rừng thông Đà Lạt · Bảo mật tài khoản ADORA"
    >
      <div data-v2a-reset-page>
        <p className="v2a-eyebrow">Đặt lại mật khẩu</p>
        <h2 className="v2a-serif mt-2 text-[1.9rem] leading-[1.12] text-[var(--v2a-ink)]">
          Tạo mật khẩu mới
        </h2>

        {errorMsg ? (
          <div className="v2a-banner v2a-banner--error mt-4 flex items-start gap-2.5" role="alert" data-v2a-reset-error>
            <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>{errorMsg}</span>
          </div>
        ) : null}

        {completed ? (
          <div className="mt-5 grid gap-4" data-v2a-reset-success>
            <div className="v2a-banner v2a-banner--success flex items-start gap-2.5" role="status">
              <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <span>
                Mật khẩu mới đã được lưu an toàn và toàn bộ phiên đăng nhập trước đây đã bị thu hồi. Vui lòng đăng nhập lại bằng mật khẩu mới.
              </span>
            </div>
            <Link href="/login?reset=1" className="v2a-btn-primary w-full" data-v2a-reset-to-login>
              Đăng nhập bằng mật khẩu mới
              <ArrowRight className="size-3.5" aria-hidden="true" />
            </Link>
          </div>
        ) : !hasToken ? (
          <div className="mt-5 grid gap-4" data-v2a-reset-missing>
            <div className="v2a-banner v2a-banner--warn" role="status">
              Không tìm thấy mã khôi phục hợp lệ trong liên kết này, hoặc mã đã được sử dụng. Hãy yêu cầu một liên kết đặt lại mới.
            </div>
            <Link href="/forgot-password" className="v2a-btn-primary w-full">
              Yêu cầu liên kết khôi phục mới
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-5 grid gap-4" data-v2a-reset-form>
            <div className="v2a-field">
              <label htmlFor="reset-pw" className="v2a-label">
                Mật khẩu mới
              </label>
              <div className="relative">
                <input
                  id="reset-pw"
                  type={showPassword ? "text" : "password"}
                  required
                  minLength={12}
                  maxLength={128}
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="v2a-input pr-11"
                  data-v2a-reset-password
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                  className="absolute inset-y-0 right-0 inline-flex w-11 items-center justify-center text-[var(--v2a-ink-muted)] hover:text-[var(--v2a-ink)]"
                >
                  {showPassword ? (
                    <EyeOff className="size-4" aria-hidden="true" />
                  ) : (
                    <Eye className="size-4" aria-hidden="true" />
                  )}
                </button>
              </div>
              <div className="v2a-pw-grid" aria-label="Tiêu chuẩn mật khẩu mới">
                <span className="v2a-pw-item" data-ok={pw.length}>
                  <Check className="size-3.5" aria-hidden="true" /> Từ 12 ký tự
                </span>
                <span className="v2a-pw-item" data-ok={pw.upper}>
                  <Check className="size-3.5" aria-hidden="true" /> Chữ in hoa
                </span>
                <span className="v2a-pw-item" data-ok={pw.lower}>
                  <Check className="size-3.5" aria-hidden="true" /> Chữ thường
                </span>
                <span className="v2a-pw-item" data-ok={pw.digit}>
                  <Check className="size-3.5" aria-hidden="true" /> Chữ số
                </span>
                <span className="v2a-pw-item" data-ok={pw.symbol}>
                  <Check className="size-3.5" aria-hidden="true" /> Ký tự đặc biệt
                </span>
              </div>
            </div>

            <div className="v2a-field">
              <label htmlFor="reset-pw-confirm" className="v2a-label">
                Nhập lại mật khẩu mới
              </label>
              <input
                id="reset-pw-confirm"
                type={showPassword ? "text" : "password"}
                required
                minLength={12}
                maxLength={128}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="v2a-input"
                data-v2a-reset-confirm
              />
            </div>

            <button
              type="submit"
              disabled={busy || !pw.allPassed || !passwordsMatch}
              className="v2a-btn-primary mt-1 w-full"
              data-v2a-reset-submit
            >
              <KeyRound className="size-4" aria-hidden="true" />
              {busy ? "Đang cập nhật mật khẩu…" : "Cập nhật mật khẩu mới"}
            </button>
          </form>
        )}
      </div>
    </AuthStage>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-dvh bg-[#f6f2ea] p-8 text-sm text-[#565d58]">
          Đang tải trang đặt lại mật khẩu…
        </div>
      }
    >
      <ResetPasswordInner />
    </Suspense>
  );
}
