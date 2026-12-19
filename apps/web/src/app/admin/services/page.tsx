"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge } from "@/components/admin/admin-shell";
import {
  ACTION_LABELS,
  ADMIN_PAGE_TITLES,
  adminFetch,
  formatAdminDate,
  formatVnd,
} from "@/lib/admin-client";

interface ServiceCatalogPayload {
  canonical_active_service: {
    sku: string;
    amount_vnd: number;
    currency: string;
    mode: string;
    protected_fee_note: string;
  };
  items: Array<{
    id: string;
    sku: string;
    version_no: number;
    name: string;
    description: string;
    amount_vnd: number;
    exclusions: string;
    available: boolean;
    demo_only: boolean;
    status: string;
    updated_at: string;
  }>;
}

export default function AdminServicesPage() {
  const [data, setData] = useState<ServiceCatalogPayload | null>(null);
  const [sku, setSku] = useState("");
  const [name, setName] = useState("Hồ sơ kế hoạch hành trình ADORA (Phiên bản mô tả mới)");
  const [description, setDescription] = useState(
    "Biên soạn hồ sơ lịch trình cá nhân hóa có dẫn nguồn địa lý, khung di chuyển mô phỏng và xuất bản hồ sơ hành trình PDF.",
  );
  const [amount, setAmount] = useState<number | "">("");
  const [exclusions, setExclusions] = useState(
    "Không bao gồm vé máy bay thật, đặt phòng khách sạn hay dịch vụ của bên thứ ba (dịch vụ mô phỏng).",
  );
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<ServiceCatalogPayload>("services");
      setData(res);
      // Prefill the form from the active service without overwriting what the operator typed.
      setSku((current) => current || res.canonical_active_service.sku);
      setAmount((current) => (current === "" ? res.canonical_active_service.amount_vnd : current));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh mục dịch vụ.");
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await adminFetch("services", {
        method: "POST",
        body: {
          sku: sku.trim(),
          name: name.trim(),
          description: description.trim(),
          amount_vnd: Number(amount),
          exclusions: exclusions.trim(),
          available: true,
        },
      });
      setNotice("Đã tạo bản nháp phiên bản dịch vụ.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo phiên bản dịch vụ.");
    } finally {
      setBusy(false);
    }
  };

  const transition = async (id: string, action: string) => {
    setError(null);
    try {
      await adminFetch(`services/${id}/transition`, {
        method: "POST",
        body: { action, review_notes: `${ACTION_LABELS[action]} dịch vụ` },
      });
      setNotice(`Đã ${ACTION_LABELS[action]?.toLowerCase()} phiên bản dịch vụ.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể chuyển trạng thái dịch vụ.");
    }
  };

  return (
    <AdminShell
      title={ADMIN_PAGE_TITLES["/admin/services"]}
      subtitle="Mô tả và phạm vi dịch vụ mô phỏng theo phiên bản. Phí đang áp dụng chỉ đổi khi chủ sở hữu phê duyệt."
      requiredPermissions={["services.manage"]}
    >
      {data && (
        <div className="ops-banner" data-tone="info">
          <span>
            <strong>Dịch vụ đang áp dụng:</strong>{" "}
            <span className="ops-mono">{data.canonical_active_service.sku}</span> ·{" "}
            <strong>{formatVnd(data.canonical_active_service.amount_vnd)}</strong> (thanh toán mô phỏng). Đổi phí cần chủ
            sở hữu phê duyệt riêng.
          </span>
        </div>
      )}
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

      <form onSubmit={handleCreate} className="ops-card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h2 className="ops-card-title">Tạo phiên bản dịch vụ mô phỏng</h2>
        <div className="ops-grid-3">
          <div className="ops-field">
            <label className="ops-label" htmlFor="sv-sku">Mã SKU</label>
            <input id="sv-sku" className="ops-input" required value={sku} onChange={(e) => setSku(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="sv-name">Tên dịch vụ</label>
            <input id="sv-name" className="ops-input" required value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="ops-field">
            <label className="ops-label" htmlFor="sv-amt">Mức phí mô phỏng (VND)</label>
            <input id="sv-amt" type="number" min={1000} required className="ops-input" value={amount} onChange={(e) => setAmount(e.target.value === "" ? "" : Number(e.target.value))} />
          </div>
        </div>
        <div className="ops-field">
          <label className="ops-label" htmlFor="sv-desc">Mô tả phạm vi bao gồm</label>
          <textarea id="sv-desc" className="ops-textarea" rows={2} required value={description} onChange={(e) => setDescription(e.target.value)} />
        </div>
        <div className="ops-field">
          <label className="ops-label" htmlFor="sv-exc">Điều khoản loại trừ (bắt buộc minh bạch)</label>
          <textarea id="sv-exc" className="ops-textarea" rows={2} required value={exclusions} onChange={(e) => setExclusions(e.target.value)} />
        </div>
        <div>
          <button type="submit" disabled={busy} className="ops-btn ops-btn-primary">
            {busy ? "Đang lưu…" : "Tạo bản nháp phiên bản dịch vụ"}
          </button>
        </div>
      </form>

      <div className="ops-card">
        <div className="ops-table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th>SKU &amp; Phiên bản</th>
                <th>Tên &amp; Loại trừ</th>
                <th>Phí mô phỏng</th>
                <th>Trạng thái</th>
                <th>Cập nhật</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {!data || data.items.length === 0 ? (
                <tr>
                  <td colSpan={6}>Chưa có phiên bản dịch vụ bổ sung.</td>
                </tr>
              ) : (
                data.items.map((item) => (
                  <tr key={item.id}>
                    <td className="ops-mono">
                      {item.sku} · v{item.version_no}
                    </td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{item.name}</div>
                      <div className="ops-kpi-meta">{item.exclusions}</div>
                    </td>
                    <td>{formatVnd(item.amount_vnd)}</td>
                    <td>
                      <StatusBadge status={item.status} />
                    </td>
                    <td>{formatAdminDate(item.updated_at)}</td>
                    <td>
                      <div className="ops-actions-row">
                        {item.status === "draft" && (
                          <button type="button" className="ops-btn ops-btn-secondary ops-btn-sm" onClick={() => void transition(item.id, "submit")}>
                            Gửi duyệt
                          </button>
                        )}
                        {item.status === "in_review" && (
                          <button type="button" className="ops-btn ops-btn-primary ops-btn-sm" onClick={() => void transition(item.id, "approve")}>
                            Phê duyệt
                          </button>
                        )}
                        {item.status === "approved" && (
                          <button type="button" className="ops-btn ops-btn-primary ops-btn-sm" onClick={() => void transition(item.id, "publish")}>
                            Xuất bản
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </AdminShell>
  );
}
