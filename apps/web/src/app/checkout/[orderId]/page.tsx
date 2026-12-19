"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import "@/components/journey/v2-journey.css";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { VietqrPayment } from "@/components/planner/vietqr-payment";
import { buildAuthHref } from "@/lib/account-client";
import { loadCheckoutOrder } from "@/lib/checkout-order";
import { orderStatusLabel, type Order } from "@/lib/commerce-contract";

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
    async function load() {
      setLoading(true);
      setError("");
      setSignedOut(false);
      setOrder(undefined);
      const result = await loadCheckoutOrder(orderId, controller.signal);
      if (controller.signal.aborted) return;
      setLoading(false);
      if (result.kind === "loaded") {
        setOwner(result.customer.id);
        setOrder(result.order);
      } else if (result.kind === "signed-out") {
        setSignedOut(true);
      } else {
        setError(result.kind === "not-found"
          ? "Không tìm thấy đơn hàng này trong tài khoản của bạn."
          : "Chưa tải được trạng thái đơn. Hãy tải lại trước khi chuyển khoản.");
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
            {loading ? <p className="mt-4" role="status">Đang tải đơn hàng…</p> : null}
            {error ? <p className="v2j-alert mt-4" role="alert">{error}</p> : null}
            {signedOut ? <Link className="v2j-btn-primary mt-4" href={buildAuthHref("/login", { returnTo: "/checkout/" + orderId })}>Đăng nhập để mở đơn</Link> : null}
            {error ? <button type="button" className="v2j-btn-secondary mt-4" onClick={reload}>Tải lại trạng thái</button> : null}
            {order ? <p className="mt-4">{orderStatusLabel(order.status)} · Đơn mô phỏng cũ, chỉ để tra cứu</p> : null}
            {order?.status === "paid_demo" ? <Link className="v2j-btn-primary mt-4" href={"/checkout/" + order.id + "/complete"}>Mở hồ sơ hành trình →</Link> : null}
            <Link className="v2j-btn-secondary mt-4" href="/account/orders">Đơn hàng</Link>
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
          <p role="status">Đang tải đơn hàng…</p>
        </main>
        <SiteFooter />
      </div>
    }>
      <CheckoutOrderContent />
    </Suspense>
  );
}
