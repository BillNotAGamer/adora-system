"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AdminModal,
  AdminShell,
  StatusBadge,
  useAdminContext,
} from "@/components/admin/admin-shell";
import { CopyId } from "@/components/admin/copy-id";
import { PAYMENT_STATE_VI } from "@/lib/payment-view";
import {
  ADMIN_PAGE_TITLES,
  STATUS_LABELS,
  adminFetch,
  formatAdminDate,
  formatVnd,
  hasPermission,
} from "@/lib/admin-client";

interface OrderRow {
  id: string;
  customer_email: string | null;
  journey_id: string;
  journey_revision: number;
  service_sku: string;
  amount_vnd: number;
  payment_mode?: "simulated" | "sepay_demo" | "sepay_commercial";
  charge_amount?: number | null;
  received_amount?: number | null;
  payment_state?: keyof typeof PAYMENT_STATE_VI;
  transferred_amount?: number;
  refunded_amount?: number;
  payment_expires_at?: string | null;
  payment_reference?: string | null;
  status: string;
  has_travel_dossier: boolean;
  dossier_sha256: string | null;
  created_at: string;
}

function OrdersWorkspace() {
  const { staff } = useAdminContext();
  const canManage = hasPermission(staff, "orders.manage");
  const [items, setItems] = useState<OrderRow[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [cancelTarget, setCancelTarget] = useState<OrderRow | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await adminFetch<{ items: OrderRow[] }>("orders", {
        query: { status: statusFilter !== "all" ? statusFilter : undefined },
      });
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải danh sách đơn dịch vụ.");
    }
  }, [statusFilter]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const handleCancel = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cancelTarget) return;
    setBusy(true);
    setError(null);
    try {
      await adminFetch(`orders/${cancelTarget.id}/cancel`, {
        method: "POST",
        body: { reason: reason.trim() },
      });
      setFeedback(`Đã hủy đơn chờ thanh toán ${cancelTarget.id} và ghi vào nhật ký kiểm toán.`);
      setCancelTarget(null);
      setReason("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể hủy đơn.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="ops-banner" data-tone="warn">
        <span>Đơn VietQR thu phí dịch vụ ADORA bằng tiền thật. Đơn mô phỏng là đơn cũ, không thu tiền.</span>
      </div>
      {error && (
        <div className="ops-banner" data-tone="danger" role="alert">
          <span>{error}</span>
        </div>
      )}
      {feedback && (
        <div className="ops-banner" data-tone="success">
          <span>{feedback}</span>
        </div>
      )}

      <div className="ops-card">
        <div className="ops-card-header">
          <div className="ops-actions-row">
            <select
              className="ops-select"
              style={{ width: 210 }}
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="all">Tất cả trạng thái</option>
              {["paid_demo", "paid", "manual_review", "pending_payment", "expired", "cancelled"].map((value) => (
                <option key={value} value={value}>
                  {STATUS_LABELS[value]}
                </option>
              ))}
            </select>
            <button type="button" className="ops-btn ops-btn-secondary" onClick={() => void load()}>
              Làm mới
            </button>
          </div>
          <span className="ops-kpi-meta">Hiển thị {items.length} đơn</span>
        </div>

        <div className="ops-table-wrap">
          <table className="ops-table">
            <thead>
              <tr>
                <th>Mã đơn &amp; SKU</th>
                <th>Khách hàng</th>
                <th>Giá trị (VND)</th>
                <th>Trạng thái</th>
                <th>Hồ sơ PDF</th>
                <th>Ngày tạo</th>
                <th>Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr>
                  <td colSpan={7}>Chưa có đơn hàng phù hợp bộ lọc.</td>
                </tr>
              ) : (
                items.map((o) => (
                  <tr key={o.id}>
                    <td>
                      <CopyId value={o.id} />
                      <div className="ops-kpi-meta">
                        {o.service_sku} · r{o.journey_revision}
                      </div>
                    </td>
                    <td className="ops-mono">{o.customer_email || "—"}</td>
                    <td style={{ fontWeight: 600 }}>
                      {formatVnd(o.charge_amount ?? o.amount_vnd)}
                      {o.payment_mode && o.payment_mode !== "simulated" && <div className="ops-kpi-meta">
                        Ngân hàng báo đã nhận {formatVnd(o.transferred_amount ?? 0)}
                        <br />Ghi nhận cho đơn {formatVnd(o.received_amount)}
                        {o.refunded_amount ? <><br />Đã hoàn {formatVnd(o.refunded_amount)}</> : null}
                      </div>}
                    </td>
                    <td>
                      <StatusBadge status={o.status} label={
                        o.payment_state && o.payment_state !== "simulated" ? PAYMENT_STATE_VI[o.payment_state] : undefined
                      } />
                      {o.payment_reference ? <div><CopyId value={o.payment_reference} /></div> : null}
                    </td>
                    <td>
                      <StatusBadge
                        status={o.has_travel_dossier ? "active" : "neutral"}
                        label={o.has_travel_dossier ? "Đã xuất PDF" : "Chưa xuất"}
                      />
                    </td>
                    <td>{formatAdminDate(o.created_at)}</td>
                    <td>
                      {canManage && o.status === "pending_payment" && (!o.payment_mode || o.payment_mode === "simulated") ? (
                        <button
                          type="button"
                          className="ops-btn ops-btn-danger ops-btn-sm"
                          onClick={() => {
                            setCancelTarget(o);
                            setReason("");
                          }}
                        >
                          Hủy đơn chờ
                        </button>
                      ) : (
                        <span className="ops-kpi-meta">{o.status === "pending_payment" ? "—" : "Đã khóa"}</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <AdminModal open={cancelTarget !== null} title="Hủy đơn đang chờ thanh toán" onClose={() => setCancelTarget(null)}>
        {cancelTarget && (
          <form onSubmit={handleCancel} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <p style={{ margin: 0, fontSize: 13.5 }}>
              Mã đơn: <span className="ops-mono">{cancelTarget.id}</span> ({formatVnd(cancelTarget.amount_vnd)}).
              Chỉ hủy được đơn đang chờ thanh toán. Lý do được lưu vào nhật ký kiểm toán.
            </p>
            <div className="ops-field">
              <label className="ops-label" htmlFor="ord-cancel-reason">Lý do hủy đơn (bắt buộc)</label>
              <textarea id="ord-cancel-reason" className="ops-textarea" rows={3} required minLength={4} value={reason} onChange={(e) => setReason(e.target.value)} />
            </div>
            <div className="ops-actions-row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="ops-btn ops-btn-secondary" onClick={() => setCancelTarget(null)}>Đóng</button>
              <button type="submit" disabled={busy || reason.trim().length < 4} className="ops-btn ops-btn-danger">
                {busy ? "Đang hủy…" : "Xác nhận hủy đơn"}
              </button>
            </div>
          </form>
        )}
      </AdminModal>
    </>
  );
}

export default function AdminOrdersPage() {
  return (
    <AdminShell
      title={ADMIN_PAGE_TITLES["/admin/orders"]}
      subtitle="Đơn dịch vụ ADORA và các đơn mô phỏng cũ. Giá trị đã ghi nhận không chỉnh sửa được."
      requiredPermissions={["orders.read"]}
    >
      <OrdersWorkspace />
    </AdminShell>
  );
}
