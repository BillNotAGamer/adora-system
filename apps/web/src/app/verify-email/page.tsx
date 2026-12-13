"use client";

import {
  ArrowRight,
  CheckCircle2,
  Clock,
  KeyRound,
  Mail,
  MailCheck,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
  type ClipboardEvent,
  type FormEvent,
  type KeyboardEvent,
} from "react";

import { AuthStage } from "@/components/account/auth-stage";

const OTP_LENGTH = 6;
const RESEND_COOLDOWN_SECONDS = 60;

interface SessionCustomer {
  id: string;
  email: string;
  display_name: string;
  email_verified: boolean;
}

function VerifyEmailInner() {
  const params = useSearchParams();
  const initialToken = params.get("token")?.trim() ?? "";
  const initialEmail = params.get("email")?.trim() ?? "";

  const tokenRef = useRef<string>(initialToken);
  const consumedOnceRef = useRef(false);
  const digitRefs = useRef<Array<HTMLInputElement | null>>([]);

  const [sessionUser, setSessionUser] = useState<SessionCustomer | null>(null);
  const [externalEmailEnabled, setExternalEmailEnabled] = useState<boolean | null>(null);
  const [status, setStatus] = useState<"idle" | "verifying" | "verified" | "invalid">(
    initialToken ? "verifying" : "idle",
  );
  const [message, setMessage] = useState("");
  const [email, setEmail] = useState(initialEmail);
  const [digits, setDigits] = useState<string[]>(() => Array.from({ length: OTP_LENGTH }, () => ""));
  const [otpBusy, setOtpBusy] = useState(false);

  const [resendBusy, setResendBusy] = useState(false);
  const [resendMessage, setResendMessage] = useState("");
  const [cooldown, setCooldown] = useState<number>(initialEmail ? RESEND_COOLDOWN_SECONDS : 0);

  // Mistyped email correction (authenticated unverified users only)
  const [showFixEmail, setShowFixEmail] = useState(false);
  const [newEmail, setNewEmail] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [fixBusy, setFixBusy] = useState(false);
  const [fixNotice, setFixNotice] = useState("");
  const [fixError, setFixError] = useState("");

  // Check non-sensitive email delivery mode so public users are never misled under local_sink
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

  // Load current customer session if signed in (for auto-filling email & mistyped-email recovery)
  useEffect(() => {
    let active = true;
    void fetch("/api/customer", { cache: "no-store", credentials: "same-origin" })
      .then(async (resp) => {
        if (!resp.ok || !active) return;
        const data = (await resp.json()) as { user?: SessionCustomer | null };
        if (!active || !data.user) return;
        setSessionUser(data.user);
        setEmail((prev) => prev || data.user!.email);
        if (data.user.email_verified && !tokenRef.current) {
          setStatus("verified");
          setMessage("Địa chỉ email của tài khoản này đã được xác minh.");
        }
      })
      .catch(() => {
        // Optional session hydrate; unauthenticated OTP verification works seamlessly.
      });
    return () => {
      active = false;
    };
  }, []);

  // 60-second resend cooldown countdown
  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setInterval(() => {
      setCooldown((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [cooldown]);

  // Backward-compatible one-time verification link (?token=...)
  useEffect(() => {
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
        setMessage("Chưa thể kết nối máy chủ xác minh. Vui lòng thử nhập mã OTP hoặc gửi lại mã.");
      });
  }, []);

  const otpCode = digits.join("");

  const focusDigit = useCallback((index: number) => {
    const clamped = Math.max(0, Math.min(OTP_LENGTH - 1, index));
    digitRefs.current[clamped]?.focus();
    digitRefs.current[clamped]?.select();
  }, []);

  const handleDigitChange = (index: number, rawValue: string) => {
    const onlyDigits = rawValue.replace(/\D/g, "");
    if (!onlyDigits) {
      setDigits((prev) => {
        const next = [...prev];
        next[index] = "";
        return next;
      });
      return;
    }

    // Handle multi-digit autofill / iOS SMS-email one-time-code injection
    if (onlyDigits.length > 1) {
      const sliced = onlyDigits.slice(0, OTP_LENGTH).split("");
      setDigits((prev) => {
        const next = [...prev];
        for (let i = 0; i < OTP_LENGTH; i++) {
          next[i] = sliced[i] ?? "";
        }
        return next;
      });
      focusDigit(Math.min(sliced.length, OTP_LENGTH - 1));
      return;
    }

    setDigits((prev) => {
      const next = [...prev];
      next[index] = onlyDigits;
      return next;
    });
    if (index < OTP_LENGTH - 1) {
      focusDigit(index + 1);
    }
  };

  const handleDigitKeyDown = (index: number, event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Backspace") {
      if (digits[index]) {
        event.preventDefault();
        setDigits((prev) => {
          const next = [...prev];
          next[index] = "";
          return next;
        });
      } else if (index > 0) {
        event.preventDefault();
        setDigits((prev) => {
          const next = [...prev];
          next[index - 1] = "";
          return next;
        });
        focusDigit(index - 1);
      }
    } else if (event.key === "ArrowLeft" && index > 0) {
      event.preventDefault();
      focusDigit(index - 1);
    } else if (event.key === "ArrowRight" && index < OTP_LENGTH - 1) {
      event.preventDefault();
      focusDigit(index + 1);
    }
  };

  const handleDigitPaste = (event: ClipboardEvent<HTMLInputElement>) => {
    const pasted = event.clipboardData.getData("text").replace(/\D/g, "").slice(0, OTP_LENGTH);
    if (!pasted) return;
    event.preventDefault();
    const chars = pasted.split("");
    setDigits(() => Array.from({ length: OTP_LENGTH }, (_, idx) => chars[idx] ?? ""));
    focusDigit(Math.min(chars.length, OTP_LENGTH - 1));
  };

  const handleVerifyOtp = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const targetEmail = email.trim();
    if (!targetEmail || otpCode.length !== OTP_LENGTH) {
      setStatus("invalid");
      setMessage("Vui lòng nhập đầy đủ địa chỉ email và đủ 6 chữ số mã OTP.");
      return;
    }
    setOtpBusy(true);
    setStatus("verifying");
    setMessage("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "verify-email-otp",
          email: targetEmail,
          otp_code: otpCode,
        }),
      });
      const data = (await resp.json().catch(() => ({}))) as { message?: string };
      if (!resp.ok) {
        setStatus("invalid");
        setMessage(
          data.message ??
            "Mã OTP 6 chữ số không chính xác, đã hết hạn hoặc đã vượt quá số lần thử cho phép.",
        );
        setDigits(Array.from({ length: OTP_LENGTH }, () => ""));
        focusDigit(0);
        return;
      }
      setStatus("verified");
      setMessage(
        data.message ??
          "Địa chỉ email của bạn đã được xác minh thành công bằng mã OTP 6 chữ số.",
      );
      setSessionUser((prev) => (prev ? { ...prev, email_verified: true } : prev));
    } catch {
      setStatus("invalid");
      setMessage("Chưa thể kết nối máy chủ xác minh ADORA. Vui lòng thử lại sau giây lát.");
    } finally {
      setOtpBusy(false);
    }
  };

  const handleResendOtp = async () => {
    const targetEmail = email.trim();
    if (!targetEmail || cooldown > 0 || resendBusy) return;
    setResendBusy(true);
    setResendMessage("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "resend-verification-otp",
          email: targetEmail,
        }),
      });
      const data = (await resp.json().catch(() => ({}))) as { message?: string };
      if (!resp.ok) {
        setResendMessage(
          data.message ?? "Bạn thao tác quá nhanh. Vui lòng đợi hết thời gian chờ rồi thử lại.",
        );
        return;
      }
      setCooldown(RESEND_COOLDOWN_SECONDS);
      setDigits(Array.from({ length: OTP_LENGTH }, () => ""));
      setResendMessage(
        data.message ??
          "Nếu email này thuộc tài khoản chưa xác minh và đã qua thời gian chờ, chúng tôi đã gửi mã OTP 6 chữ số mới (mã cũ tự động hết hiệu lực).",
      );
      focusDigit(0);
    } catch {
      setResendMessage("Chưa thể gửi lại mã OTP lúc này. Vui lòng thử lại sau.");
    } finally {
      setResendBusy(false);
    }
  };

  const handleUpdatePendingEmail = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!sessionUser || sessionUser.email_verified) return;
    setFixBusy(true);
    setFixError("");
    setFixNotice("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "x-adora-expected-customer": sessionUser.id,
        },
        body: JSON.stringify({
          action: "update-pending-email",
          new_email: newEmail.trim(),
          current_password: currentPassword,
        }),
      });
      const data = (await resp.json().catch(() => ({}))) as {
        user?: SessionCustomer;
        message?: string;
      };
      if (!resp.ok) {
        setFixError(
          data.message ?? "Không thể cập nhật địa chỉ email. Kiểm tra mật khẩu và email mới.",
        );
        return;
      }
      if (data.user) {
        setSessionUser(data.user);
        setEmail(data.user.email);
      } else {
        setEmail(newEmail.trim());
      }
      setCurrentPassword("");
      setNewEmail("");
      setDigits(Array.from({ length: OTP_LENGTH }, () => ""));
      setCooldown(RESEND_COOLDOWN_SECONDS);
      setFixNotice(
        data.message ??
          "Đã cập nhật email chưa xác minh và gửi mã OTP 6 chữ số mới tới hộp thư mới.",
      );
      setShowFixEmail(false);
      focusDigit(0);
    } catch {
      setFixError("Chưa thể kết nối máy chủ cập nhật email. Vui lòng thử lại.");
    } finally {
      setFixBusy(false);
    }
  };

  return (
    <AuthStage
      eyebrow="Xác minh thành viên · OTP 6 chữ số"
      headline="Bảo vệ địa chỉ email và lịch sử hành trình của bạn."
      subtitle="Nhập mã xác minh 6 chữ số có hiệu lực 10 phút từ hộp thư ADORA. Mã được băm bảo mật một chiều, chỉ dùng một lần và tự hủy ngay khi bạn yêu cầu mã mới."
      imageSrc="/images/home/highland-coffee-ritual.webp"
      imageCaption="Ảnh tư liệu buổi sáng cao nguyên Đà Lạt · ADORA"
    >
      <div data-v2a-verify-page>
        <p className="v2a-eyebrow">Xác minh địa chỉ email</p>
        <h2 className="v2a-serif mt-2 text-[1.9rem] leading-[1.12] text-[var(--v2a-ink)]">
          {status === "verified" ? "Email đã được xác minh" : "Nhập mã xác minh 6 chữ số"}
        </h2>

        {externalEmailEnabled === false && status !== "verified" ? (
          <div
            className="v2a-banner v2a-banner--info mt-4 text-xs leading-5"
            role="status"
            data-v2a-verify-local-sink-banner
          >
            <strong>Lưu ý vận hành:</strong> Dịch vụ gửi email giao dịch ra bên ngoài (Brevo) hiện chưa được kích hoạt trên máy chủ (đang chạy chế độ lưu nội bộ). Mã OTP sẽ chưa được gửi tới hộp thư thật cho tới khi quản trị viên bật gửi email trực tuyến.
          </div>
        ) : null}

        {status === "verifying" ? (
          <div className="v2a-banner v2a-banner--info mt-5 flex items-center gap-2.5" role="status">
            <MailCheck className="size-4 shrink-0" aria-hidden="true" />
            <span>Đang kiểm tra mã xác minh một lần của bạn…</span>
          </div>
        ) : null}

        {status === "verified" ? (
          <div className="mt-5 grid gap-4" data-v2a-verify-success>
            <div className="v2a-banner v2a-banner--success flex items-start gap-2.5" role="status">
              <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <span>{message}</span>
            </div>
            <p className="text-xs leading-5 text-[var(--v2a-ink-muted)]">
              Thư chào mừng thành viên ADORA đã được xếp hàng gửi tới hộp thư đã xác minh của bạn.
            </p>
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
          <div
            className="v2a-banner v2a-banner--error mt-5 flex items-start gap-2.5"
            role="alert"
            data-v2a-verify-invalid
          >
            <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span>{message}</span>
          </div>
        ) : null}

        {status !== "verified" ? (
          <form onSubmit={handleVerifyOtp} className="mt-6 grid gap-5" data-v2a-otp-form>
            <div className="v2a-field">
              <label htmlFor="verify-otp-email" className="v2a-label">
                Địa chỉ email đã đăng ký
              </label>
              <input
                id="verify-otp-email"
                type="email"
                required
                maxLength={254}
                autoComplete="email"
                placeholder="ban@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="v2a-input"
                data-v2a-otp-email
              />
            </div>

            <fieldset className="grid gap-2.5 border-0 p-0">
              <legend className="v2a-label flex items-center justify-between gap-2">
                <span>Mã OTP 6 chữ số (hiệu lực 10 phút)</span>
                <span className="inline-flex items-center gap-1 text-[0.72rem] font-normal text-[var(--v2a-ink-muted)]">
                  <Clock className="size-3.5" aria-hidden="true" />
                  Tối đa 5 lần nhập sai
                </span>
              </legend>

              <div
                className="grid grid-cols-6 gap-2 sm:gap-2.5"
                role="group"
                aria-label="Nhập 6 chữ số mã OTP xác minh email"
                data-v2a-otp-group
              >
                {digits.map((digit, index) => (
                  <input
                    key={index}
                    ref={(el) => {
                      digitRefs.current[index] = el;
                    }}
                    type="text"
                    inputMode="numeric"
                    pattern="[0-9]*"
                    maxLength={index === 0 ? OTP_LENGTH : 1}
                    autoComplete={index === 0 ? "one-time-code" : "off"}
                    aria-label={`Chữ số OTP thứ ${index + 1} trên 6`}
                    value={digit}
                    onChange={(e) => handleDigitChange(index, e.target.value)}
                    onKeyDown={(e) => handleDigitKeyDown(index, e)}
                    onPaste={handleDigitPaste}
                    disabled={otpBusy}
                    data-v2a-otp-digit={index}
                    className="h-13 w-full border border-[var(--v2a-hairline)] bg-[#fcfaf5] text-center font-mono text-xl font-semibold text-[var(--v2a-obsidian)] outline-none focus:border-[#17271e] focus:ring-2 focus:ring-[#17271e]/20 disabled:opacity-60"
                  />
                ))}
              </div>
              <p className="text-xs leading-5 text-[var(--v2a-ink-muted)]">
                Bạn có thể dán trực tiếp cả 6 chữ số vào bất kỳ ô nào hoặc dùng phím mũi tên để điều chỉnh.
              </p>
            </fieldset>

            <button
              type="submit"
              disabled={otpBusy || !email.trim() || otpCode.length !== OTP_LENGTH}
              className="v2a-btn-primary w-full"
              data-v2a-otp-submit
            >
              <KeyRound className="size-4" aria-hidden="true" />
              {otpBusy ? "Đang xác minh mã OTP…" : "Xác minh địa chỉ email"}
            </button>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--v2a-hairline)] pt-4">
              <span className="text-xs text-[var(--v2a-ink-muted)]">
                {cooldown > 0
                  ? `Có thể gửi lại mã OTP sau ${cooldown} giây`
                  : "Chưa nhận được mã hoặc mã đã hết hạn?"}
              </span>
              <button
                type="button"
                disabled={resendBusy || cooldown > 0 || !email.trim()}
                onClick={() => void handleResendOtp()}
                className="v2a-btn-outline text-xs"
                data-v2a-resend-otp-btn
              >
                <RefreshCw className="size-3.5" aria-hidden="true" />
                {resendBusy
                  ? "Đang gửi lại…"
                  : cooldown > 0
                    ? `Gửi lại sau ${cooldown}s`
                    : "Gửi lại mã OTP mới"}
              </button>
            </div>
          </form>
        ) : null}

        {resendMessage ? (
          <div className="v2a-banner v2a-banner--info mt-4" role="status" data-v2a-resend-status>
            {resendMessage}
          </div>
        ) : null}

        {fixNotice ? (
          <div className="v2a-banner v2a-banner--success mt-4" role="status" data-v2a-fix-email-ok>
            {fixNotice}
          </div>
        ) : null}

        {sessionUser && !sessionUser.email_verified && status !== "verified" ? (
          <div className="mt-5 border-t border-[var(--v2a-hairline)] pt-4">
            <button
              type="button"
              onClick={() => setShowFixEmail((prev) => !prev)}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--v2a-obsidian)] underline underline-offset-4"
              data-v2a-toggle-fix-email
            >
              <Mail className="size-3.5" aria-hidden="true" />
              {showFixEmail ? "Đóng biểu mẫu đổi email chưa xác minh" : "Nhập nhầm email lúc đăng ký? Đổi email"}
            </button>

            {showFixEmail ? (
              <form
                onSubmit={handleUpdatePendingEmail}
                className="mt-4 grid gap-3 border border-[var(--v2a-hairline)] bg-[#faf7f0] p-4"
                data-v2a-fix-email-form
              >
                <p className="text-xs leading-5 text-[var(--v2a-ink-muted)]">
                  Chỉ áp dụng khi tài khoản chưa xác minh email. Mọi mã OTP gửi tới email cũ sẽ tự động bị hủy.
                </p>
                {fixError ? (
                  <div className="v2a-banner v2a-banner--error text-xs" role="alert">
                    {fixError}
                  </div>
                ) : null}
                <div className="v2a-field">
                  <label htmlFor="fix-new-email" className="v2a-label">
                    Địa chỉ email mới
                  </label>
                  <input
                    id="fix-new-email"
                    type="email"
                    required
                    maxLength={254}
                    value={newEmail}
                    onChange={(e) => setNewEmail(e.target.value)}
                    placeholder="email-chinh-xac@example.com"
                    className="v2a-input"
                  />
                </div>
                <div className="v2a-field">
                  <label htmlFor="fix-current-pw" className="v2a-label">
                    Xác nhận mật khẩu hiện tại
                  </label>
                  <input
                    id="fix-current-pw"
                    type="password"
                    required
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    className="v2a-input"
                  />
                </div>
                <button
                  type="submit"
                  disabled={fixBusy || !newEmail.trim() || !currentPassword}
                  className="v2a-btn-primary text-xs"
                >
                  {fixBusy ? "Đang cập nhật…" : "Cập nhật email & gửi mã OTP mới"}
                </button>
              </form>
            ) : null}
          </div>
        ) : null}

        <div className="mt-6 border-t border-[var(--v2a-hairline)] pt-5 text-sm text-[var(--v2a-ink-muted)]">
          <Link
            href="/login"
            className="font-semibold text-[var(--v2a-obsidian)] underline underline-offset-4"
          >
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
