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
    if (response.status === 401) { expireHandler.current(); throw new Error("Phiên hoặc tài khoản đã thay đổi. Đăng nhập lại."); }
    if (!response.ok) throw new Error(response.status === 410 ? "Báo giá đã hết hạn. Yêu cầu báo giá mới." : response.status === 409
      ? "Báo giá, hành trình hoặc khoá yêu cầu đã thay đổi. Kiểm tra lịch sử đơn trước khi lấy báo giá mới."
      : "Dịch vụ demo chưa sẵn sàng hoặc yêu cầu không hợp lệ. Không có thanh toán nào được thực hiện.");
    return response.json();
  }, [owner]);
  useEffect(() => {
    const current = ++generation.current;
    void api("catalog").then(value => { if (current === generation.current) setCatalog(catalogSchema.parse(value)); }).catch(() => { if (current === generation.current) setMessage("Danh mục hoặc giá minh hoạ chưa được cấu hình. Lịch sử đơn vẫn có thể xem."); });
    void api("orders").then(value => { if (current === generation.current) { setOrders(value.map((item: unknown) => orderSchema.parse(item))); setOrdersReady(true); } }).catch(() => { if (current === generation.current) { setOrdersError("Không thể đọc lịch sử đơn. Chưa thể xác định danh sách; vui lòng thử lại sau."); setOrdersReady(true); } });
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
      setMessage(`Đã tạo đơn demo ${order.id}. Chưa thanh toán, chưa thực hiện dịch vụ. Chọn giao dịch mô phỏng bên dưới để tiếp tục; không thu tiền thật.`);
    } catch (error) { if (current === generation.current) setMessage(String(error)); }
    finally { if (current === generation.current) setBusy(false); }
  }
  async function cancel(id: string) {
    const current = generation.current; setBusy(true);
    try {
      const order = orderSchema.parse(await api("cancel", "POST", {}, id));
      if (current !== generation.current) return;
      setOrders(previous => previous.map(item => item.id === id ? order : item)); setCancelling(null); setMessage("Đã huỷ đơn demo. Không có giao dịch tiền hoặc hoàn tiền.");
    } catch (error) { if (current === generation.current) setMessage(String(error)); }
    finally { if (current === generation.current) setBusy(false); }
  }
  return <section className="reference-commerce" data-commerce-panel aria-label="Dịch vụ ADORA và đơn demo">
    <p className="cxp04-eyebrow">ADORA · Dịch vụ lập kế hoạch — DEMO</p>
    <h2 ref={heading} tabIndex={-1}>Chuẩn bị hành trình cùng ADORA</h2>
    <p>Chỉ thử quy trình yêu cầu dịch vụ do ADORA cung cấp. Không phải đặt phòng, vé, xe hay tư vấn đã hoàn thành.</p>
    {catalog ? <><p>{catalog.description}</p><p><strong>Giá minh hoạ: {formatDemoVnd(catalog.amount_vnd)}</strong> · {catalog.price_version}</p><p className="reference-warning">{catalog.exclusions}</p></> : <p>Giá demo chưa sẵn sàng. Không thể tạo đơn khi chưa có giá hợp lệ từ máy chủ.</p>}
    {journey ? <p data-commerce-journey>Hành trình đã lưu: {journey.title} · phiên bản {journey.revision}</p> : <p>Chọn một hành trình đã lưu để yêu cầu báo giá.</p>}
    <button type="button" className="cxp04-dark-btn" data-get-quote disabled={busy || !catalog || !journey} onClick={getQuote}>Yêu cầu báo giá demo</button>
    {catalog?.sepay_demo_available && journey ? <Link className="reference-text-button" href={`/checkout?journey=${journey.id}`}>Báo giá và trình diễn VietQR</Link> : null}
    {quote ? <section className="reference-warning" data-checkout-quote>
      <h3>Xem lại yêu cầu dịch vụ</h3><p>{quote.service.name} · {quote.journey_title}</p>
      <p>Giá minh hoạ do máy chủ xác định: <strong>{formatDemoVnd(quote.claims.amount_vnd)}</strong></p>
      <p>Thuế và hoá đơn chưa xác định. Đây không phải khoản thu cuối cùng đã gồm thuế. Báo giá hết hạn lúc {travelTimestamp(quote.claims.expires_unix * 1000)}.</p>
      <label className="reference-choice"><input data-confirm-checkout type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />Tôi xác nhận tạo đơn DEMO, không phải thanh toán hay đặt chỗ nhà cung cấp.</label>
      <button type="button" className="cxp04-dark-btn" data-create-order disabled={busy || !confirmed} onClick={checkout}>Tạo đơn demo — chưa thanh toán</button>
      <p>Có thể thử lại cùng yêu cầu khi lỗi mạng; không đổi khoá yêu cầu cho một lần xác nhận.</p>
    </section> : null}
    <p role="status" aria-live="polite" data-commerce-status>{message}</p>
    <h3>Đơn hàng dịch vụ của tôi</h3>
    {!ordersReady ? <p role="status">Đang đọc lịch sử đơn…</p> : ordersError ? <p role="alert">{ordersError}</p> : !orders.length ? <p data-orders-empty>Chưa có đơn demo.</p> : <ul className="reference-saved-list">{orders.map(order => <li key={order.id} data-service-order={order.id}>
      <h4>{order.service_snapshot.name}</h4><p>Mã đơn: <code>{order.id}</code></p>
      <p data-order-status>{orderStatusLabel(order.status)}</p>
      <p>{order.payment_mode === "sepay_demo" ? "Khoản chuyển trình diễn" : "Giá minh hoạ đã chốt"}: {formatDemoVnd(order.charge_amount ?? order.amount_vnd)} · {order.price_version}</p>
      {order.payment_mode === "sepay_demo" ? <Link className="reference-text-button" href={`/checkout/${order.id}`}>Xem giao dịch VietQR</Link> : <>
      <details><summary>Chi tiết và điều kiện đơn</summary><p>Hành trình {order.journey_id}, phiên bản {order.journey_revision}. {order.service_snapshot.exclusions}</p><p>Tạo {travelTimestamp(order.created_at)}. Không có thanh toán, cung ứng dịch vụ hoặc hoá đơn thuế.</p></details>
      <button type="button" className="reference-text-button" data-payment-entry onClick={() => setPaymentOrder(order.id)}>Giao dịch mô phỏng / biên nhận</button>
      {paymentOrder === order.id ? <DemoPayment owner={owner} order={order} onExpired={onExpired} onChanged={async () => {
        const current = generation.current;
        const updated = orderSchema.parse(await api("orders", "GET", undefined, order.id));
        if (current === generation.current) setOrders(previous => previous.map(item => item.id === order.id ? updated : item));
      }} /> : null}
      {order.status === "pending_payment" ? cancelling === order.id ? <><span>Huỷ đơn demo này?</span><button type="button" data-confirm-cancel disabled={busy} onClick={() => cancel(order.id)}>Xác nhận huỷ đơn</button><button type="button" onClick={() => setCancelling(null)}>Giữ đơn</button></> : <button type="button" className="reference-text-button" data-cancel-order disabled={busy} onClick={() => setCancelling(order.id)}>Huỷ đơn demo</button> : null}
      </>}
    </li>)}</ul>}
  </section>;
}
