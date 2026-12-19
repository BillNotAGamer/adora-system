"use client";

import { Check, Eye, EyeOff, UserPlus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";

import { AuthStage } from "@/components/account/auth-stage";
import { buildAuthHref, evaluatePasswordPolicy } from "@/lib/account-client";

function RegisterFormInner() {
  const router = useRouter();
  const params = useSearchParams();
  const rawReturnTo = params.get("returnTo");
  const handoff = params.get("handoff") === "attach" ? "attach" : null;

  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const pw = evaluatePasswordPolicy(password);
  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!pw.allPassed) {
      setErrorMsg("Mật khẩu cần 12+ ký tự, gồm chữ hoa, chữ thường, số và ký tự đặc biệt.");
      return;
    }
    setBusy(true);
    setErrorMsg("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "register",
          display_name: displayName.trim(),
          email: email.trim(),
          password,
        }),
      });
      if (!resp.ok) {
        if (resp.status === 429) {
          setErrorMsg("Bạn gửi yêu cầu quá nhanh. Vui lòng đợi một phút rồi thử lại.");
        } else {
          const data = (await resp.json().catch(() => ({}))) as { message?: string };
          setErrorMsg(
            resp.status === 503 && data.message
              ? data.message
              : "Không thể đăng ký. Vui lòng kiểm tra lại email và mật khẩu.",
          );
        }
        return;
      }
      setPassword("");
      router.replace(
        buildAuthHref("/verify-email", { email, returnTo: rawReturnTo, handoff }),
      );
    } catch {
      setErrorMsg("Chưa thể kết nối tới ADORA. Vui lòng thử lại.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthStage
      eyebrow="Đăng ký ADORA"
      headline="Tạo tài khoản để lưu hành trình."
      subtitle="Lưu cuộc trò chuyện, quản lý bản nháp theo ngày và tải hồ sơ hành trình PDF."
      imageSrc="/images/discover/dalat-lake-dusk.webp"
      imageCaption="Đà Lạt lúc hoàng hôn · ADORA"
    >
      <div data-v2a-register-page>
        <p className="v2a-eyebrow">Tạo tài khoản</p>
        <h2 className="v2a-serif mt-2 text-[1.9rem] leading-[1.12] text-[var(--v2a-ink)]">
          Bắt đầu hành trình riêng
        </h2>
        <p className="mt-2 text-sm leading-6 text-[var(--v2a-ink-muted)]">
          ADORA chỉ hỏi bạn về việc dùng AI khi bạn mở Trợ lý ADORA.
        </p>

        {handoff === "attach" ? (
          <div className="v2a-banner v2a-banner--info mt-5" role="status" data-v2a-handoff-banner>
            <strong className="font-semibold">Bản nháp của bạn vẫn được giữ.</strong> Sau khi xác minh email và đăng nhập, bạn sẽ quay lại đúng hành trình để tự xác nhận lưu vào tài khoản.
          </div>
        ) : null}

        {errorMsg ? (
          <div className="v2a-banner v2a-banner--error mt-4" role="alert" data-v2a-register-error>
            {errorMsg}
          </div>
        ) : null}

        <form onSubmit={handleSubmit} className="mt-6 grid gap-4" data-v2a-register-form>
          <div className="v2a-field">
            <label htmlFor="reg-name" className="v2a-label">
              Tên hiển thị
            </label>
            <input
              id="reg-name"
              name="display_name"
              type="text"
              required
              maxLength={120}
              autoComplete="name"
              placeholder="Nguyễn Minh Anh"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              className="v2a-input"
              data-v2a-register-name
            />
          </div>

          <div className="v2a-field">
            <label htmlFor="reg-email" className="v2a-label">
              Địa chỉ email
            </label>
            <input
              id="reg-email"
              name="email"
              type="email"
              required
              maxLength={254}
              autoComplete="email"
              placeholder="minhanh@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="v2a-input"
              data-v2a-register-email
            />
          </div>

          <div className="v2a-field">
            <label htmlFor="reg-password" className="v2a-label">
              Mật khẩu (12+ ký tự)
            </label>
            <div className="relative">
              <input
                id="reg-password"
                name="password"
                type={showPassword ? "text" : "password"}
                required
                minLength={12}
                maxLength={128}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="v2a-input pr-11"
                data-v2a-register-password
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
            <div className="v2a-pw-grid" aria-label="Tiêu chuẩn mật khẩu">
              <span className="v2a-pw-item" data-ok={pw.length}>
                <Check className="size-3.5" aria-hidden="true" /> 12+ ký tự
              </span>
              <span className="v2a-pw-item" data-ok={pw.upper}>
                <Check className="size-3.5" aria-hidden="true" /> Chữ hoa (A–Z)
              </span>
              <span className="v2a-pw-item" data-ok={pw.lower}>
                <Check className="size-3.5" aria-hidden="true" /> Chữ thường (a–z)
              </span>
              <span className="v2a-pw-item" data-ok={pw.digit}>
                <Check className="size-3.5" aria-hidden="true" /> Chữ số (0–9)
              </span>
              <span className="v2a-pw-item" data-ok={pw.symbol}>
                <Check className="size-3.5" aria-hidden="true" /> Ký tự đặc biệt
              </span>
            </div>
          </div>

          <p className="text-xs leading-5 text-[var(--v2a-ink-muted)]" data-v2a-register-consent>
            Khi bấm “Tạo tài khoản”, bạn đồng ý với{" "}
            <Link href="/terms" target="_blank" className="underline! underline-offset-4">Điều khoản dịch vụ</Link>{" "}
            và xác nhận đã đọc trang{" "}
            <Link href="/privacy" target="_blank" className="underline! underline-offset-4">Quyền riêng tư</Link>.
          </p>
          <button
            type="submit"
            disabled={busy || !displayName.trim() || !email.trim() || !pw.allPassed}
            className="v2a-btn-primary mt-2 w-full"
            data-v2a-register-submit
          >
            <UserPlus className="size-4" aria-hidden="true" />
            {busy ? "Đang tạo tài khoản…" : "Tạo tài khoản"}
          </button>
          <p className="text-xs leading-5 text-[var(--v2a-ink-muted)]">
            Bước tiếp theo, ADORA gửi mã 6 chữ số để xác minh email và hoàn tất đăng ký.
          </p>
        </form>

        <div className="mt-6 border-t border-[var(--v2a-hairline)] pt-5 text-sm text-[var(--v2a-ink-muted)]">
          <p>
            Đã có tài khoản ADORA?{" "}
            <Link
              href={buildAuthHref("/login", { returnTo: rawReturnTo, handoff })}
              className="font-semibold text-[var(--v2a-obsidian)] underline underline-offset-4"
              data-v2a-goto-login
            >
              Đăng nhập ngay
            </Link>
          </p>
        </div>
      </div>
    </AuthStage>
  );
}

export default function RegisterPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-dvh bg-[#f6f2ea] p-8 text-sm text-[#565d58]">
          Đang tải trang đăng ký…
        </div>
      }
    >
      <RegisterFormInner />
    </Suspense>
  );
}
