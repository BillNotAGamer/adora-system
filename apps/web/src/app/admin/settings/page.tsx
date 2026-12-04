"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import { adminFetch, formatAdminDate, hasPermission } from "@/lib/admin-client";

interface SettingRow {
  setting_key: string;
  category: string;
  editable: boolean;
  value_json: Record<string, unknown>;
  description: string;
  updated_at: string;
}

function SettingsWorkspace() {
  const { staff } = useAdminContext();
  const canManage = hasPermission(staff, "settings.manage");
  const [items, setItems] = useState<SettingRow[]>([]);
  const [bannerMsg, setBannerMsg] = useState("");
  const [bannerEnabled, setBannerEnabled] = useState(false);
  const [reason, setReason] = useState("Điều chỉnh cấu hình vận hành được phép từ Operations Studio");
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
      setNotice(`Đã cập nhật cài đặt ${key} và ghi nhận Audit Log.`);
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
              Lý do thay đổi cài đặt (lưu kèm vào Audit Log)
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

          return (
            <div key={item.setting_key} className="ops-card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div className="ops-card-header" style={{ marginBottom: 0 }}>
                <span className="ops-mono" style={{ fontWeight: 700 }}>
                  {item.setting_key}
                </span>
                <StatusBadge
                  status={item.editable ? "active" : "restricted"}
                  label={item.editable ? "Cho phép chỉnh sửa" : `Khoá (${item.category})`}
                />
              </div>
              <p style={{ margin: 0, fontSize: 13.5, color: "#4c5a55" }}>{item.description}</p>
              <pre className="ops-pre">{JSON.stringify(item.value_json, null, 2)}</pre>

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
                    {killActive ? "Tắt AI Kill-Switch" : "Bật AI Kill-Switch (Ép chế độ cục bộ)"}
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
      title="Cài đặt hệ thống & Ranh giới bảo mật"
      subtitle="Chỉ những thiết lập vận hành an toàn trong danh sách cho phép mới có thể điều chỉnh. Cấu hình thanh toán thật, SMTP và bí mật triển khai luôn bị khoá cứng."
      requiredPermissions={["settings.read"]}
    >
      <SettingsWorkspace />
    </AdminShell>
  );
}
