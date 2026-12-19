"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { Journey } from "@/lib/customer-contract";
import { orderSchema, formatDemoVnd, orderStatusLabel, type Order } from "@/lib/commerce-contract";

export function ServiceCheckout({ owner, journey, onExpired }: { owner: string; journey: Journey | null; onExpired: () => void }) {
  const [orders, setOrders] = useState<Order[]>();
  const [error, setError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch("/api/customer?resource=commerce&action=orders", {
          cache: "no-store", headers: { "X-Adora-Expected-Customer": owner }, signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        if (response.status === 401) { onExpired(); return; }
        if (!response.ok) throw new Error();
        const items = (await response.json() as unknown[]).map(item => orderSchema.parse(item));
        if (!controller.signal.aborted) setOrders(items);
      } catch {
        if (!controller.signal.aborted) setError(true);
      }
    }
    void load();
    return () => controller.abort();
  }, [owner, onExpired]);

  return <section className="reference-commerce" data-commerce-panel aria-label="Dịch vụ ADORA và đơn hàng">
    <p className="cxp04-eyebrow">Dịch vụ lập kế hoạch ADORA</p>
    <h2>Chuẩn bị hồ sơ hành trình</h2>
    <p>ADORA lập kế hoạch và cung cấp hồ sơ cho hành trình đã lưu. Phí dịch vụ được tính riêng với chi phí đi lại và đặt chỗ.</p>
    {journey ? <Link className="reference-text-button" href={"/checkout?journey=" + journey.id}>Xem báo giá cho hành trình</Link> : null}
    <h3>Đơn dịch vụ của tôi</h3>
    {error ? <p role="status">Chưa tải được lịch sử đơn. Bạn có thể mở mục Đơn hàng để kiểm tra lại.</p>
      : !orders ? <p role="status">Đang đọc lịch sử đơn…</p>
      : !orders.length ? <p>Chưa có đơn dịch vụ.</p>
      : <ul className="reference-saved-list">{orders.map(order => <li key={order.id}>
          <h4>{order.service_snapshot.name}</h4>
          <p>{orderStatusLabel(order.status)} · {formatDemoVnd(order.charge_amount ?? order.amount_vnd)}</p>
          <Link className="reference-text-button" href={"/checkout/" + order.id}>Mở đơn</Link>
        </li>)}</ul>}
    <Link className="reference-text-button" href="/account/orders">Lịch sử đơn</Link>
  </section>;
}
