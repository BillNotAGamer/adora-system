"use client";

import React, { useCallback, useEffect, useState } from "react";
import type { ApiComponents } from "@adora/api-client";

import { CopyId } from "@/components/admin/copy-id";
import { useAdminContext } from "@/components/admin/admin-shell";
import { adminFetch, formatAdminDate, formatVnd, hasPermission } from "@/lib/admin-client";

type Transfer = ApiComponents["schemas"]["BankTransferView"];
type Summary = ApiComponents["schemas"]["PaymentSummary"];
type HistoryCheck = ApiComponents["schemas"]["HistoryCheck"];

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

const resolutionLabels: Record<string, string> = {
  refunded: "Đã hoàn tiền",
  closed: "Đã đóng, không ghi nhận thanh toán",
};

const HISTORY_HOURS = 72;

function describeHistory(result: HistoryCheck): string {
  if (result.status === "not_configured") {
    return "Chưa cấu hình mã truy cập SePay API. Hãy kiểm tra thủ công theo các bước bên dưới.";
  }
  if (result.status === "unavailable") {
    return "Chưa đọc được lịch sử từ SePay. Hãy thử lại hoặc kiểm tra thủ công theo các bước bên dưới.";
  }
  const missing = result.missing ?? [];
  const scope = `${result.checked} giao dịch tiền vào trong ${HISTORY_HOURS} giờ qua`;
  const partial = result.complete ? "" : " Danh sách dài hơn mức đọc một lần, nên kết quả chưa đầy đủ.";
  return missing.length
    ? `Đã đọc ${scope}: ${missing.length} giao dịch chưa có trong sổ ADORA.${partial}`
    : `Đã đọc ${scope}: tất cả đều có trong sổ ADORA.${partial}`;
}

export function SepayLedger() {
  const { staff } = useAdminContext();
  const canReconcile = hasPermission(staff, "payments.reconcile");
  const [transfers, setTransfers] = useState<Transfer[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [history, setHistory] = useState<HistoryCheck | null>(null);
  const [disposition, setDisposition] = useState("");
  const [conflicts, setConflicts] = useState(false);
  const [selected, setSelected] = useState<{ row: Transfer; task: "reconcile" | "resolve" } | null>(null);
  const [notice, setNotice] = useState("");
  const [archive, setArchive] = useState<{ id: string; receipt: string; dossier: string }>();
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const [rows, totals] = await Promise.allSettled([
      adminFetch<Transfer[]>("payments/sepay", { query: { disposition, conflicts } }),
      adminFetch<Summary>("payments/sepay/summary"),
    ]);
    setTransfers(rows.status === "fulfilled" ? rows.value : []);
    setSummary(totals.status === "fulfilled" ? totals.value : null);
    if (rows.status === "rejected" || totals.status === "rejected") {
      setNotice("Chưa tải được đầy đủ sổ giao dịch SePay. Đừng kết luận từ số liệu đang thiếu.");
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

  async function checkHistory() {
    setBusy(true);
    setHistory(null);
    try {
      setHistory(await adminFetch<HistoryCheck>("payments/sepay/history-check", {
        method: "POST", query: { hours: HISTORY_HOURS },
      }));
    } catch {
      setNotice("Chưa kiểm tra được lịch sử SePay.");
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || busy) return;
    const fields = new FormData(event.currentTarget);
    const { row, task } = selected;
    setBusy(true);
    setNotice("");
    try {
      await adminFetch(`payments/sepay/${row.provider_id}/${task}`, {
        method: "POST",
        body: task === "reconcile"
          ? {
              order_id: fields.get("order_id"),
              bank_reference: fields.get("bank_reference"),
              reason: fields.get("reason"),
            }
          : {
              resolution: fields.get("resolution"),
              evidence_reference: fields.get("evidence_reference"),
              amount_vnd: Number(fields.get("amount_vnd")),
              reason: fields.get("reason"),
            },
      });
      setSelected(null);
      await load();
      setNotice(task === "reconcile"
        ? "Đã xác nhận và ghi nhật ký đối soát."
        : "Đã ghi kết quả xử lý và nhật ký kiểm toán.");
    } catch {
      setNotice(task === "reconcile"
        ? "Không thể xác nhận. Kiểm tra chứng từ ngân hàng, đơn, trạng thái giao dịch và giới hạn một lần thanh toán."
        : "Không thể ghi kết quả. Kiểm tra số tiền và mã chứng từ. Hoàn tiền cần mã giao dịch chiều đi, khác mã giao dịch tiền vào.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="ops-card">
      <h2 className="ops-card-title">Giao dịch VietQR (tiền thật)</h2>
      {summary ? (
        <>
          <div className="ops-grid-4" style={{ margin: "12px 0" }}>
            <div className="ops-card">
              <div className="ops-kpi-label">Tiền thật đã ghi nhận</div>
              <div className="ops-kpi-value">{formatVnd(summary.received_vnd)}</div>
              <div className="ops-kpi-meta">{summary.paid_orders} đơn · {summary.commercial_orders} đơn phí dịch vụ</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Đã ghi nhận hoàn</div>
              <div className="ops-kpi-value">{formatVnd(summary.refunded_vnd)}</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Tiền vào chưa xử lý</div>
              <div className="ops-kpi-value">{formatVnd(summary.unresolved_vnd)}</div>
              <div className="ops-kpi-meta">{summary.unresolved_transfers} giao dịch cần quyết định</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Giao dịch gần nhất</div>
              <div style={{ fontWeight: 600, marginTop: 6 }}>{summary.last_transfer_at ? formatAdminDate(summary.last_transfer_at) : "Chưa có"}</div>
            </div>
          </div>
          <div className="ops-banner" data-tone={summary.anomalies.length ? "danger" : "info"}>
            <div>
              <strong>{summary.anomalies.length
                ? `${summary.anomalies.length} đơn không khớp sổ giao dịch. `
                : "Đơn đã thanh toán khớp với giao dịch mà SePay đã báo cho ADORA. "}</strong>
              Phép so này không đọc sao kê ngân hàng, nên không phát hiện được khoản tiền mà SePay chưa báo về.
              {summary.anomalies.map((item) => <code key={item} style={{ display: "block", overflowWrap: "anywhere" }}>{item}</code>)}
            </div>
          </div>
        </>
      ) : null}

      <details style={{ margin: "12px 0" }}>
        <summary style={{ cursor: "pointer", fontWeight: 600 }}>Tìm khoản tiền chưa về sổ ADORA</summary>
        <div style={{ display: "grid", gap: 10, marginTop: 10, fontSize: 13.5, lineHeight: 1.6 }}>
          {canReconcile && summary?.history_configured ? (
            <div>
              <button type="button" className="ops-btn ops-btn-secondary" disabled={busy} onClick={() => void checkHistory()}>
                {busy ? "Đang kiểm tra…" : `So với lịch sử SePay ${HISTORY_HOURS} giờ qua`}
              </button>
            </div>
          ) : null}
          {history ? (
            <div role="status">
              <p>{describeHistory(history)}</p>
              <ul>
                {(history.missing ?? []).map((item, index) => (
                  <li key={`${item.bank_reference ?? "none"}-${index}`}>
                    {item.transaction_date} · {formatVnd(item.amount_vnd)} · mã ngân hàng <code>{item.bank_reference ?? "—"}</code> · {item.content}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <ol style={{ margin: 0, paddingLeft: 20 }}>
            <li>Mở sao kê ngân hàng hoặc mục Giao dịch trong SePay, tìm theo mã đối chiếu của đơn ở danh sách dưới.</li>
            <li>Nếu SePay có giao dịch mà sổ ADORA chưa có, mở chi tiết giao dịch đó trong SePay, xem WebHooks đã bắn và bấm gọi lại.</li>
            <li>Bấm Làm mới. ADORA chỉ ghi nhận giao dịch đến từ SePay, không nhập tay được.</li>
            <li>Nếu SePay cũng không có giao dịch, đừng đánh dấu đơn là đã thanh toán. Hãy làm việc với ngân hàng và SePay.</li>
          </ol>
          {summary?.waiting_orders.length ? (
            <div className="ops-table-wrap">
              <table className="ops-table">
                <thead><tr><th>Đơn chưa nhận tiền</th><th>Mã đối chiếu</th><th>Số tiền</th><th>Hạn chuyển</th></tr></thead>
                <tbody>
                  {summary.waiting_orders.map((order) => (
                    <tr key={order.order_id}>
                      <td><CopyId value={order.order_id} /></td>
                      <td>{order.payment_reference ? <CopyId value={order.payment_reference} /> : "—"}</td>
                      <td>{formatVnd(order.charge_amount)}</td>
                      <td>{order.expires_at ? formatAdminDate(order.expires_at) : "—"}{order.expired ? " · đã hết hạn" : ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p>Không có đơn nào đang chờ tiền.</p>}
        </div>
      </details>

      <div className="ops-actions-row" style={{ margin: "12px 0" }}>
        <label style={{ display: "flex", alignItems: "center", gap: 8 }}>Trạng thái
          <select value={disposition} onChange={e => { setSelected(null); setDisposition(e.target.value); }} className="ops-select" style={{ width: 230 }}>
            <option value="">Tất cả</option>
            {Object.entries(dispositions).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label style={{ display: "flex", alignItems: "center", gap: 8 }}><input type="checkbox" checked={conflicts} onChange={e => { setSelected(null); setConflicts(e.target.checked); }} />Chỉ giao dịch xung đột</label>
        <button type="button" className="ops-btn ops-btn-secondary" onClick={() => { setNotice(""); void load(); }}>Làm mới</button>
      </div>
      {notice ? <p role="status" style={{ margin: "8px 0" }}>{notice}</p> : null}
      <div className="ops-table-wrap">
        <table className="ops-table">
          <thead><tr><th>SePay / Đơn</th><th>Số tiền đã nhận</th><th>Giờ ngân hàng</th><th>Kết quả</th><th>Thao tác</th></tr></thead>
          <tbody>
            {transfers.length === 0 ? <tr><td colSpan={5}>Chưa có giao dịch trong bộ lọc này.</td></tr> : null}
            {transfers.map(row => (
              <tr key={row.provider_id}>
                <td><code>{row.provider_id}</code><br />{row.order_id ? <CopyId value={row.order_id} /> : "Chưa có đơn"}
                  {row.bank_reference ? <div>Mã ngân hàng <code>{row.bank_reference}</code></div> : null}
                  {row.disposition === "confirmed" ? <div>{row.receipt_generated ? "Biên nhận đã tạo" : "Chưa tạo biên nhận"}</div> : null}</td>
                <td>{formatVnd(row.amount_vnd)}</td>
                <td>{formatAdminDate(row.bank_timestamp)}</td>
                <td>{dispositions[row.disposition] ?? row.disposition}{row.conflict_count ? <strong style={{ display: "block" }}>Xung đột {row.conflict_count}</strong> : null}
                  {row.resolution ? <div><strong>{resolutionLabels[row.resolution]}</strong><br />Chứng từ <code>{row.resolution_reference}</code>{row.resolved_at ? ` · ${formatAdminDate(row.resolved_at)}` : ""}</div> : null}
                </td>
                <td>
                  {canReconcile && !row.resolution && !row.conflict_count && row.bank_reference && ["unmatched", "late", "review"].includes(row.disposition)
                    ? <button className="ops-btn ops-btn-primary ops-btn-sm" type="button" onClick={() => { setSelected({ row, task: "reconcile" }); setNotice(""); }}>Đối soát</button>
                    : null}
                  {canReconcile && !row.resolution
                    ? <button className="ops-btn ops-btn-secondary ops-btn-sm" type="button" onClick={() => { setSelected({ row, task: "resolve" }); setNotice(""); }}>{row.disposition === "confirmed" ? "Ghi nhận hoàn tiền" : "Ghi kết quả xử lý"}</button>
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
        <form key={`${selected.task}-${selected.row.provider_id}`} onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 12, maxWidth: 672, marginTop: 16 }}>
          {selected.task === "reconcile" ? (
            <>
              <h3 className="ops-card-title">Đối soát giao dịch SePay {selected.row.provider_id}</h3>
              <p>Mở giao dịch trong SePay hoặc sao kê, đối chiếu ngân hàng, số tiền, thời điểm và đơn trước khi xác nhận.</p>
              <label className="ops-field">Mã đơn <input name="order_id" className="ops-input" required defaultValue={selected.row.order_id ?? ""} pattern="[0-9a-fA-F\-]{36}" readOnly={Boolean(selected.row.order_id)} /></label>
              <label className="ops-field">Mã tham chiếu trên chứng từ ngân hàng <input name="bank_reference" className="ops-input" required maxLength={160} autoComplete="off" /></label>
            </>
          ) : (
            <>
              <h3 className="ops-card-title">Kết quả xử lý giao dịch SePay {selected.row.provider_id}</h3>
              <p>ADORA không tự chuyển tiền. Chỉ ghi “Đã hoàn tiền” sau khi ngân hàng đã chuyển trả và có mã giao dịch chiều đi. Kết quả không sửa được sau khi lưu.</p>
              <label className="ops-field">Kết quả
                <select name="resolution" className="ops-select" defaultValue="refunded">
                  <option value="refunded">{resolutionLabels.refunded}</option>
                  {selected.row.disposition !== "confirmed" ? <option value="closed">{resolutionLabels.closed}</option> : null}
                </select>
              </label>
              <label className="ops-field">Mã chứng từ ngân hàng <input name="evidence_reference" className="ops-input" required minLength={4} maxLength={160} autoComplete="off" /></label>
              <label className="ops-field">Số tiền của giao dịch (VND) <input name="amount_vnd" className="ops-input" required type="number" min={1} step={1} /></label>
            </>
          )}
          <label className="ops-field">Lý do <textarea name="reason" className="ops-textarea" required minLength={12} maxLength={300} /></label>
          <div className="ops-actions-row">
            <button type="submit" className="ops-btn ops-btn-primary" disabled={busy}>{busy ? "Đang ghi nhận…" : selected.task === "reconcile" ? "Xác nhận đã nhận tiền" : "Lưu kết quả"}</button>
            <button type="button" className="ops-btn ops-btn-secondary" disabled={busy} onClick={() => setSelected(null)}>Đóng</button>
          </div>
        </form>
      ) : null}
    </section>
  );
}
