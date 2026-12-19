"use client";

import { customerFetch } from "@/lib/customer-session";
import { travelTimestamp } from "@/lib/travel-presentation";

import { useCallback, useEffect, useRef, useState } from "react";
import { type Order, formatDemoVnd } from "@/lib/commerce-contract";
import { type Simulation, simulationHistorySchema, simulationSchema } from "@/lib/simulation-contract";

const labels = { pending: "Đang chờ hoàn tất thanh toán mô phỏng", succeeded_demo: "Thanh toán mô phỏng thành công — không thu tiền thật", declined: "Giao dịch mô phỏng bị từ chối", cancelled: "Đã hủy giao dịch mô phỏng", timeout: "Hết thời gian chờ — bạn có thể thử lại", expired: "Lượt thử đã hết hạn — bạn có thể thử lại" };

export function DemoPayment({ owner, order, onExpired, onChanged }: { owner: string; order: Order; onExpired: () => void; onChanged: () => Promise<void> }) {
  const [attempts, setAttempts] = useState<Simulation[]>([]);
  const [ready, setReady] = useState(false);
  const [reconciled, setReconciled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Simulation["outcome"]>("success");
  const [confirmed, setConfirmed] = useState(false);
  const [message, setMessage] = useState("");
  const epoch = useRef(0);
  const key = useRef("");
  const invalidate = useCallback(() => { epoch.current++; }, []);
  const expire = useRef(onExpired);
  useEffect(() => { expire.current = onExpired; }, [onExpired]);
  const api = useCallback(async (action: string, id: string, body?: unknown) => {
    const response = await customerFetch(`/api/customer?resource=commerce&action=${action}&id=${id}`, {
      method: body ? "POST" : "GET", headers: { "Content-Type": "application/json" },
      ...(body ? { body: JSON.stringify(body) } : {}),
    }, owner);
    if (response.status === 401) expire.current();
    if (!response.ok) throw new Error(response.status === 409 ? "Trạng thái đã thay đổi. Hãy mở lại lịch sử rồi thử tiếp." : "Chưa mô phỏng được hoặc phiên đã hết hạn. Không có tiền thật được thu.");
    return response;
  }, [owner]);
  useEffect(() => {
    const current = ++epoch.current;
    void api("simulations", order.id).then(r => r.json()).then(raw => {
      const value = simulationHistorySchema.parse(raw);
      if (current === epoch.current) { setAttempts(value.attempts); setReconciled(value.reconciled); setReady(true); }
    }).catch(error => { if (current === epoch.current) setMessage(String(error)); });
    return invalidate;
  }, [api, order.id, invalidate]);

  async function finish(attempt: Simulation) {
    if (!attempt.event_token) return;
    const current = epoch.current; setBusy(true); setMessage("Đang xử lý thanh toán mô phỏng…");
    try {
      const value = simulationSchema.parse(await (await api("complete-simulation", attempt.id, { event_token: attempt.event_token })).json());
      if (current !== epoch.current) return;
      setAttempts(previous => [value, ...previous.filter(item => item.id !== value.id)]);
      setMessage(labels[value.status]); setConfirmed(false); key.current = "";
      await onChanged();
    } catch (error) { if (current === epoch.current) setMessage(String(error)); }
    finally { if (current === epoch.current) setBusy(false); }
  }
  async function start() {
    const current = epoch.current;
    if (!confirmed || busy || !ready || !reconciled) return;
    setBusy(true); setMessage("Đang tạo giao dịch mô phỏng…");
    key.current ||= crypto.randomUUID().replaceAll("-", "");
    try {
      const value = simulationSchema.parse(await (await api("simulations", order.id, { outcome, idempotency_key: key.current, confirm_simulation: true })).json());
      if (current !== epoch.current) return;
      if (value.order_id !== order.id || value.amount_vnd !== order.amount_vnd) throw new Error("Giao dịch không khớp đơn.");
      setAttempts(previous => [value, ...previous.filter(item => item.id !== value.id)]);
      await finish(value);
    } catch (error) { if (current === epoch.current) setMessage(String(error)); }
    finally { if (current === epoch.current) setBusy(false); }
  }
  async function download(attempt: Simulation, pack = false) {
    const current = epoch.current; setBusy(true);
    try {
      const response = await api(pack ? "travel-pack" : "receipt", pack ? order.id : attempt.id);
      const blob = await response.blob();
      if (current !== epoch.current) return;
      if (!blob.type.startsWith("application/pdf")) throw new Error("Tệp tải về không hợp lệ.");
      const url = URL.createObjectURL(blob); const link = document.createElement("a");
      link.href = url; link.download = pack ? `ADORA-Travel-Pack-DEMO-${order.id}.pdf` : `adora-DEMO-${attempt.id}.pdf`; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000); setMessage(pack ? "Đã tải Hồ sơ hành trình — mô phỏng, không phải vé hay hóa đơn thuế." : "Đã tải biên nhận mô phỏng — không phải hóa đơn thuế.");
    } catch (error) { if (current === epoch.current) setMessage(String(error)); }
    finally { if (current === epoch.current) setBusy(false); }
  }
  const pending = attempts.some(item => item.status === "pending");
  return <section className="reference-warning" data-demo-payment aria-label="Thanh toán mô phỏng">
    <h4>ADORA · Thanh toán mô phỏng</h4>
    <p><strong>Không thu tiền thật · Không phải hóa đơn thuế</strong></p>
    <p>Giá mô phỏng của đơn: {formatDemoVnd(order.amount_vnd)}. Đơn này không đặt phòng, vé hay dịch vụ nào.</p>
    {!ready ? <p>Đang tải lịch sử mô phỏng…</p> : !reconciled ? <p role="alert">Lịch sử giao dịch chưa khớp. Vui lòng tạm dừng thanh toán.</p> : <>
      <p data-reconciled>Lịch sử giao dịch đã khớp.</p>
      {order.status === "pending_payment" && !pending ? <fieldset disabled={busy}>
        <legend>Chọn kết quả để thử</legend>
        <label>Kết quả <select data-simulation-outcome value={outcome} onChange={e => { setOutcome(e.target.value as Simulation["outcome"]); key.current = ""; setConfirmed(false); }}>
          <option value="success">Thành công mô phỏng</option><option value="declined">Bị từ chối</option><option value="cancelled">Hủy trước khi hoàn tất</option><option value="timeout">Hết thời gian chờ</option>
        </select></label>
        <label className="reference-choice"><input data-confirm-simulation type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />Tôi xác nhận đây là thanh toán mô phỏng, không thu tiền thật.</label>
        <button type="button" className="cxp04-dark-btn" data-start-simulation disabled={!confirmed || busy} onClick={start}>Chạy thanh toán mô phỏng</button>
      </fieldset> : null}
      <ul>{attempts.map(item => <li key={item.id} data-simulation={item.id}>
        <p data-simulation-status>{labels[item.status]}</p><p>Mã lượt thử: <code>{item.id}</code></p>
        {item.completed_at ? <p>{travelTimestamp(item.completed_at)}</p> : null}
        {item.status === "pending" && order.status === "pending_payment" ? <button type="button" data-resume-simulation disabled={busy} onClick={() => finish(item)}>Hoàn tất lượt thử này</button> : null}
        {item.receipt_available ? <button type="button" data-download-receipt disabled={busy} onClick={() => download(item)}>Tải biên nhận mô phỏng</button> : null}
        {item.receipt_available ? <><button type="button" data-download-pack disabled={busy} onClick={() => download(item, true)}>Tải hồ sơ (PDF)</button><p className="reference-note">Hồ sơ giữ nguyên hành trình tại lúc tạo đơn. Một số đơn cũ chỉ có biên nhận.</p></> : null}
      </li>)}</ul>
    </>}
    <p role="status" aria-live="polite" data-payment-status>{message}</p>
  </section>;
}
