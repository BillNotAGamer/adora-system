"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge } from "@/components/admin/admin-shell";
import { SepayLedger } from "@/components/admin/sepay-ledger";
import {
  ADMIN_PAGE_TITLES,
  OUTCOME_LABELS,
  adminFetch,
  formatAdminDate,
  formatVnd,
} from "@/lib/admin-client";

interface PaymentsPayload {
  reconciliation: {
    orders_checked: number;
    paid_demo_orders: number;
    succeeded_demo_attempts: number;
    anomalies_count: number;
    balanced: boolean;
  };
  attempts: Array<{
    id: string;
    order_id: string;
    order_status: string | null;
    mode: string;
    amount_vnd: number;
    outcome: string;
    status: string;
    created_at: string;
  }>;
  events: Array<{
    id: string;
    order_id: string;
    status: string;
    fingerprint: string;
    created_at: string;
  }>;
}

export default function AdminPaymentsPage() {
  const [data, setData] = useState<PaymentsPayload | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<PaymentsPayload>("payments");
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải lịch sử thanh toán mô phỏng.");
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  return (
    <AdminShell
      title={ADMIN_PAGE_TITLES["/admin/payments"]}
      subtitle="Đối soát phí dịch vụ nhận qua VietQR và SePay. Lịch sử thanh toán mô phỏng chỉ để tra cứu."
      requiredPermissions={["payments.read"]}
    >
      <SepayLedger />
      {error && (
        <div className="ops-banner" data-tone="danger">
          <span>{error}</span>
        </div>
      )}
      {data && (
        <>
          <div className="ops-banner" data-tone={data.reconciliation.balanced ? "success" : "danger"}>
            <span>
              <strong>Chỉ tính đơn mô phỏng, không có tiền thật:</strong>{" "}
              {data.reconciliation.balanced
                ? `${data.reconciliation.orders_checked} đơn mô phỏng không có sai lệch`
                : `${data.reconciliation.anomalies_count} sai lệch cần kiểm tra`}
              . Kết quả này không nói gì về giao dịch VietQR ở trên.
            </span>
          </div>

          <div className="ops-grid-4">
            <div className="ops-card">
              <div className="ops-kpi-label">Đơn mô phỏng đã kiểm tra</div>
              <div className="ops-kpi-value">{data.reconciliation.orders_checked}</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Đơn mô phỏng hoàn tất</div>
              <div className="ops-kpi-value">{data.reconciliation.paid_demo_orders}</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Phiên mô phỏng thành công</div>
              <div className="ops-kpi-value">{data.reconciliation.succeeded_demo_attempts}</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Sai lệch sổ mô phỏng</div>
              <div className="ops-kpi-value">{data.reconciliation.anomalies_count}</div>
            </div>
          </div>

          <div className="ops-card">
            <h2 className="ops-card-title" style={{ marginBottom: 12 }}>
              Phiên thanh toán mô phỏng ({data.attempts.length})
            </h2>
            <div className="ops-table-wrap">
              <table className="ops-table">
                <thead>
                  <tr>
                    <th>Mã phiên / Đơn</th>
                    <th>Giá trị</th>
                    <th>Kết quả mô phỏng</th>
                    <th>Trạng thái phiên</th>
                    <th>Thời điểm</th>
                  </tr>
                </thead>
                <tbody>
                  {data.attempts.length === 0 ? (
                    <tr>
                      <td colSpan={5}>Chưa có giao dịch mô phỏng nào.</td>
                    </tr>
                  ) : (
                    data.attempts.map((a) => (
                      <tr key={a.id}>
                        <td className="ops-mono">
                          {a.id.slice(0, 10)}… → {a.order_id.slice(0, 10)}…
                        </td>
                        <td style={{ fontWeight: 600 }}>{formatVnd(a.amount_vnd)}</td>
                        <td>{OUTCOME_LABELS[a.outcome] ?? "Khác"}</td>
                        <td>
                          <StatusBadge status={a.status} />
                        </td>
                        <td>{formatAdminDate(a.created_at)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="ops-card">
            <h2 className="ops-card-title" style={{ marginBottom: 12 }}>
              Sự kiện thanh toán ({data.events.length})
            </h2>
            <div className="ops-table-wrap">
              <table className="ops-table">
                <thead>
                  <tr>
                    <th>Đơn hàng</th>
                    <th>Trạng thái sự kiện</th>
                    <th>Mã SHA-256</th>
                    <th>Thời điểm</th>
                  </tr>
                </thead>
                <tbody>
                  {data.events.length === 0 ? (
                    <tr>
                      <td colSpan={4}>Chưa có sự kiện thanh toán nào.</td>
                    </tr>
                  ) : (
                    data.events.map((ev) => (
                      <tr key={ev.id}>
                        <td className="ops-mono">{ev.order_id.slice(0, 12)}…</td>
                        <td>
                          <StatusBadge status={ev.status} />
                        </td>
                        <td className="ops-mono">{ev.fingerprint.slice(0, 20)}…</td>
                        <td>{formatAdminDate(ev.created_at)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </AdminShell>
  );
}
