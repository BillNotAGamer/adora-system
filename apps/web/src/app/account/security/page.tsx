"use client";

import {
  Check,
  CheckCircle2,
  KeyRound,
  LogOut,
  Monitor,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { AccountShell } from "@/components/account/account-shell";
import {
  broadcastCustomerAuthChange,
  evaluatePasswordPolicy,
  formatViDateTime,
  type AccountProfileDto,
  type ActiveSessionsResponseDto,
  type CustomerSessionUser,
} from "@/lib/account-client";

function SecurityContent({
  customer,
  refreshMember,
}: Readonly<{ customer: CustomerSessionUser; refreshMember: () => Promise<void> }>) {
  const router = useRouter();
  const [sessionsData, setSessionsData] = useState<ActiveSessionsResponseDto | null>(null);
  const [aiConsentDefault, setAiConsentDefault] = useState(Boolean(customer.ai_consent_default));
  const [loadingSessions, setLoadingSessions] = useState(true);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwBusy, setPwBusy] = useState(false);

  const [sessionBusyId, setSessionBusyId] = useState<string | null>(null);
  const [revokeOthersBusy, setRevokeOthersBusy] = useState(false);
  const [resendBusy, setResendBusy] = useState(false);
  const [privacyBusy, setPrivacyBusy] = useState(false);

  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const pw = evaluatePasswordPolicy(newPassword);
  const pwMatches = Boolean(newPassword) && newPassword === confirmPassword;

  const fetchSecurityData = useCallback(async () => {
    setLoadingSessions(true);
    try {
      const [sessResp, profResp] = await Promise.all([
        fetch("/api/customer/account?section=sessions", {
          cache: "no-store",
          headers: { "X-Adora-Expected-Customer": customer.id },
        }),
        fetch("/api/customer/account?section=profile", {
          cache: "no-store",
          headers: { "X-Adora-Expected-Customer": customer.id },
        }),
      ]);
      if (sessResp.ok) {
        setSessionsData((await sessResp.json()) as ActiveSessionsResponseDto);
      }
      if (profResp.ok) {
        const prof = (await profResp.json()) as AccountProfileDto;
        setAiConsentDefault(Boolean(prof.ai_consent_default));
      }
    } finally {
      setLoadingSessions(false);
    }
  }, [customer.id]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void fetchSecurityData();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [fetchSecurityData]);

  const handleChangePassword = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!pw.allPassed || !pwMatches) return;
    setPwBusy(true);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Adora-Expected-Customer": customer.id,
        },
        body: JSON.stringify({
          action: "change-password",
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      if (!resp.ok) {
        const err = (await resp.json().catch(() => ({}))) as { message?: string };
        throw new Error(err.message ?? "Không thể đổi mật khẩu.");
      }
      const data = (await resp.json()) as { message?: string };
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setStatusMsg(
        data.message ?? "Đã đổi mật khẩu và thu hồi toàn bộ phiên đăng nhập trên các thiết bị khác.",
      );
      await fetchSecurityData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Đổi mật khẩu thất bại.");
    } finally {
      setPwBusy(false);
    }
  };

  const handleRevokeSession = async (sessionId: string, isCurrent: boolean) => {
    setSessionBusyId(sessionId);
    setStatusMsg("");
    setErrorMsg("");
    try {
      if (isCurrent) {
        await fetch("/api/customer", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "logout" }),
        });
        broadcastCustomerAuthChange();
        router.replace("/login");
        return;
      }
      const resp = await fetch(`/api/customer/account?section=sessions&id=${sessionId}`, {
        method: "DELETE",
        headers: { "X-Adora-Expected-Customer": customer.id },
      });
      if (!resp.ok) throw new Error("Không thể thu hồi phiên này.");
      setStatusMsg("Đã thu hồi phiên đăng nhập được chọn.");
      await fetchSecurityData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Thu hồi phiên thất bại.");
    } finally {
      setSessionBusyId(null);
    }
  };

  const handleRevokeOthers = async () => {
    setRevokeOthersBusy(true);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const resp = await fetch("/api/customer/account?section=revoke-others", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Adora-Expected-Customer": customer.id,
        },
        body: "{}",
      });
      if (!resp.ok) throw new Error("Không thể thu hồi các phiên khác.");
      const data = (await resp.json()) as { message?: string };
      setStatusMsg(data.message ?? "Đã đăng xuất mọi thiết bị khác.");
      await fetchSecurityData();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Thao tác thất bại.");
    } finally {
      setRevokeOthersBusy(false);
    }
  };

  const handleResendVerification = async () => {
    setResendBusy(true);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "resend-verification" }),
      });
      const data = (await resp.json()) as { message?: string };
      setStatusMsg(data.message ?? "Đã gửi lại liên kết xác minh email.");
    } catch {
      setErrorMsg("Không thể gửi liên kết xác minh lúc này.");
    } finally {
      setResendBusy(false);
    }
  };

  const handleToggleAiDefault = async (next: boolean) => {
    setPrivacyBusy(true);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const resp = await fetch("/api/customer/account?section=profile", {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          "X-Adora-Expected-Customer": customer.id,
        },
        body: JSON.stringify({ ai_consent_default: next }),
      });
      if (!resp.ok) throw new Error("Không thể cập nhật tuỳ chọn quyền riêng tư AI.");
      setAiConsentDefault(next);
      await refreshMember();
      setStatusMsg(
        next
          ? "Đã bật ghi nhớ tuỳ chọn AI mặc định cho các hội thoại mới (bạn vẫn có thể tắt bất cứ lúc nào trong Concierge)."
          : "Đã tắt tuỳ chọn AI mặc định — ADORA luôn hỏi lại trước khi kết nối AI trực tiếp.",
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Cập nhật thất bại.");
    } finally {
      setPrivacyBusy(false);
    }
  };

  return (
    <div className="grid gap-6" data-v2a-security-page>
      {statusMsg ? (
        <div className="v2a-banner v2a-banner--success flex items-start gap-2.5" role="status" data-v2a-security-status>
          <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>{statusMsg}</span>
        </div>
      ) : null}
      {errorMsg ? (
        <div className="v2a-banner v2a-banner--error" role="alert" data-v2a-security-error>
          {errorMsg}
        </div>
      ) : null}

      {/* Email Verification Status */}
      <section className="v2a-surface v2a-surface--white flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="v2a-eyebrow">Xác minh danh tính</p>
          <h2 className="v2a-serif mt-1 text-2xl">Trạng thái Email</h2>
          <p className="mt-1 text-sm text-[var(--v2a-ink-muted)]">
            {customer.email} ·{" "}
            {customer.email_verified
              ? `Đã xác minh${customer.email_verified_at ? ` vào ${formatViDateTime(customer.email_verified_at)}` : ""}`
              : "Chưa xác minh địa chỉ email"}
          </p>
        </div>
        {customer.email_verified ? (
          <span className="v2a-pill v2a-pill--verified">
            <ShieldCheck className="size-3.5" aria-hidden="true" />
            Đã xác minh
          </span>
        ) : (
          <button
            type="button"
            disabled={resendBusy}
            onClick={() => void handleResendVerification()}
            className="v2a-btn-primary v2a-btn-sm"
            data-v2a-security-resend
          >
            <RefreshCw className="size-3.5" aria-hidden="true" />
            {resendBusy ? "Đang gửi…" : "Gửi liên kết xác minh"}
          </button>
        )}
      </section>

      {/* Change Password */}
      <section className="v2a-surface v2a-surface--white">
        <p className="v2a-eyebrow">Mật khẩu tài khoản</p>
        <h2 className="v2a-serif mt-1 text-2xl">Đổi mật khẩu</h2>
        <p className="mt-1 text-xs leading-5 text-[var(--v2a-ink-muted)]">
          Đổi mật khẩu yêu cầu xác thực mật khẩu hiện tại, xoay vòng token phiên hiện tại và thu hồi ngay toàn bộ phiên trên các thiết bị khác.
        </p>

        <form onSubmit={handleChangePassword} className="mt-5 grid max-w-xl gap-4" data-v2a-change-pw-form>
          <div className="v2a-field">
            <label htmlFor="sec-cur-pw" className="v2a-label">
              Mật khẩu hiện tại
            </label>
            <input
              id="sec-cur-pw"
              type="password"
              required
              autoComplete="current-password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="v2a-input"
              data-v2a-cur-password
            />
          </div>

          <div className="v2a-field">
            <label htmlFor="sec-new-pw" className="v2a-label">
              Mật khẩu mới (tối thiểu 12 ký tự)
            </label>
            <input
              id="sec-new-pw"
              type="password"
              required
              minLength={12}
              maxLength={128}
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="v2a-input"
              data-v2a-new-password
            />
            <div className="v2a-pw-grid">
              <span className="v2a-pw-item" data-ok={pw.length}>
                <Check className="size-3.5" aria-hidden="true" /> 12+ ký tự
              </span>
              <span className="v2a-pw-item" data-ok={pw.upper}>
                <Check className="size-3.5" aria-hidden="true" /> Chữ hoa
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
            <label htmlFor="sec-confirm-pw" className="v2a-label">
              Xác nhận mật khẩu mới
            </label>
            <input
              id="sec-confirm-pw"
              type="password"
              required
              minLength={12}
              maxLength={128}
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="v2a-input"
              data-v2a-confirm-password
            />
          </div>

          <div>
            <button
              type="submit"
              disabled={pwBusy || !currentPassword || !pw.allPassed || !pwMatches}
              className="v2a-btn-primary"
              data-v2a-change-pw-submit
            >
              <KeyRound className="size-4" aria-hidden="true" />
              {pwBusy ? "Đang cập nhật…" : "Cập nhật mật khẩu"}
            </button>
          </div>
        </form>
      </section>

      {/* Active Sessions */}
      <section className="v2a-surface v2a-surface--white grid gap-4" data-v2a-sessions-section>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="v2a-eyebrow">Quản lý phiên thực tế</p>
            <h2 className="v2a-serif mt-1 text-2xl">
              Các phiên đang hoạt động ({sessionsData?.total_active ?? 0})
            </h2>
            <p className="mt-1 text-xs leading-5 text-[var(--v2a-ink-muted)]">
              Dữ liệu phản ánh trực tiếp bảng phiên xoay vòng trong PostgreSQL (chỉ hiển thị thông tin trình duyệt thực tế, không ước đoán vị trí giả).
            </p>
          </div>
          <button
            type="button"
            disabled={revokeOthersBusy}
            onClick={() => void handleRevokeOthers()}
            className="v2a-btn-outline v2a-btn-sm"
            data-v2a-revoke-others-btn
          >
            <LogOut className="size-3.5" aria-hidden="true" />
            {revokeOthersBusy ? "Đang thu hồi…" : "Đăng xuất mọi thiết bị khác"}
          </button>
        </div>

        {loadingSessions ? (
          <p className="text-sm text-[var(--v2a-ink-muted)]">Đang tải danh sách phiên…</p>
        ) : !sessionsData || sessionsData.sessions.length === 0 ? (
          <p className="text-sm text-[var(--v2a-ink-muted)]">Không ghi nhận phiên đang hoạt động nào.</p>
        ) : (
          <ul className="grid gap-3">
            {sessionsData.sessions.map((sess) => (
              <li
                key={sess.id}
                className="flex flex-wrap items-center justify-between gap-3 border border-[var(--v2a-hairline)] bg-[var(--v2a-ivory)] p-3.5"
                data-v2a-session-row={sess.id}
                data-v2a-session-current={sess.is_current}
              >
                <div className="flex items-start gap-3">
                  <Monitor className="mt-0.5 size-4 text-[var(--v2a-forest)]" aria-hidden="true" />
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-[var(--v2a-ink)]">
                        {sess.client_label}
                      </span>
                      {sess.is_current ? (
                        <span className="v2a-pill v2a-pill--verified">Phiên hiện tại</span>
                      ) : null}
                    </div>
                    <p className="mt-0.5 text-xs text-[var(--v2a-ink-muted)]">
                      Tạo lúc {formatViDateTime(sess.created_at)}
                      {sess.last_used_at ? ` · Dùng gần nhất ${formatViDateTime(sess.last_used_at)}` : ""}{" "}
                      · Hết hạn {formatViDateTime(sess.expires_at)}
                    </p>
                  </div>
                </div>

                <button
                  type="button"
                  disabled={sessionBusyId === sess.id}
                  onClick={() => void handleRevokeSession(sess.id, sess.is_current)}
                  className="v2a-btn-danger v2a-btn-sm"
                  data-v2a-revoke-session-btn
                >
                  <Trash2 className="size-3.5" aria-hidden="true" />
                  {sess.is_current ? "Đăng xuất phiên này" : "Thu hồi phiên"}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Privacy & Retention Boundary */}
      <section className="v2a-surface v2a-surface--white grid gap-4">
        <div>
          <p className="v2a-eyebrow">Quyền riêng tư & Lưu trữ</p>
          <h2 className="v2a-serif mt-1 text-2xl">Tuỳ chọn AI & Ranh giới dữ liệu</h2>
        </div>

        <label className="flex items-start gap-2.5 text-sm text-[var(--v2a-ink)]">
          <input
            type="checkbox"
            checked={aiConsentDefault}
            disabled={privacyBusy}
            onChange={(e) => void handleToggleAiDefault(e.target.checked)}
            className="mt-1 size-4 accent-[var(--v2a-forest)]"
            data-v2a-ai-consent-default
          />
          <span>
            Ghi nhớ sẵn tuỳ chọn cho phép AI trực tiếp khi mở phiên Concierge mới (tắt theo mặc định; ADORA không bao giờ gửi email, mật khẩu hay dữ liệu thanh toán sang nhà cung cấp AI).
          </span>
        </label>

        <div className="v2a-banner v2a-banner--warn flex items-start gap-2.5 text-xs">
          <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <div>
            <strong>Chính sách lưu giữ & xoá tài khoản:</strong> Bạn có thể tự xoá lịch sử hội thoại AI (lưu tối đa 30 ngày) và xoá hoặc lưu trữ hành trình bất cứ lúc nào. Do yêu cầu bảo toàn toàn vẹn kế toán và snapshot bất biến đối với Đơn dịch vụ & Hồ sơ Travel Dossier đã phát hành, tính năng tự xoá vĩnh viễn toàn bộ tài khoản chưa được mở tự động trong phiên bản này.
          </div>
        </div>
      </section>
    </div>
  );
}

export default function AccountSecurityPage() {
  return (
    <AccountShell
      section="security"
      title="Bảo mật & Phiên đăng nhập"
      subtitle="Đổi mật khẩu, kiểm tra trạng thái xác minh email, quản lý các phiên hoạt động thực tế và kiểm soát quyền riêng tư AI."
    >
      {(customer, refreshMember) => (
        <SecurityContent customer={customer} refreshMember={refreshMember} />
      )}
    </AccountShell>
  );
}
