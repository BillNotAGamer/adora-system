"use client";

import { travelTimestamp } from "@/lib/travel-presentation";
import Link from "next/link";

import { DemoPayment } from "./demo-payment";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Journey } from "@/lib/customer-contract";
import { catalogSchema, orderSchema, quoteSchema, formatDemoVnd, orderStatusLabel, type Catalog, type Order, type Quote } from "@/lib/commerce-contract";

export function ServiceCheckout({ owner, journey, onExpired }: { owner: string; journey: Journey | null; onExpired: () => void }) {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [quote, setQuote] = useState<Quote | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [paymentOrder, setPaymentOrder] = useState<string | null>(null);
  const [ordersReady, setOrdersReady] = useState(false);
  const [ordersError, setOrdersError] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [cancelling, setCancelling] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const generation = useRef(0);
  const invalidate = useCallback(() => { generation.current++; }, []);
  const requestKey = useRef("");
  const heading = useRef<HTMLHeadingElement>(null);
  const expireHandler = useRef(onExpired);
  useEffect(() => { expireHandler.current = onExpired; }, [onExpired]);

  const api = useCallback(async (action: string, method = "GET", body?: unknown, id?: string) => {
    const response = await fetch(`/api/customer?resource=commerce&action=${action}${id ? `&id=${id}` : ""}`, {
      method, cache: "no-store", headers: { "Content-Type": "application/json", "X-Adora-Expected-Customer": owner },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    if (response.status === 401) { expireHandler.current(); throw new Error("Phiên đăng nhập đã thay đổi. Vui lòng đăng nhập lại."); }
    if (!response.ok) throw new Error(response.status === 410 ? "Báo giá đã hết hạn. Hãy yêu cầu báo giá mới." : response.status === 409
      ? "Báo giá hoặc hành trình đã thay đổi. Hãy xem lại đơn hàng trước khi lấy báo giá mới."
      : "Chưa xử lý được yêu cầu. Không có thanh toán nào được thực hiện.");
    return response.json();
  }, [owner]);
  useEffect(() => {
    const current = ++generation.current;
    void api("catalog").then(value => { if (current === generation.current) setCatalog(catalogSchema.parse(value)); }).catch(() => { if (current === generation.current) setMessage("Chưa tải được bảng giá. Bạn vẫn xem được đơn hàng."); });
    void api("orders").then(value => { if (current === generation.current) { setOrders(value.map((item: unknown) => orderSchema.parse(item))); setOrdersReady(true); } }).catch(() => { if (current === generation.current) { setOrdersError("Chưa tải được đơn hàng. Vui lòng thử lại sau."); setOrdersReady(true); } });
    return invalidate;
  }, [api, invalidate]);

  async function getQuote() {
    if (!journey || !catalog || busy) return;
    const current = generation.current; setBusy(true); setQuote(null); setConfirmed(false); setMessage("");
    try {
      const value = quoteSchema.parse(await api("quotes", "POST", { journey_id: journey.id, sku: catalog.sku }));
      if (current !== generation.current) return;
      if (value.claims.owner_id !== owner || value.claims.journey_id !== journey.id) throw new Error("Báo giá không khớp tài khoản hoặc hành trình.");
      requestKey.current = crypto.randomUUID().replaceAll("-", ""); setCatalog(value.service); setQuote(value); setConfirmed(false);
      requestAnimationFrame(() => { if (heading.current?.checkVisibility()) heading.current.focus(); });
    } catch (error) { if (current === generation.current) setMessage(String(error)); }
    finally { if (current === generation.current) setBusy(false); }
  }
  async function checkout() {
    if (!quote || !confirmed || busy) return;
    const current = generation.current; setBusy(true); setMessage("");
    try {
      const order = orderSchema.parse(await api("orders", "POST", { quote: quote.quote, idempotency_key: requestKey.current, confirm_demo_order: true }));
      if (current !== generation.current) return;
      setOrders(previous => [order, ...previous.filter(item => item.id !== order.id)]);
      setOrdersReady(true); setOrdersError("");
      setQuote(null); setConfirmed(false);
      setMessage(`Đã tạo đơn mô phỏng ${order.id}. Chọn “Giao dịch mô phỏng / biên nhận” bên dưới để tiếp tục; không thu tiền thật.`);
    } catch (error) { if (current === generation.current) setMessage(String(error)); }
    finally { if (current === generation.current) setBusy(false); }
  }
  async function cancel(id: string) {
    const current = generation.current; setBusy(true);
    try {
      const order = orderSchema.parse(await api("cancel", "POST", {}, id));
      if (current !== generation.current) return;
      setOrders(previous => previous.map(item => item.id === id ? order : item)); setCancelling(null); setMessage("Đã hủy đơn mô phỏng. Không có khoản tiền nào cần hoàn.");
    } catch (error) { if (current === generation.current) setMessage(String(error)); }
    finally { if (current === generation.current) setBusy(false); }
  }
  return <section className="reference-commerce" data-commerce-panel aria-label="Dịch vụ lập kế hoạch và đơn hàng">
    <p className="cxp04-eyebrow">ADORA · Dịch vụ lập kế hoạch</p>
    <h2 ref={heading} tabIndex={-1}>Chuẩn bị hành trình cùng ADORA</h2>
    <p>Phí dịch vụ lập kế hoạch của ADORA. Không gồm đặt phòng, vé máy bay, xe khách hay hóa đơn thuế.</p>
    {catalog ? <><p>{catalog.description}</p><p><strong>Giá minh họa: {formatDemoVnd(catalog.amount_vnd)}</strong> · {catalog.price_version}</p><p className="reference-warning">{catalog.exclusions}</p></> : <p>Chưa có bảng giá nên chưa tạo được đơn.</p>}
    {journey ? <p data-commerce-journey>Hành trình đã lưu: {journey.title} · phiên bản {journey.revision}</p> : <p>Chọn một hành trình đã lưu để yêu cầu báo giá.</p>}
    <button type="button" className="cxp04-dark-btn" data-get-quote disabled={busy || !catalog || !journey} onClick={getQuote}>Xem báo giá</button>
    {catalog?.sepay_demo_available && journey ? <Link className="reference-text-button" href={`/checkout?journey=${journey.id}`}>Thử chuyển khoản VietQR</Link> : null}
    {quote ? <section className="reference-warning" data-checkout-quote>
      <h3>Xem lại yêu cầu dịch vụ</h3><p>{quote.service.name} · {quote.journey_title}</p>
      <p>Giá minh họa: <strong>{formatDemoVnd(quote.claims.amount_vnd)}</strong></p>
      <p>Giá chưa phải khoản thu đã gồm thuế, không có hóa đơn thuế. Báo giá hết hạn lúc {travelTimestamp(quote.claims.expires_unix * 1000)}.</p>
      <label className="reference-choice"><input data-confirm-checkout type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />Tôi xác nhận tạo đơn mô phỏng. Đây không phải thanh toán hay đặt chỗ.</label>
      <button type="button" className="cxp04-dark-btn" data-create-order disabled={busy || !confirmed} onClick={checkout}>Tạo đơn mô phỏng</button>
      <p>Nếu mạng gián đoạn, bạn có thể bấm lại mà không tạo trùng đơn.</p>
    </section> : null}
    <p role="status" aria-live="polite" data-commerce-status>{message}</p>
    <h3>Đơn hàng</h3>
    {!ordersReady ? <p role="status">Đang tải đơn hàng…</p> : ordersError ? <p role="alert">{ordersError}</p> : !orders.length ? <p data-orders-empty>Chưa có đơn hàng.</p> : <ul className="reference-saved-list">{orders.map(order => <li key={order.id} data-service-order={order.id}>
      <h4>{order.service_snapshot.name}</h4><p>Mã đơn: <code>{order.id}</code></p>
      <p data-order-status>{orderStatusLabel(order.status)}</p>
      <p>{order.payment_mode === "sepay_demo" ? "Chuyển khoản thử nghiệm (tiền thật)" : "Giá mô phỏng của đơn"}: {formatDemoVnd(order.charge_amount ?? order.amount_vnd)} · {order.price_version}</p>
      {order.payment_mode === "sepay_demo" ? <Link className="reference-text-button" href={`/checkout/${order.id}`}>Xem giao dịch VietQR</Link> : <>
      <details><summary>Chi tiết và điều kiện đơn</summary><p>Hành trình phiên bản {order.journey_revision}. {order.service_snapshot.exclusions}</p><p>Tạo {travelTimestamp(order.created_at)}. Không thu tiền thật, không có hóa đơn thuế.</p></details>
      <button type="button" className="reference-text-button" data-payment-entry onClick={() => setPaymentOrder(order.id)}>Giao dịch mô phỏng / biên nhận</button>
      {paymentOrder === order.id ? <DemoPayment owner={owner} order={order} onExpired={onExpired} onChanged={async () => {
        const current = generation.current;
        const updated = orderSchema.parse(await api("orders", "GET", undefined, order.id));
        if (current === generation.current) setOrders(previous => previous.map(item => item.id === order.id ? updated : item));
      }} /> : null}
      {order.status === "pending_payment" ? cancelling === order.id ? <><span>Hủy đơn mô phỏng này?</span><button type="button" data-confirm-cancel disabled={busy} onClick={() => cancel(order.id)}>Xác nhận hủy đơn</button><button type="button" onClick={() => setCancelling(null)}>Giữ đơn</button></> : <button type="button" className="reference-text-button" data-cancel-order disabled={busy} onClick={() => setCancelling(order.id)}>Hủy đơn</button> : null}
      </>}
    </li>)}</ul>}
  </section>;
}
