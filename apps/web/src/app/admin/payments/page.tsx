"use client";

import React, { useCallback, useEffect, useState } from "react";
import type { ApiComponents } from "@adora/api-client";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import {
  ADMIN_PAGE_TITLES,
  OUTCOME_LABELS,
  adminFetch,
  formatAdminDate,
  formatVnd,
  hasPermission,
} from "@/lib/admin-client";

type Transfer = ApiComponents["schemas"]["BankTransferView"];
const dispositions: Record<string, string> = {
  confirmed: "Đã xác nhận",
  unmatched: "Chưa ghép đơn",
  ambiguous: "Nội dung hoặc mã giao dịch không rõ",
  underpaid: "Thiếu tiền",
  overpaid: "Thừa tiền",
  late: "Sau hạn",
  early: "Trước khi tạo đơn",
  additional: "Chuyển thêm",
  cancelled: "Đơn đã hủy",
  review: "Chờ xác minh",
};

const archiveLabels: Record<string, string> = {
  archived: "Đã lưu riêng tư",
  not_generated: "Chưa tạo PDF",
  not_configured: "Chưa cấu hình kho",
  awaiting_archive: "Chờ lưu vào kho",
  integrity_error: "Sai mã kiểm tra",
  unavailable: "Kho tạm thời không truy cập được",
};

function SepayLedger() {
  const [transfers, setTransfers] = useState<Transfer[]>([]);
  const [disposition, setDisposition] = useState("");
  const [conflicts, setConflicts] = useState(false);
  const { staff } = useAdminContext();
  const canReconcile = hasPermission(staff, "payments.reconcile");
  const [selected, setSelected] = useState<Transfer | null>(null);
  const [notice, setNotice] = useState("");
  const [archive, setArchive] = useState<{ id: string; receipt: string; dossier: string }>();
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try {
      setTransfers(await adminFetch<Transfer[]>("payments/sepay", { query: { disposition, conflicts } }));
    } catch {
      setTransfers([]);
      setNotice("Chưa tải được sổ giao dịch SePay.");
    }
  }, [disposition, conflicts]);

  useEffect(() => {
    const timer = window.setTimeout(() => { void load(); }, 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  async function checkArchive(id: string) {
    try {
      const status = await adminFetch<{ receipt: string; dossier: string }>(["payments/sepay", id, "documents"].join("/"));
      setArchive({ id, ...status });
    } catch {
      setNotice("Chưa kiểm tra được kho chứng từ.");
    }
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || busy) return;
    const fields = new FormData(event.currentTarget);
    setBusy(true);
    setNotice("");
    try {
      await adminFetch(`payments/sepay/${selected.provider_id}/reconcile`, {
        method: "POST",
        body: {
          order_id: fields.get("order_id"),
          bank_reference: fields.get("bank_reference"),
          reason: fields.get("reason"),
        },
      });
      setSelected(null);
      setNotice("Đã xác nhận và ghi nhật ký đối soát.");
      await load();
    } catch {
      setNotice("Không thể xác nhận. Kiểm tra chứng từ ngân hàng, đơn và trạng thái giao dịch.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="ops-card">
      <h2 className="ops-card-title">Giao dịch VietQR</h2>
      <div className="ops-actions-row" style={{ margin: "12px 0" }}>
        <label style={{ display: "flex", alignItems: "center", gap: 8 }}>Trạng thái
          <select value={disposition} onChange={e => { setSelected(null); setDisposition(e.target.value); }} className="ops-select" style={{ width: 230 }}>
            <option value="">Tất cả</option>
            {Object.entries(dispositions).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label style={{ display: "flex", alignItems: "center", gap: 8 }}><input type="checkbox" checked={conflicts} onChange={e => { setSelected(null); setConflicts(e.target.checked); }} />Chỉ giao dịch xung đột</label>
        <button type="button" className="ops-btn ops-btn-secondary" onClick={() => void load()}>Làm mới</button>
      </div>
      {notice ? <p role="status" style={{ margin: "8px 0" }}>{notice}</p> : null}
      <div className="ops-table-wrap">
        <table className="ops-table">
          <thead><tr><th>SePay / Đơn</th><th>Số tiền</th><th>Giờ ngân hàng</th><th>Kết quả</th><th>Thao tác</th></tr></thead>
          <tbody>
            {transfers.length === 0 ? <tr><td colSpan={5}>Chưa có giao dịch trong bộ lọc này.</td></tr> : null}
            {transfers.map(row => (
              <tr key={row.provider_id}>
                <td><code>{row.provider_id}</code><br />{row.order_id ?? "Chưa có đơn"}
                  {row.bank_reference ? <div>Mã ngân hàng <code>{row.bank_reference}</code></div> : null}
                  {row.disposition === "confirmed" ? <div>{row.receipt_generated ? "Biên nhận đã tạo" : "Chưa tạo biên nhận"}</div> : null}</td>
                <td>{formatVnd(row.amount_vnd)}</td>
                <td>{formatAdminDate(row.bank_timestamp)}</td>
                <td>{dispositions[row.disposition] ?? row.disposition}{row.conflict_count ? <strong style={{ display: "block" }}>Xung đột {row.conflict_count}</strong> : null}</td>
                <td>{canReconcile && !row.conflict_count && row.bank_reference && ["unmatched", "late", "review"].includes(row.disposition)
                  ? <button className="ops-btn ops-btn-primary ops-btn-sm" type="button" onClick={() => { setSelected(row); setNotice(""); }}>Đối soát</button>
                  : null}
                  {row.disposition === "confirmed" ? <button type="button" className="ops-btn ops-btn-secondary ops-btn-sm" onClick={() => void checkArchive(row.provider_id)}>Kiểm tra kho chứng từ</button> : null}
                  {archive?.id === row.provider_id ? <div role="status" className="ops-kpi-meta">
                    <div>Biên nhận: {archiveLabels[archive.receipt] ?? "Chưa rõ"}</div>
                    <div>Hồ sơ hành trình: {archiveLabels[archive.dossier] ?? "Chưa rõ"}</div>
                  </div> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {selected ? (
        <form key={selected.provider_id} onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 12, maxWidth: 672, marginTop: 16 }}>
          <h3 className="ops-card-title">Đối soát giao dịch SePay {selected.provider_id}</h3>
          <p>Mở giao dịch trong SePay hoặc sao kê, đối chiếu ngân hàng, số tiền, thời điểm và đơn trước khi xác nhận.</p>
          <label className="ops-field">Mã đơn <input name="order_id" className="ops-input" required defaultValue={selected.order_id ?? ""} pattern="[0-9a-fA-F-]{36}" readOnly={Boolean(selected.order_id)} /></label>
          <label className="ops-field">Mã tham chiếu trên chứng từ ngân hàng <input name="bank_reference" className="ops-input" required maxLength={160} autoComplete="off" /></label>
          <label className="ops-field">Lý do đối soát <textarea name="reason" className="ops-textarea" required minLength={12} maxLength={300} /></label>
          <div className="ops-actions-row">
            <button type="submit" className="ops-btn ops-btn-primary" disabled={busy}>{busy ? "Đang ghi nhận…" : "Xác nhận đã nhận tiền"}</button>
            <button type="button" className="ops-btn ops-btn-secondary" disabled={busy} onClick={() => setSelected(null)}>Đóng</button>
          </div>
        </form>
      ) : null}
    </section>
  );
}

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
              <strong>Đối soát sổ cái:</strong>{" "}
              {data.reconciliation.balanced
                ? "Khớp hoàn toàn (0 bất thường)"
                : `Phát hiện ${data.reconciliation.anomalies_count} bất thường cần kiểm tra`}{" "}
              · Sổ thanh toán mô phỏng, chỉ đọc.
            </span>
          </div>

          <div className="ops-grid-4">
            <div className="ops-card">
              <div className="ops-kpi-label">Đơn đã kiểm tra</div>
              <div className="ops-kpi-value">{data.reconciliation.orders_checked}</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Đơn mô phỏng</div>
              <div className="ops-kpi-value">{data.reconciliation.paid_demo_orders}</div>
              <div className="ops-kpi-meta">Đã thanh toán</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Phiên thành công</div>
              <div className="ops-kpi-value">{data.reconciliation.succeeded_demo_attempts}</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Sai lệch đối soát</div>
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
