"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import "@/components/journey/v2-journey.css";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { VietqrPayment } from "@/components/planner/vietqr-payment";
import { buildAuthHref } from "@/lib/account-client";
import { orderSchema, orderStatusLabel, type Order } from "@/lib/commerce-contract";
import { sessionSchema } from "@/lib/customer-contract";

function CheckoutOrderContent() {
  const { orderId } = useParams<{ orderId: string }>();
  const [owner, setOwner] = useState<string>();
  const [order, setOrder] = useState<Order>();
  const [loading, setLoading] = useState(true);
  const [signedOut, setSignedOut] = useState(false);
  const [error, setError] = useState("");
  const [generation, setGeneration] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal, cache: "no-store" as const };
    async function read(url: string, headers?: HeadersInit) {
      const response = await fetch(url, { ...options, headers });
      if ([502, 503, 504].includes(response.status) && !controller.signal.aborted) {
        await new Promise(resolve => window.setTimeout(resolve, 1800));
        return fetch(url, { ...options, headers });
      }
      return response;
    }
    async function load() {
      setLoading(true);
      setError("");
      setSignedOut(false);
      setOrder(undefined);
      try {
        const session = await read("/api/customer");
        if (session.status === 401) { setSignedOut(true); return; }
        if (!session.ok) throw new Error();
        const current = sessionSchema.parse(await session.json());
        let customer = current.user;
        if (!customer && current.can_restore) {
          const restored = await fetch("/api/customer", {
            method: "POST",
            signal: controller.signal,
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: "restore" }),
          });
          if (restored.ok) customer = sessionSchema.parse(await restored.json()).user;
          else if (restored.status !== 401) throw new Error();
        }
        if (!customer) { setSignedOut(true); return; }
        const response = await read(
          "/api/customer?resource=commerce&action=orders&id=" + encodeURIComponent(orderId),
          { "X-Adora-Expected-Customer": customer.id },
        );
        if (controller.signal.aborted) return;
        if (response.status === 401) { setSignedOut(true); return; }
        if (response.status === 404) {
          setError("Không tìm thấy đơn hàng trong tài khoản này.");
          return;
        }
        if (!response.ok) throw new Error();
        const value = orderSchema.parse(await response.json());
        if (value.id !== orderId) throw new Error();
        setOwner(customer.id);
        setOrder(value);
      } catch {
        if (!controller.signal.aborted) setError("Chưa thể tải trạng thái đơn. Hãy thử tải lại trước khi chuyển khoản.");
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    const start = window.setTimeout(() => void load(), 0);
    return () => { window.clearTimeout(start); controller.abort(); };
  }, [orderId, generation]);

  const reload = useCallback(() => setGeneration(current => current + 1), []);
  return (
    <div className="v2j-page">
      <SiteHeader tone="solid" current="journey" />
      <main id="main-content" className="v2j-container py-12 sm:py-16">
        {order && owner && order.payment_mode !== "simulated" ? (
          <>
            <p className="v2j-eyebrow v2j-eyebrow--sage">Đơn hàng {order.id.slice(0, 8).toUpperCase()}</p>
            <VietqrPayment orderId={order.id} owner={owner} onExpired={reload} />
          </>
        ) : (
          <section className="v2j-dossier-card">
            <h1 className="v2j-serif text-3xl">Đơn dịch vụ ADORA</h1>
            {loading ? <p className="mt-4" role="status">Đang kết nối và tải trạng thái đơn hàng…</p> : null}
            {error ? <p className="v2j-alert mt-4" role="alert">{error}</p> : null}
            {signedOut ? <Link className="v2j-btn-primary mt-4" href={buildAuthHref("/login", { returnTo: "/checkout/" + orderId })}>Đăng nhập để mở đơn</Link> : null}
            {error ? <button type="button" className="v2j-btn-secondary mt-4" onClick={reload}>Tải lại trạng thái</button> : null}
            {order ? <p className="mt-4">{orderStatusLabel(order.status)} · Đơn lịch sử</p> : null}
            {order?.status === "paid_demo" ? <Link className="v2j-btn-primary mt-4" href={"/checkout/" + order.id + "/complete"}>Mở hồ sơ đã lưu</Link> : null}
            <Link className="v2j-btn-secondary mt-4" href="/account/orders">Lịch sử đơn</Link>
          </section>
        )}
      </main>
      <SiteFooter />
    </div>
  );
}

export default function CheckoutOrderPage() {
  return (
    <Suspense fallback={
      <div className="v2j-page">
        <SiteHeader tone="solid" current="journey" />
        <main id="main-content" className="v2j-container py-12 sm:py-16">
          <p role="status">Đang mở đơn dịch vụ ADORA…</p>
        </main>
        <SiteFooter />
      </div>
    }>
      <CheckoutOrderContent />
    </Suspense>
  );
}
