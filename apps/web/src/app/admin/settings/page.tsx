"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import {
  ADMIN_PAGE_TITLES,
  SETTING_CATEGORY_LABELS,
  SETTING_LABELS,
  adminFetch,
  formatAdminDate,
  formatVnd,
  hasPermission,
} from "@/lib/admin-client";

interface SettingRow {
  setting_key: string;
  category: string;
  editable: boolean;
  value_json: Record<string, unknown>;
  description: string;
  updated_at: string;
}

/** Plain-language reading of a stored value; returns null for settings without a known shape. */
function settingSummary(key: string, value: Record<string, unknown>): string | null {
  switch (key) {
    case "operations.maintenance_banner":
      return value.enabled ? `Đang hiển thị: ${String(value.message_vi ?? "")}` : "Đang tắt";
    case "cms.require_distinct_reviewer":
      return value.enabled ? "Đang bắt buộc" : "Không bắt buộc";
    case "ai.runtime_kill_switch":
      return value.force_fallback_only ? "Đang bật: AI bên ngoài đã bị ngắt" : "Đang tắt";
    case "email.delivery_boundary":
      return value.mode === "local_sink"
        ? "Email lưu nội bộ, chưa gửi đến hộp thư thật"
        : "Email gửi trực tuyến";
    case "commerce.demo_boundary":
      return [
        value.demo_only ? "Chỉ mô phỏng" : "Không giới hạn mô phỏng",
        value.real_payment_gateway_enabled ? "cổng thanh toán thật đang bật" : "chưa bật cổng thanh toán thật",
        typeof value.canonical_fee_vnd === "number" ? `phí chuẩn ${formatVnd(value.canonical_fee_vnd)}` : null,
      ]
        .filter(Boolean)
        .join(" · ");
    case "privacy.external_ai_allowlist":
      return [
        value.raw_source_redistribution_blocked ? "Chặn phân phối dữ liệu thô" : "Chưa chặn dữ liệu thô",
        value.pii_redaction_enforced ? "ẩn thông tin cá nhân" : "chưa ẩn thông tin cá nhân",
      ].join(" · ");
    default:
      return null;
  }
}

function SettingsWorkspace() {
  const { staff } = useAdminContext();
  const canManage = hasPermission(staff, "settings.manage");
  const [items, setItems] = useState<SettingRow[]>([]);
  const [bannerMsg, setBannerMsg] = useState("");
  const [bannerEnabled, setBannerEnabled] = useState(false);
  const [reason, setReason] = useState("Điều chỉnh cấu hình vận hành từ trang quản trị");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<{ items: SettingRow[] }>("settings");
      setItems(res.items);
      const banner = res.items.find((i) => i.setting_key === "operations.maintenance_banner");
      if (banner) {
        setBannerEnabled(Boolean(banner.value_json.enabled));
        setBannerMsg(String(banner.value_json.message_vi ?? ""));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh mục cài đặt hệ thống.");
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const updateSetting = async (key: string, valueJson: Record<string, unknown>) => {
    setBusyKey(key);
    setError(null);
    setNotice(null);
    try {
      await adminFetch(`settings/${key}`, {
        method: "PATCH",
        body: { value_json: valueJson, reason: reason.trim() || "Cập nhật cài đặt an toàn" },
      });
      setNotice(`Đã cập nhật cài đặt “${SETTING_LABELS[key]?.name ?? key}” và ghi vào nhật ký kiểm toán.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể cập nhật cài đặt.");
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <>
      {error && (
        <div className="ops-banner" data-tone="danger" role="alert">
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div className="ops-banner" data-tone="success">
          <span>{notice}</span>
        </div>
      )}

      {canManage && (
        <div className="ops-card">
          <div className="ops-field" style={{ maxWidth: 560 }}>
            <label className="ops-label" htmlFor="set-reason">
              Lý do thay đổi (lưu vào nhật ký kiểm toán)
            </label>
            <input
              id="set-reason"
              className="ops-input"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </div>
        </div>
      )}

      <div className="ops-grid-2">
        {items.map((item) => {
          const isKillSwitch = item.setting_key === "ai.runtime_kill_switch";
          const isBanner = item.setting_key === "operations.maintenance_banner";
          const killActive = Boolean(item.value_json.force_fallback_only);
          const summary = settingSummary(item.setting_key, item.value_json);

          return (
            <div key={item.setting_key} className="ops-card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div className="ops-card-header" style={{ marginBottom: 0 }}>
                <span style={{ fontWeight: 700 }} title={item.setting_key}>
                  {SETTING_LABELS[item.setting_key]?.name ?? item.setting_key}
                </span>
                <StatusBadge
                  status={item.editable ? "active" : "restricted"}
                  label={item.editable ? "Chỉnh được" : `Khóa · ${SETTING_CATEGORY_LABELS[item.category] ?? "Hệ thống"}`}
                />
              </div>
              <p style={{ margin: 0, fontSize: 13.5, color: "#4c5a55" }}>
                {SETTING_LABELS[item.setting_key]?.description ?? item.description}
              </p>
              {summary ? (
                <div style={{ fontSize: 13.5, fontWeight: 600 }}>{summary}</div>
              ) : (
                <pre className="ops-pre">{JSON.stringify(item.value_json, null, 2)}</pre>
              )}

              {canManage && isKillSwitch && (
                <div className="ops-actions-row">
                  <button
                    type="button"
                    disabled={busyKey === item.setting_key}
                    className={killActive ? "ops-btn ops-btn-secondary ops-btn-sm" : "ops-btn ops-btn-danger ops-btn-sm"}
                    onClick={() =>
                      void updateSetting(item.setting_key, { force_fallback_only: !killActive })
                    }
                  >
                    {killActive ? "Mở lại AI" : "Tắt AI khẩn cấp"}
                  </button>
                </div>
              )}

              {canManage && isBanner && (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
                    <input
                      type="checkbox"
                      checked={bannerEnabled}
                      onChange={(e) => setBannerEnabled(e.target.checked)}
                    />
                    <span>Hiển thị thông báo vận hành nội bộ</span>
                  </label>
                  <input
                    type="text"
                    className="ops-input"
                    placeholder="Nội dung thông báo…"
                    value={bannerMsg}
                    onChange={(e) => setBannerMsg(e.target.value)}
                  />
                  <div>
                    <button
                      type="button"
                      disabled={busyKey === item.setting_key}
                      className="ops-btn ops-btn-primary ops-btn-sm"
                      onClick={() =>
                        void updateSetting(item.setting_key, {
                          enabled: bannerEnabled,
                          message_vi: bannerMsg.trim(),
                        })
                      }
                    >
                      Lưu thông báo vận hành
                    </button>
                  </div>
                </div>
              )}

              <div className="ops-kpi-meta">Cập nhật lần cuối: {formatAdminDate(item.updated_at)}</div>
            </div>
          );
        })}
      </div>
    </>
  );
}

export default function AdminSettingsPage() {
  return (
    <AdminShell
      title={ADMIN_PAGE_TITLES["/admin/settings"]}
      subtitle="Chỉ chỉnh được các thiết lập vận hành an toàn. Thanh toán thật, máy chủ thư và khóa bí mật luôn bị khóa."
      requiredPermissions={["settings.read"]}
    >
      <SettingsWorkspace />
    </AdminShell>
  );
}
