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
import {
  broadcastCustomerAuthChange,
  buildAuthHref,
  loadCustomerSession,
  sanitizeAuthReturnPath,
} from "@/lib/account-client";
import {
  deliveryNotice,
  nextPollDelayMs,
  type VerificationNotice,
  type VerificationProgress,
} from "@/lib/verification-status";

const OTP_LENGTH = 6;
const RESEND_COOLDOWN_SECONDS = 60;
const emptyCode = () => Array.from({ length: OTP_LENGTH }, () => "");

/** An account that signed in with the right password but has not verified its email yet. */
interface PendingAccount {
  id: string;
  email: string;
}

function VerifyEmailInner() {
  const params = useSearchParams();
  const initialToken = params.get("token")?.trim() ?? "";
  const initialEmail = params.get("email")?.trim() ?? "";

  const tokenRef = useRef<string>(initialToken);
  const consumedOnceRef = useRef(false);
  const digitRefs = useRef<Array<HTMLInputElement | null>>([]);

  const rawReturnTo = params.get("returnTo");
  const handoff = params.get("handoff") === "attach" ? "attach" : null;

  const [pendingAccount, setPendingAccount] = useState<PendingAccount | null>(null);
  const [signedIn, setSignedIn] = useState(false);
  const [phase, setPhase] = useState<"entering" | "verifying" | "verified">(
    initialToken ? "verifying" : "entering",
  );
  // Server-reported delivery state, and at most one message about the visitor's latest action.
  const [delivery, setDelivery] = useState<VerificationProgress | null>(null);
  const [actionError, setActionError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  const [email, setEmail] = useState(initialEmail);
  const [digits, setDigits] = useState<string[]>(emptyCode);
  const [resendBusy, setResendBusy] = useState(false);
  const [cooldown, setCooldown] = useState(0);

  // Mistyped email correction (signed-in unverified accounts only)
  const [showFixEmail, setShowFixEmail] = useState(false);
  const [newEmail, setNewEmail] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [fixBusy, setFixBusy] = useState(false);
  const [fixError, setFixError] = useState("");

  const finishVerified = useCallback(async () => {
    setPhase("verified");
    setActionError("");
    const user = await loadCustomerSession().catch(() => null);
    setSignedIn(Boolean(user));
    if (user) broadcastCustomerAuthChange();
  }, []);

  // Follow this browser's own verification email until its state can no longer change.
  useEffect(() => {
    let active = true;
    let timer: number | undefined;
    let attempts = 0;
    const check = async () => {
      attempts += 1;
      let delay: number | null = 5000;
      try {
        const resp = await fetch("/api/customer?action=verification-status", {
          cache: "no-store",
          credentials: "same-origin",
        });
        if (!active) return;
        if (resp.ok) {
          const next = (await resp.json()) as VerificationProgress;
          if (!active) return;
          if (next.status === "verified") {
            void finishVerified();
            return;
          }
          setDelivery(next);
          setCooldown(next.resend_after_seconds ?? 0);
          delay = nextPollDelayMs(next);
        } else {
          setDelivery((prev) => prev ?? { status: "none" });
        }
      } catch {
        // Keep the last known state; the next check or a resend recovers it.
      }
      if (active && delay !== null && attempts < 60) timer = window.setTimeout(check, delay);
    };
    void check();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [refreshKey, finishVerified]);

  // Signed-in state: a verified account is done; an unverified one can correct its email.
  useEffect(() => {
    let active = true;
    void fetch("/api/customer", { cache: "no-store", credentials: "same-origin" })
      .then(async (resp) => {
        if (!resp.ok || !active) return;
        const data = (await resp.json()) as {
          user: { email: string } | null;
          pending_verification?: PendingAccount;
        };
        if (!active) return;
        if (data.user && !tokenRef.current && !initialEmail) {
          setSignedIn(true);
          setPhase("verified");
        } else if (data.pending_verification) {
          const pending = data.pending_verification;
          setPendingAccount(pending);
          setEmail((prev) => prev || pending.email);
        }
      })
      .catch(() => {
        // Optional: the code can be entered without a session.
      });
    return () => {
      active = false;
    };
  }, [initialEmail]);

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
          setPhase("entering");
          setActionError(
            "Liên kết xác minh không hợp lệ, đã được sử dụng hoặc đã hết hạn. Hãy nhập mã 6 chữ số hoặc yêu cầu mã mới.",
          );
          return;
        }
        await finishVerified();
      })
      .catch(() => {
        tokenRef.current = "";
        setPhase("entering");
        setActionError("Chưa thể kết nối tới ADORA. Vui lòng nhập mã 6 chữ số hoặc gửi lại mã.");
      });
  }, [finishVerified]);

  const otpCode = digits.join("");

  const focusDigit = useCallback((index: number) => {
    const clamped = Math.max(0, Math.min(OTP_LENGTH - 1, index));
    digitRefs.current[clamped]?.focus();
    digitRefs.current[clamped]?.select();
  }, []);

  const handleDigitChange = (index: number, rawValue: string) => {
    setActionError("");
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
    setActionError("");
    const chars = pasted.split("");
    setDigits(() => Array.from({ length: OTP_LENGTH }, (_, idx) => chars[idx] ?? ""));
    focusDigit(Math.min(chars.length, OTP_LENGTH - 1));
  };

  const handleVerifyOtp = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const targetEmail = email.trim();
    if (!targetEmail || otpCode.length !== OTP_LENGTH) {
      setActionError("Vui lòng nhập email và đủ 6 chữ số của mã xác minh.");
      return;
    }
    setPhase("verifying");
    setActionError("");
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
      if (!resp.ok) {
        const data = (await resp.json().catch(() => ({}))) as { message?: string };
        setPhase("entering");
        setActionError(
          data.message ?? "Mã xác minh không đúng, đã hết hạn hoặc đã hết số lần thử.",
        );
        setDigits(emptyCode());
        focusDigit(0);
        return;
      }
      await finishVerified();
    } catch {
      setPhase("entering");
      setActionError("Chưa thể kết nối tới ADORA. Vui lòng thử lại sau giây lát.");
    }
  };

  const handleResendOtp = async () => {
    const targetEmail = email.trim();
    if (!targetEmail || cooldown > 0 || resendBusy) return;
    setResendBusy(true);
    setActionError("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "resend-verification-otp",
          email: targetEmail,
        }),
      });
      if (!resp.ok) {
        const data = (await resp.json().catch(() => ({}))) as { message?: string };
        setActionError(data.message ?? "Chưa thể gửi lại mã lúc này. Vui lòng thử lại sau ít phút.");
        return;
      }
      setDigits(emptyCode());
      setDelivery({ status: "queued" });
      setCooldown(RESEND_COOLDOWN_SECONDS);
      setRefreshKey((key) => key + 1);
      focusDigit(0);
    } catch {
      setActionError("Chưa thể gửi lại mã lúc này. Vui lòng thử lại sau ít phút.");
    } finally {
      setResendBusy(false);
    }
  };

  const handleUpdatePendingEmail = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!pendingAccount) return;
    setFixBusy(true);
    setFixError("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "x-adora-expected-customer": pendingAccount.id,
        },
        body: JSON.stringify({
          action: "update-pending-email",
          new_email: newEmail.trim(),
          current_password: currentPassword,
        }),
      });
      const data = (await resp.json().catch(() => ({}))) as {
        pending_verification?: PendingAccount;
        message?: string;
      };
      if (!resp.ok) {
        setFixError(
          data.message ?? "Không thể cập nhật địa chỉ email. Kiểm tra mật khẩu và email mới.",
        );
        return;
      }
      if (data.pending_verification) setPendingAccount(data.pending_verification);
      setEmail(data.pending_verification?.email ?? newEmail.trim());
      setCurrentPassword("");
      setNewEmail("");
      setDigits(emptyCode());
      setActionError("");
      setDelivery({ status: "queued" });
      setCooldown(RESEND_COOLDOWN_SECONDS);
      setRefreshKey((key) => key + 1);
      setShowFixEmail(false);
      focusDigit(0);
    } catch {
      setFixError("Chưa thể đổi email lúc này. Vui lòng thử lại.");
    } finally {
      setFixBusy(false);
    }
  };

  // Exactly one notice is visible at any time.
  const notice: VerificationNotice | null =
    phase === "verified"
      ? deliveryNotice("verified", email)
      : phase === "verifying"
        ? { tone: "info", text: "Đang kiểm tra mã xác minh…" }
        : actionError
          ? { tone: "error", text: actionError }
          : delivery
            ? deliveryNotice(delivery.status, email)
            : null;
  const NoticeIcon =
    notice?.tone === "success" ? CheckCircle2 : notice?.tone === "error" ? ShieldAlert : MailCheck;
  const loginHref = buildAuthHref("/login", { returnTo: rawReturnTo, handoff });
  const verifiedLoginHref = `${loginHref}${loginHref.includes("?") ? "&" : "?"}verified=1`;
  const continueHref = sanitizeAuthReturnPath(rawReturnTo, "/account");

  return (
    <AuthStage
      eyebrow="Xác minh email"
      headline="Xác minh email để hoàn tất đăng ký."
      subtitle="Mã 6 chữ số có hiệu lực 10 phút và chỉ dùng một lần."
      imageSrc="/images/home/highland-coffee-ritual.webp"
      imageCaption="Buổi sáng cao nguyên Đà Lạt · ADORA"
    >
      <div data-v2a-verify-page>
        <p className="v2a-eyebrow">Xác minh địa chỉ email</p>
        <h2 className="v2a-serif mt-2 text-[1.9rem] leading-[1.12] text-[var(--v2a-ink)]">
          {phase === "verified" ? "Đăng ký thành công" : "Nhập mã xác minh 6 chữ số"}
        </h2>

        {notice ? (
          <div
            className={`v2a-banner v2a-banner--${notice.tone} mt-5 flex items-start gap-2.5`}
            role={notice.tone === "error" ? "alert" : "status"}
            data-v2a-verify-notice={notice.tone}
            data-v2a-verify-state={phase === "entering" ? (delivery?.status ?? "none") : phase}
          >
            <NoticeIcon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <span className="min-w-0 break-words">{notice.text}</span>
          </div>
        ) : null}

        {phase === "verified" ? (
          <div className="mt-5 grid gap-4" data-v2a-verify-success>
            <p className="text-sm leading-6 text-[var(--v2a-ink-muted)]">
              {signedIn
                ? "Tài khoản ADORA của bạn đã sẵn sàng."
                : "Đăng nhập bằng mật khẩu bạn vừa đặt để bắt đầu."}
            </p>
            {signedIn ? (
              <Link href={continueHref} className="v2a-btn-primary w-full" data-v2a-verify-to-account>
                {continueHref === "/account" ? "Mở tài khoản" : "Tiếp tục hành trình"}
                <ArrowRight className="size-3.5" aria-hidden="true" />
              </Link>
            ) : (
              <Link href={verifiedLoginHref} className="v2a-btn-primary w-full" data-v2a-verify-to-login>
                Đăng nhập
                <ArrowRight className="size-3.5" aria-hidden="true" />
              </Link>
            )}
          </div>
        ) : null}

        {phase !== "verified" ? (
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
                <span>Mã xác minh 6 chữ số</span>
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
                    disabled={phase === "verifying"}
                    data-v2a-otp-digit={index}
                    className="h-13 w-full border border-[var(--v2a-hairline)] bg-[#fcfaf5] text-center font-mono text-xl font-semibold text-[var(--v2a-obsidian)] outline-none focus:border-[#17271e] focus:ring-2 focus:ring-[#17271e]/20 disabled:opacity-60"
                  />
                ))}
              </div>
              <p className="text-xs leading-5 text-[var(--v2a-ink-muted)]">
                Bạn có thể dán cả 6 chữ số vào ô bất kỳ.
              </p>
            </fieldset>

            <button
              type="submit"
              disabled={phase === "verifying" || !email.trim() || otpCode.length !== OTP_LENGTH}
              className="v2a-btn-primary w-full"
              data-v2a-otp-submit
            >
              <KeyRound className="size-4" aria-hidden="true" />
              {phase === "verifying" ? "Đang xác minh…" : "Xác minh và hoàn tất đăng ký"}
            </button>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--v2a-hairline)] pt-4">
              <span className="text-xs text-[var(--v2a-ink-muted)]">
                {cooldown > 0
                  ? "Bạn có thể yêu cầu mã mới khi hết thời gian chờ."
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
                    : "Gửi lại mã"}
              </button>
            </div>
          </form>
        ) : null}

        {pendingAccount && phase !== "verified" ? (
          <div className="mt-5 border-t border-[var(--v2a-hairline)] pt-4">
            <button
              type="button"
              onClick={() => setShowFixEmail((prev) => !prev)}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--v2a-obsidian)] underline underline-offset-4"
              data-v2a-toggle-fix-email
            >
              <Mail className="size-3.5" aria-hidden="true" />
              {showFixEmail ? "Đóng phần đổi email" : "Nhập nhầm email? Đổi email"}
            </button>

            {showFixEmail ? (
              <form
                onSubmit={handleUpdatePendingEmail}
                className="mt-4 grid gap-3 border border-[var(--v2a-hairline)] bg-[#faf7f0] p-4"
                data-v2a-fix-email-form
              >
                <p className="text-xs leading-5 text-[var(--v2a-ink-muted)]">
                  Chỉ dùng khi email chưa xác minh; mã OTP gửi tới email cũ sẽ bị hủy.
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
                    Mật khẩu hiện tại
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
                  {fixBusy ? "Đang cập nhật…" : "Đổi email & gửi lại mã"}
                </button>
              </form>
            ) : null}
          </div>
        ) : null}

        {phase !== "verified" ? (
          <div className="mt-6 grid gap-2 border-t border-[var(--v2a-hairline)] pt-5 text-sm leading-6 text-[var(--v2a-ink-muted)]">
            <p>
              Nếu email này đã có tài khoản được xác minh, ADORA sẽ không gửi mã mới. Hãy{" "}
              <Link
                href={loginHref}
                className="font-semibold text-[var(--v2a-obsidian)] underline underline-offset-4"
                data-v2a-verify-login-link
              >
                đăng nhập
              </Link>{" "}
              hoặc{" "}
              <Link
                href="/forgot-password"
                className="font-semibold text-[var(--v2a-obsidian)] underline underline-offset-4"
              >
                đặt lại mật khẩu
              </Link>
              .
            </p>
            {pendingAccount ? null : (
              <p>
                Nhập nhầm email?{" "}
                <Link
                  href={buildAuthHref("/register", { returnTo: rawReturnTo, handoff })}
                  className="font-semibold text-[var(--v2a-obsidian)] underline underline-offset-4"
                >
                  Đăng ký lại
                </Link>
              </p>
            )}
          </div>
        ) : null}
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
