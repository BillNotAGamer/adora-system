"use client";

import { CheckCircle2, RefreshCw, Save, ShieldCheck, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { AccountShell } from "@/components/account/account-shell";
import {
  TRAVEL_INTEREST_OPTIONS,
  broadcastCustomerAuthChange,
  formatViDateTime,
  type AccountProfileDto,
  type CustomerSessionUser,
} from "@/lib/account-client";

function ProfileContent({
  customer,
  refreshMember,
}: Readonly<{ customer: CustomerSessionUser; refreshMember: () => Promise<void> }>) {
  const [profile, setProfile] = useState<AccountProfileDto | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState<"vi" | "en">("vi");
  const [preferredPace, setPreferredPace] = useState<"" | "slow" | "balanced" | "active">("");
  const [budgetTier, setBudgetTier] = useState<"" | "low" | "balanced" | "comfortable">("");
  const [interests, setInterests] = useState<string[]>([]);
  const [avoidFlight, setAvoidFlight] = useState(false);
  const [optInDefaults, setOptInDefaults] = useState(false);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [resendBusy, setResendBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const applyProfile = (data: AccountProfileDto) => {
    setProfile(data);
    setDisplayName(data.display_name);
    setPreferredLanguage(data.preferred_language);
    setPreferredPace(data.travel_preferences.preferred_pace ?? "");
    setBudgetTier(data.travel_preferences.budget_tier ?? "");
    setInterests(data.travel_preferences.interests ?? []);
    setAvoidFlight(Boolean(data.travel_preferences.avoid_flight));
    setOptInDefaults(Boolean(data.travel_preferences.opt_in_concierge_defaults));
  };

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      setLoading(true);
      void fetch("/api/customer/account?section=profile", {
        cache: "no-store",
        headers: { "X-Adora-Expected-Customer": customer.id },
      })
        .then(async (resp) => {
          if (!active) return;
          if (!resp.ok) throw new Error("Không thể tải hồ sơ thành viên.");
          applyProfile((await resp.json()) as AccountProfileDto);
        })
        .catch((err: unknown) => {
          if (active) setErrorMsg(err instanceof Error ? err.message : "Đã có lỗi xảy ra.");
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 0);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [customer.id]);

  const toggleInterest = (id: string) => {
    setInterests((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : prev.length < 6 ? [...prev, id] : prev,
    );
  };

  const handleSave = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const resp = await fetch("/api/customer/account?section=profile", {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          "X-Adora-Expected-Customer": customer.id,
        },
        body: JSON.stringify({
          display_name: displayName.trim(),
          preferred_language: preferredLanguage,
          travel_preferences: {
            preferred_pace: preferredPace || null,
            budget_tier: budgetTier || null,
            interests,
            avoid_flight: avoidFlight,
            opt_in_concierge_defaults: optInDefaults,
          },
        }),
      });
      if (!resp.ok) throw new Error("Không thể lưu thay đổi hồ sơ. Kiểm tra lại thông tin đã nhập.");
      applyProfile((await resp.json()) as AccountProfileDto);
      broadcastCustomerAuthChange();
      await refreshMember();
      setStatusMsg("Đã lưu hồ sơ thành viên và sở thích du lịch cá nhân.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Lưu hồ sơ thất bại.");
    } finally {
      setSaving(false);
    }
  };

  const handleClearPreferences = async () => {
    setSaving(true);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const resp = await fetch("/api/customer/account?section=profile", {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          "X-Adora-Expected-Customer": customer.id,
        },
        body: JSON.stringify({ clear_travel_preferences: true }),
      });
      if (!resp.ok) throw new Error("Không thể xoá sở thích du lịch.");
      applyProfile((await resp.json()) as AccountProfileDto);
      setStatusMsg("Đã xoá toàn bộ sở thích du lịch tuỳ chọn khỏi hồ sơ.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Thao tác thất bại.");
    } finally {
      setSaving(false);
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
      setErrorMsg("Không thể gửi lại email xác minh lúc này.");
    } finally {
      setResendBusy(false);
    }
  };

  if (loading || !profile) {
    return (
      <section className="v2a-surface" aria-busy="true">
        <p className="text-sm text-[var(--v2a-ink-muted)]">Đang tải hồ sơ cá nhân…</p>
      </section>
    );
  }

  return (
    <form onSubmit={handleSave} className="grid gap-6" data-v2a-profile-form>
      {statusMsg ? (
        <div className="v2a-banner v2a-banner--success flex items-start gap-2.5" role="status" data-v2a-profile-status>
          <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>{statusMsg}</span>
        </div>
      ) : null}
      {errorMsg ? (
        <div className="v2a-banner v2a-banner--error" role="alert">
          {errorMsg}
        </div>
      ) : null}

      <section className="v2a-surface v2a-surface--white grid gap-5">
        <div>
          <p className="v2a-eyebrow">Thông tin cơ bản</p>
          <h2 className="v2a-serif mt-1 text-2xl">Danh tính thành viên</h2>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="v2a-field">
            <label htmlFor="prof-name" className="v2a-label">
              Tên hiển thị
            </label>
            <input
              id="prof-name"
              type="text"
              required
              maxLength={120}
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              className="v2a-input"
              data-v2a-profile-name
            />
          </div>

          <div className="v2a-field">
            <label htmlFor="prof-lang" className="v2a-label">
              Ngôn ngữ ưu tiên
            </label>
            <select
              id="prof-lang"
              value={preferredLanguage}
              onChange={(e) => setPreferredLanguage(e.target.value === "en" ? "en" : "vi")}
              className="v2a-select"
              data-v2a-profile-language
            >
              <option value="vi">Tiếng Việt</option>
              <option value="en">English</option>
            </select>
          </div>
        </div>

        <div className="v2a-field">
          <label htmlFor="prof-email" className="v2a-label">
            Địa chỉ email (chỉ đọc)
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <input
              id="prof-email"
              type="email"
              readOnly
              value={profile.email}
              className="v2a-input flex-1 min-w-0"
            />
            {profile.email_verified ? (
              <span className="v2a-pill v2a-pill--verified">
                <ShieldCheck className="size-3.5" aria-hidden="true" />
                Đã xác minh
              </span>
            ) : (
              <button
                type="button"
                disabled={resendBusy}
                onClick={() => void handleResendVerification()}
                className="v2a-btn-outline v2a-btn-sm"
                data-v2a-profile-resend
              >
                <RefreshCw className="size-3.5" aria-hidden="true" />
                {resendBusy ? "Đang gửi…" : "Gửi liên kết xác minh"}
              </button>
            )}
          </div>
          <p className="text-xs text-[var(--v2a-ink-muted)]">
            Tham gia từ {formatViDateTime(profile.created_at)} · Quyền tài khoản:{" "}
            {profile.roles.join(", ")}.
          </p>
        </div>
      </section>

      <section className="v2a-surface v2a-surface--white grid gap-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="v2a-eyebrow">Sở thích du lịch tuỳ chọn</p>
            <h2 className="v2a-serif mt-1 text-2xl">Nhịp đi & Gu trải nghiệm</h2>
            <p className="mt-1 text-xs leading-5 text-[var(--v2a-ink-muted)]">
              Hoàn toàn tuỳ chọn. Hồ sơ cá nhân và sở thích không bao giờ được tự động gửi ra dịch vụ AI bên ngoài nếu bạn chưa chủ động đồng ý.
            </p>
          </div>
          <button
            type="button"
            disabled={saving}
            onClick={() => void handleClearPreferences()}
            className="v2a-btn-outline v2a-btn-sm"
            data-v2a-clear-prefs-btn
          >
            <Trash2 className="size-3.5" aria-hidden="true" />
            Xoá sở thích đã lưu
          </button>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="v2a-field">
            <label htmlFor="prof-pace" className="v2a-label">
              Nhịp hành trình ưa thích
            </label>
            <select
              id="prof-pace"
              value={preferredPace}
              onChange={(e) =>
                setPreferredPace(e.target.value as "" | "slow" | "balanced" | "active")
              }
              className="v2a-select"
              data-v2a-profile-pace
            >
              <option value="">Không cố định</option>
              <option value="slow">Thong thả, nhiều khoảng nghỉ</option>
              <option value="balanced">Cân bằng</option>
              <option value="active">Năng động, nhiều điểm dừng</option>
            </select>
          </div>

          <div className="v2a-field">
            <label htmlFor="prof-budget" className="v2a-label">
              Mức ngân sách tham chiếu
            </label>
            <select
              id="prof-budget"
              value={budgetTier}
              onChange={(e) =>
                setBudgetTier(e.target.value as "" | "low" | "balanced" | "comfortable")
              }
              className="v2a-select"
              data-v2a-profile-budget
            >
              <option value="">Không cố định</option>
              <option value="low">Tối giản / tiết kiệm</option>
              <option value="balanced">Cân bằng</option>
              <option value="comfortable">Thoải mái / chọn lọc</option>
            </select>
          </div>
        </div>

        <div className="grid gap-2">
          <span className="v2a-label">Chủ đề yêu thích (chọn tối đa 6)</span>
          <div className="flex flex-wrap gap-2">
            {TRAVEL_INTEREST_OPTIONS.map((opt) => {
              const active = interests.includes(opt.id);
              return (
                <button
                  key={opt.id}
                  type="button"
                  className="v2a-chip-btn"
                  data-active={active}
                  data-v2a-interest={opt.id}
                  onClick={() => toggleInterest(opt.id)}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid gap-3 border-t border-[var(--v2a-hairline)] pt-4">
          <label className="flex items-start gap-2.5 text-sm text-[var(--v2a-ink)]">
            <input
              type="checkbox"
              checked={avoidFlight}
              onChange={(e) => setAvoidFlight(e.target.checked)}
              className="mt-1 size-4 accent-[var(--v2a-forest)]"
            />
            <span>Ưu tiên đường bộ, hạn chế di chuyển bằng máy bay khi có lựa chọn phù hợp.</span>
          </label>

          <label className="flex items-start gap-2.5 text-sm text-[var(--v2a-ink)]">
            <input
              type="checkbox"
              checked={optInDefaults}
              onChange={(e) => setOptInDefaults(e.target.checked)}
              className="mt-1 size-4 accent-[var(--v2a-forest)]"
            />
            <span>
              Cho phép gợi ý dùng sở thích trên làm điểm khởi đầu khi tôi mở phiên lập kế hoạch mới (chỉ áp dụng cục bộ, không tự động truyền tên hay email sang AI).
            </span>
          </label>
        </div>

        <div className="flex flex-wrap justify-end gap-3 pt-2">
          <button
            type="submit"
            disabled={saving || !displayName.trim()}
            className="v2a-btn-primary"
            data-v2a-profile-save
          >
            <Save className="size-4" aria-hidden="true" />
            {saving ? "Đang lưu…" : "Lưu thay đổi hồ sơ"}
          </button>
        </div>
      </section>
    </form>
  );
}

export default function AccountProfilePage() {
  return (
    <AccountShell
      section="profile"
      title="Hồ sơ & Sở thích"
      subtitle="Quản lý tên hiển thị, ngôn ngữ ưu tiên và sở thích du lịch tuỳ chọn với quyền riêng tư rõ ràng."
    >
      {(customer, refreshMember) => (
        <ProfileContent customer={customer} refreshMember={refreshMember} />
      )}
    </AccountShell>
  );
}
