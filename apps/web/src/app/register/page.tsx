"use client";

import { ArrowRight, Check, CheckCircle2, Eye, EyeOff, UserPlus } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";

import { AuthStage } from "@/components/account/auth-stage";
import { buildAuthHref, evaluatePasswordPolicy } from "@/lib/account-client";

function RegisterFormInner() {
  const params = useSearchParams();
  const rawReturnTo = params.get("returnTo");
  const handoff = params.get("handoff") === "attach" ? "attach" : null;

  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [submittedNotice, setSubmittedNotice] = useState("");
  const [externalEmailDelivered, setExternalEmailDelivered] = useState(false);

  const pw = evaluatePasswordPolicy(password);
  const loginAfterRegisterHref = (() => {
    const base = buildAuthHref("/login", { returnTo: rawReturnTo, handoff });
    return base.includes("?") ? `${base}&registered=1` : `${base}?registered=1`;
  })();

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!pw.allPassed) {
      setErrorMsg("Mật khẩu cần tối thiểu 12 ký tự gồm chữ thường, chữ hoa, số và ký tự đặc biệt.");
      return;
    }
    setBusy(true);
    setErrorMsg("");
    setSubmittedNotice("");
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
          setErrorMsg("Không thể tiếp nhận đăng ký. Vui lòng kiểm tra lại email và mật khẩu.");
        }
        return;
      }
      const data = (await resp.json()) as {
        message?: string;
        external_email_delivered?: boolean;
      };
      setPassword("");
      setExternalEmailDelivered(Boolean(data.external_email_delivered));
      setSubmittedNotice(
        data.message ??
          "Yêu cầu đăng ký đã được tiếp nhận. Nếu email hợp lệ và dịch vụ gửi email đã bật, hướng dẫn xác minh sẽ được gửi tới hộp thư của bạn.",
      );
    } catch {
      setErrorMsg("Chưa thể kết nối máy chủ đăng ký ADORA. Vui lòng thử lại.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthStage
      eyebrow="Gia nhập ADORA"
      headline="Tạo tài khoản cho những chuyến đi có chiều sâu."
      subtitle="Lưu lại hành trình cùng Travel Concierge, quản lý bản nháp theo ngày và tải Hồ sơ Travel Dossier bất biến."
      imageSrc="/images/discover/dalat-lake-dusk.webp"
      imageCaption="Ảnh tư liệu Đà Lạt lúc hoàng hôn · Thành viên ADORA"
    >
      <div data-v2a-register-page>
        <p className="v2a-eyebrow">Tạo tài khoản thành viên</p>
        <h2 className="v2a-serif mt-2 text-[1.9rem] leading-[1.12] text-[var(--v2a-ink)]">
          Bắt đầu hành trình riêng
        </h2>
        <p className="mt-2 text-sm leading-6 text-[var(--v2a-ink-muted)]">
          Tài khoản công khai luôn được cấp quyền khách du lịch tiêu chuẩn. Sự đồng ý dùng AI luôn tách biệt và chỉ hỏi khi bạn kích hoạt Concierge.
        </p>

        {handoff === "attach" ? (
          <div className="v2a-banner v2a-banner--info mt-5" role="status" data-v2a-handoff-banner>
            <strong className="font-semibold">Bản nháp hành trình đang được giữ an toàn.</strong> Sau khi tạo tài khoản và đăng nhập, bạn sẽ quay lại đúng hành trình để chủ động xác nhận gắn vào tài khoản.
          </div>
        ) : null}

        {errorMsg ? (
          <div className="v2a-banner v2a-banner--error mt-4" role="alert" data-v2a-register-error>
            {errorMsg}
          </div>
        ) : null}

        {submittedNotice ? (
          <div className="mt-6 grid gap-4" data-v2a-register-success>
            <div className="v2a-banner v2a-banner--success flex items-start gap-2.5" role="status">
              <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <span>{submittedNotice}</span>
            </div>
            {externalEmailDelivered ? (
              <p className="text-xs leading-5 text-[var(--v2a-ink-muted)]">
                Chúng tôi đã xếp hàng gửi mã OTP 6 chữ số (hiệu lực 10 phút) tới địa chỉ email của bạn.
              </p>
            ) : (
              <p
                className="v2a-banner v2a-banner--info text-xs leading-5"
                data-v2a-local-sink-notice
              >
                Chế độ email hiện tại đang lưu nội bộ trên máy chủ (chưa bật gửi thư ra hộp thư thật), vì vậy mã OTP chưa được gửi tới email cá nhân của bạn. Bạn có thể đăng nhập trực tiếp để tiếp tục sử dụng tài khoản.
              </p>
            )}
            <div className="flex flex-col gap-2.5 sm:flex-row">
              {externalEmailDelivered ? (
                <>
                  <Link
                    href={`/verify-email?email=${encodeURIComponent(email.trim())}`}
                    className="v2a-btn-primary flex-1"
                    data-v2a-continue-verify-otp
                  >
                    Nhập mã OTP 6 chữ số
                    <ArrowRight className="size-3.5" aria-hidden="true" />
                  </Link>
                  <Link
                    href={loginAfterRegisterHref}
                    className="v2a-btn-outline flex-1"
                    data-v2a-continue-login
                  >
                    Tiếp tục đăng nhập
                  </Link>
                </>
              ) : (
                <Link
                  href={loginAfterRegisterHref}
                  className="v2a-btn-primary flex-1"
                  data-v2a-continue-login
                >
                  Tiếp tục đăng nhập
                  <ArrowRight className="size-3.5" aria-hidden="true" />
                </Link>
              )}
            </div>
          </div>
        ) : (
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
                Mật khẩu bảo mật (tối thiểu 12 ký tự)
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
                  <Check className="size-3.5" aria-hidden="true" /> Từ 12 ký tự trở lên
                </span>
                <span className="v2a-pw-item" data-ok={pw.upper}>
                  <Check className="size-3.5" aria-hidden="true" /> Có chữ in hoa (A–Z)
                </span>
                <span className="v2a-pw-item" data-ok={pw.lower}>
                  <Check className="size-3.5" aria-hidden="true" /> Có chữ thường (a–z)
                </span>
                <span className="v2a-pw-item" data-ok={pw.digit}>
                  <Check className="size-3.5" aria-hidden="true" /> Có chữ số (0–9)
                </span>
                <span className="v2a-pw-item" data-ok={pw.symbol}>
                  <Check className="size-3.5" aria-hidden="true" /> Có ký tự đặc biệt
                </span>
              </div>
            </div>

            <button
              type="submit"
              disabled={busy || !displayName.trim() || !email.trim() || !pw.allPassed}
              className="v2a-btn-primary mt-2 w-full"
              data-v2a-register-submit
            >
              <UserPlus className="size-4" aria-hidden="true" />
              {busy ? "Đang tạo tài khoản…" : "Tạo tài khoản thành viên"}
            </button>
          </form>
        )}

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
          Đang tải trang đăng ký thành viên ADORA…
        </div>
      }
    >
      <RegisterFormInner />
    </Suspense>
  );
}
