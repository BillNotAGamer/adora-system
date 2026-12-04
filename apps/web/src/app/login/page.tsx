"use client";

import { ArrowRight, CheckCircle2, Eye, EyeOff, Lock, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";

import { AuthStage } from "@/components/account/auth-stage";
import {
  broadcastCustomerAuthChange,
  buildAuthHref,
  loadCustomerSession,
  sanitizeAuthReturnPath,
} from "@/lib/account-client";

function LoginFormInner() {
  const router = useRouter();
  const params = useSearchParams();
  const rawReturnTo = params.get("returnTo");
  const handoff = params.get("handoff") === "attach" ? "attach" : null;
  const safeReturnTo = sanitizeAuthReturnPath(rawReturnTo, "/account");
  const registeredFlag = params.get("registered") === "1";
  const resetFlag = params.get("reset") === "1";
  const verifiedFlag = params.get("verified") === "1";
  const expiredFlag = params.get("expired") === "1";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [checkingSession, setCheckingSession] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    let active = true;
    void loadCustomerSession()
      .then((user) => {
        if (!active) return;
        if (user) {
          router.replace(safeReturnTo);
          return;
        }
        setCheckingSession(false);
      })
      .catch(() => {
        if (active) setCheckingSession(false);
      });
    return () => {
      active = false;
    };
  }, [router, safeReturnTo]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setErrorMsg("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "login",
          email: email.trim(),
          password,
        }),
      });
      if (!resp.ok) {
        if (resp.status === 429) {
          setErrorMsg("Bạn đã thử đăng nhập quá nhiều lần. Vui lòng đợi một phút rồi thử lại.");
        } else {
          setErrorMsg("Email hoặc mật khẩu chưa chính xác. Vui lòng kiểm tra lại.");
        }
        return;
      }
      broadcastCustomerAuthChange();
      setPassword("");
      router.replace(safeReturnTo);
    } catch {
      setErrorMsg("Chưa thể kết nối máy chủ xác thực ADORA. Vui lòng thử lại.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthStage
      eyebrow="Thành viên ADORA"
      headline="Trở lại không gian hành trình riêng của bạn."
      subtitle="Mọi cuộc trò chuyện với Travel Concierge, hành trình đã lưu và Hồ sơ Travel Dossier đang chờ bạn tiếp nối liền mạch."
      imageSrc="/images/home/adora-highlands-hero.webp"
      imageCaption="Ảnh tư liệu cao nguyên Đà Lạt · Không gian thành viên ADORA"
    >
      <div data-v2a-login-page>
        <p className="v2a-eyebrow">Đăng nhập tài khoản</p>
        <h2 className="v2a-serif mt-2 text-[1.9rem] leading-[1.12] text-[var(--v2a-ink)]">
          Chào mừng trở lại
        </h2>
        <p className="mt-2 text-sm leading-6 text-[var(--v2a-ink-muted)]">
          Đăng nhập bằng email thành viên ADORA để mở không gian cá nhân và tiếp tục hành trình.
        </p>

        {handoff === "attach" ? (
          <div className="v2a-banner v2a-banner--info mt-5" role="status" data-v2a-handoff-banner>
            <strong className="font-semibold">Bản nháp ẩn danh đang được giữ nguyên.</strong> Sau khi đăng nhập, bạn sẽ trở lại đúng hành trình và chủ động xác nhận trước khi gắn vào tài khoản.
          </div>
        ) : null}

        {registeredFlag ? (
          <div className="v2a-banner v2a-banner--success mt-4 flex items-start gap-2.5" role="status">
            <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>
              Tài khoản đã sẵn sàng. Bạn có thể đăng nhập ngay bây giờ và xác minh email qua liên kết đã gửi.
            </span>
          </div>
        ) : null}

        {verifiedFlag ? (
          <div className="v2a-banner v2a-banner--success mt-4 flex items-start gap-2.5" role="status">
            <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>Email đã được xác minh thành công. Mời bạn đăng nhập vào tài khoản ADORA.</span>
          </div>
        ) : null}

        {resetFlag ? (
          <div className="v2a-banner v2a-banner--success mt-4 flex items-start gap-2.5" role="status">
            <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>
              Mật khẩu mới đã được thiết lập và toàn bộ phiên cũ đã thu hồi. Vui lòng đăng nhập lại bằng mật khẩu mới.
            </span>
          </div>
        ) : null}

        {expiredFlag ? (
          <div className="v2a-banner v2a-banner--warn mt-4" role="status">
            Phiên đăng nhập trước đã hết hạn hoặc bị thu hồi. Đăng nhập lại để tiếp tục an toàn.
          </div>
        ) : null}

        {errorMsg ? (
          <div className="v2a-banner v2a-banner--error mt-4" role="alert" data-v2a-login-error>
            {errorMsg}
          </div>
        ) : null}

        {checkingSession ? (
          <p className="mt-6 text-sm text-[var(--v2a-ink-muted)]">Đang kiểm tra phiên đăng nhập…</p>
        ) : (
          <form onSubmit={handleSubmit} className="mt-6 grid gap-4" data-v2a-login-form>
            <div className="v2a-field">
              <label htmlFor="login-email" className="v2a-label">
                Địa chỉ email
              </label>
              <input
                id="login-email"
                name="email"
                type="email"
                required
                maxLength={254}
                autoComplete="username"
                placeholder="ban@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="v2a-input"
                data-v2a-login-email
              />
            </div>

            <div className="v2a-field">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="login-password" className="v2a-label">
                  Mật khẩu
                </label>
                <Link
                  href="/forgot-password"
                  className="text-xs font-medium text-[var(--v2a-forest)] underline underline-offset-4 hover:text-[var(--v2a-obsidian)]"
                  data-v2a-forgot-link
                >
                  Quên mật khẩu?
                </Link>
              </div>
              <div className="relative">
                <input
                  id="login-password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  required
                  maxLength={128}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="v2a-input pr-11"
                  data-v2a-login-password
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
            </div>

            <button
              type="submit"
              disabled={busy || !email.trim() || !password}
              className="v2a-btn-primary mt-2 w-full"
              data-v2a-login-submit
            >
              <Lock className="size-3.5" aria-hidden="true" />
              {busy ? "Đang xác thực…" : "Đăng nhập"}
              <ArrowRight className="size-3.5" aria-hidden="true" />
            </button>
          </form>
        )}

        <div className="mt-6 border-t border-[var(--v2a-hairline)] pt-5 text-sm text-[var(--v2a-ink-muted)]">
          <p>
            Chưa có tài khoản thành viên?{" "}
            <Link
              href={buildAuthHref("/register", { returnTo: rawReturnTo, handoff })}
              className="font-semibold text-[var(--v2a-obsidian)] underline underline-offset-4"
              data-v2a-goto-register
            >
              Tạo tài khoản mới
            </Link>
          </p>
        </div>
      </div>
    </AuthStage>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-dvh bg-[#f6f2ea] p-8 text-sm text-[#565d58]">
          Đang tải trang đăng nhập ADORA…
        </div>
      }
    >
      <LoginFormInner />
    </Suspense>
  );
}
