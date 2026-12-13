"use client";

import { AlertTriangle, CheckCircle2, CreditCard, RefreshCw, XCircle } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import "@/components/journey/v2-journey.css";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { VietqrPayment } from "@/components/planner/vietqr-payment";
import { orderSchema, type Order } from "@/lib/commerce-contract";
import { formatVnd } from "@/lib/concierge-v2";
import { sessionSchema, type Customer } from "@/lib/customer-contract";

interface SimulationAttempt {
  id: string;
  outcome: string;
  status: string;
  event_token: string | null;
  receipt_available: boolean;
}

interface SimulationHistory {
  attempts: SimulationAttempt[];
  order_status: string;
  reconciled: boolean;
}

function CheckoutOrderContent() {
  const params = useParams<{ orderId: string }>();
  const orderId = params.orderId;
  const router = useRouter();

  const [customer, setCustomer] = useState<Customer | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [history, setHistory] = useState<SimulationHistory | null>(null);
  const [selectedOutcome, setSelectedOutcome] = useState<"success" | "declined">("success");
  const [confirmSim, setConfirmSim] = useState(false);
  const [loading, setLoading] = useState(true);
  const [processing, setProcessing] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [streamGeneration, setStreamGeneration] = useState(0);

  const loadOrder = useCallback(
    async (preserveError = false) => {
      if (!preserveError) setErrorMsg("");
    try {
      const authResp = await fetch("/api/customer", { cache: "no-store" });
      if (!authResp.ok) {
        setCustomer(null);
        setLoading(false);
        return;
      }
      const parsed = sessionSchema.parse(await authResp.json());
      let user = parsed.user;
      if (!user && parsed.can_restore) {
        const restored = await fetch("/api/customer", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "restore" }),
        });
        if (restored.ok) user = sessionSchema.parse(await restored.json()).user;
      }
      setCustomer(user);
      if (!user) {
        setLoading(false);
        return;
      }

      const oResp = await fetch(`/api/customer?resource=commerce&action=orders&id=${orderId}`, {
          cache: "no-store",
          headers: { "X-Adora-Expected-Customer": user.id },
      });

      if (!oResp.ok) {
        setErrorMsg("Không tìm thấy đơn hàng hoặc đơn thuộc tài khoản khác.");
        setOrder(null);
        return;
      }
      const oData = orderSchema.parse(await oResp.json());
      setOrder(oData);
      if (oData.payment_mode !== "sepay_demo") {
        const sResp = await fetch(`/api/customer?resource=commerce&action=simulations&id=${orderId}`, {
          cache: "no-store",
          headers: { "X-Adora-Expected-Customer": user.id },
        });
        if (sResp.ok) setHistory((await sResp.json()) as SimulationHistory);
      }
      if (oData.status === "paid_demo") {
        router.replace(`/checkout/${orderId}/complete`);
      }
    } catch {
      setErrorMsg("Không thể tải trạng thái đơn hàng.");
    } finally {
      setLoading(false);
    }
  }, [orderId, router]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadOrder();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadOrder]);

  const reloadSession = useCallback(() => {
    void loadOrder().then(() => setStreamGeneration(previous => previous + 1));
  }, [loadOrder]);

  const handleRunSimulation = async () => {
    if (!customer || !order || !confirmSim || processing) return;
    setProcessing(true);
    setErrorMsg("");
    setStatusMsg("Đang khởi tạo phiên thanh toán mô phỏng nội bộ…");
    try {
      const key = `v2sim_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
      const initResp = await fetch(
        `/api/customer?resource=commerce&action=simulations&id=${order.id}`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Adora-Expected-Customer": customer.id,
          },
          body: JSON.stringify({
            outcome: selectedOutcome,
            idempotency_key: key,
            confirm_simulation: true,
          }),
        },
      );
      if (!initResp.ok) {
        throw new Error("Không khởi tạo được phiên thanh toán mô phỏng.");
      }
      const attempt = (await initResp.json()) as SimulationAttempt;
      if (!attempt.event_token) {
        throw new Error("Thiếu mã xác thực sự kiện mô phỏng.");
      }

      setStatusMsg("Đang đối chiếu kết quả thanh toán mô phỏng với máy chủ…");
      const completeResp = await fetch(
        `/api/customer?resource=commerce&action=complete-simulation&id=${attempt.id}`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Adora-Expected-Customer": customer.id,
          },
          body: JSON.stringify({ event_token: attempt.event_token }),
        },
      );
      if (!completeResp.ok) {
        throw new Error("Hoàn tất đối chiếu mô phỏng thất bại.");
      }
      const completed = (await completeResp.json()) as SimulationAttempt;
      if (completed.status === "succeeded_demo") {
        setStatusMsg("Thanh toán mô phỏng thành công! Đang mở Hồ sơ Travel Dossier…");
        router.push(`/checkout/${order.id}/complete`);
      } else {
        setConfirmSim(false);
        setStatusMsg("");
        setErrorMsg(
          `Giao dịch mô phỏng bị từ chối (trạng thái “${completed.status}”). Bạn có thể chọn “Thanh toán thành công (Demo)” để thử lại ngay trên đơn này.`,
        );
        await loadOrder(true);
      }
    } catch (err) {
      setStatusMsg("");
      setErrorMsg(err instanceof Error ? err.message : "Thanh toán mô phỏng gặp lỗi.");
    } finally {
      setProcessing(false);
    }
  };

  const handleCancelOrder = async () => {
    if (!customer || !order || processing) return;
    setProcessing(true);
    setErrorMsg("");
    try {
      const resp = await fetch(`/api/customer?resource=commerce&action=cancel&id=${order.id}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Adora-Expected-Customer": customer.id,
        },
        body: "{}",
      });
      if (!resp.ok) throw new Error("Không thể huỷ đơn hàng ở trạng thái hiện tại.");
      await loadOrder();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Huỷ đơn thất bại.");
    } finally {
      setProcessing(false);
    }
  };

  if (order?.payment_mode === "sepay_demo" && customer) {
    return (
      <div className="v2j-page">
        <SiteHeader tone="solid" current="journey" />
        <main id="main-content" className="v2j-container py-12 sm:py-16">
          <p className="v2j-eyebrow v2j-eyebrow--sage">Đơn hàng {order.id.slice(0, 8).toUpperCase()}</p>
          <VietqrPayment key={`${order.id}:${customer.id}:${streamGeneration}`} orderId={order.id} owner={customer.id} onExpired={reloadSession} />
        </main>
        <SiteFooter />
      </div>
    );
  }

  return (
    <div className="v2j-page">
      <SiteHeader tone="solid" current="journey" />
      <main id="main-content" className="v2j-container py-12 sm:py-16" data-v2j-checkout-order>
        <div className="v2j-steps-bar">
          <div className="v2j-step-item" data-state="done">
            <span className="v2j-step-num">1</span>
            <span>Hành trình đã lưu</span>
          </div>
          <div className="v2j-step-item" data-state="done">
            <span className="v2j-step-num">2</span>
            <span>Báo giá & Đơn hàng</span>
          </div>
          <div className="v2j-step-item" data-state="active">
            <span className="v2j-step-num">3</span>
            <span>Thanh toán Demo</span>
          </div>
          <div className="v2j-step-item" data-state="pending">
            <span className="v2j-step-num">4</span>
            <span>Travel Dossier</span>
          </div>
        </div>

        <div className="mt-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="v2j-eyebrow v2j-eyebrow--sage">Thanh toán Mô phỏng Nội bộ</p>
            <h1 className="v2j-serif mt-2 text-[clamp(2.2rem,4.8vw,3.6rem)] leading-[1.0]">
              Hoàn tất đơn dịch vụ ADORA.
            </h1>
          </div>
          <span className="v2j-pill v2j-pill--discovery">
            DEMO / TEST TRANSACTION — NO REAL PAYMENT
          </span>
        </div>

        {statusMsg ? (
          <div className="v2j-alert v2j-alert--success mt-6" role="status" data-v2j-sim-status>
            {statusMsg}
          </div>
        ) : null}
        {errorMsg ? (
          <div className="v2j-alert v2j-alert--error mt-6" role="alert" data-v2j-sim-error>
            {errorMsg}
          </div>
        ) : null}

        {loading ? (
          <div className="v2j-dossier-card v2j-dossier-card--ivory mt-8">
            <p className="text-sm text-[var(--v2j-ink-muted)]">Đang tải thông tin đơn hàng…</p>
          </div>
        ) : !order ? (
          <div className="v2j-dossier-card mt-8">
            <p className="text-sm text-[var(--v2j-ink-muted)]">
              {errorMsg || "Đơn hàng không tồn tại hoặc bạn cần đăng nhập bằng tài khoản sở hữu đơn."}
            </p>
            <Link href="/journey" className="v2j-btn-primary mt-4">
              Quay lại Hành trình
            </Link>
          </div>
        ) : (
          <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1.35fr)_minmax(19rem,0.85fr)]">
            <section className="v2j-dossier-card v2j-panel-enter">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="v2j-eyebrow v2j-eyebrow--sage">Mã đơn tham chiếu</span>
                <span className="v2j-pill" data-v2j-order-status={order.status}>
                  {order.status === "pending_payment"
                    ? "Chờ thanh toán mô phỏng"
                    : order.status === "paid_demo"
                      ? "Đã thanh toán (DEMO)"
                      : "Đã huỷ"}
                </span>
              </div>
              <p className="mt-2 font-mono text-xs text-[var(--v2j-ink-muted)]" data-v2j-order-id>
                {order.id}
              </p>

              <div className="mt-5 grid gap-3 border-y border-[var(--v2j-hairline)] py-4 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <span>Dịch vụ</span>
                  <strong>{order.service_snapshot.name}</strong>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span>Số tiền thanh toán mô phỏng</span>
                  <span className="v2j-serif text-3xl font-bold text-[var(--v2j-forest)]">
                    {formatVnd(order.amount_vnd)}
                  </span>
                </div>
              </div>

              {order.status === "pending_payment" ? (
                <div className="mt-6 grid gap-4">
                  <fieldset className="grid gap-2.5">
                    <legend className="text-xs font-bold tracking-[0.14em] uppercase text-[#466057]">
                      Chọn kịch bản mô phỏng thanh toán
                    </legend>
                    <label className="flex cursor-pointer items-center gap-3 border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] p-3.5 text-sm">
                      <input
                        type="radio"
                        name="sim-outcome"
                        value="success"
                        checked={selectedOutcome === "success"}
                        onChange={() => setSelectedOutcome("success")}
                        data-v2j-outcome-success
                      />
                      <CheckCircle2 className="size-4 text-[#245a46]" aria-hidden="true" />
                      <span>
                        <strong>Thanh toán thành công (Demo)</strong> — xác nhận đơn và mở khoá Hồ sơ Travel Dossier PDF
                      </span>
                    </label>
                    <label className="flex cursor-pointer items-center gap-3 border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] p-3.5 text-sm">
                      <input
                        type="radio"
                        name="sim-outcome"
                        value="declined"
                        checked={selectedOutcome === "declined"}
                        onChange={() => setSelectedOutcome("declined")}
                        data-v2j-outcome-declined
                      />
                      <AlertTriangle className="size-4 text-[#9e3128]" aria-hidden="true" />
                      <span>
                        <strong>Mô phỏng giao dịch bị từ chối</strong> — kiểm tra trạng thái lỗi và thử lại an toàn
                      </span>
                    </label>
                  </fieldset>

                  <label className="flex items-start gap-3 text-sm leading-6">
                    <input
                      type="checkbox"
                      checked={confirmSim}
                      onChange={(e) => setConfirmSim(e.target.checked)}
                      data-v2j-sim-confirm
                      className="mt-1 size-4 accent-[var(--v2j-forest)]"
                    />
                    <span>
                      Tôi xác nhận chạy giao dịch mô phỏng nội bộ cho đơn <strong>{formatVnd(order.amount_vnd)}</strong> (không có thẻ thật hay cổng thanh toán bên ngoài).
                    </span>
                  </label>

                  <div className="flex flex-wrap gap-3 pt-2">
                    <button
                      type="button"
                      className="v2j-btn-primary"
                      disabled={!confirmSim || processing}
                      onClick={handleRunSimulation}
                      data-v2j-sim-submit
                    >
                      <CreditCard className="size-4" aria-hidden="true" />
                      {processing
                        ? "Đang xử lý mô phỏng…"
                        : selectedOutcome === "success"
                          ? "Xác nhận thanh toán Demo"
                          : "Chạy mô phỏng bị từ chối"}
                    </button>
                    <button
                      type="button"
                      className="v2j-btn-secondary"
                      disabled={processing}
                      onClick={handleCancelOrder}
                      data-v2j-cancel-order
                    >
                      <XCircle className="size-4" aria-hidden="true" />
                      Huỷ đơn
                    </button>
                  </div>
                </div>
              ) : order.status === "paid_demo" ? (
                <div className="mt-6">
                  <Link href={`/checkout/${order.id}/complete`} className="v2j-btn-gold">
                    Mở Hồ sơ Travel Dossier →
                  </Link>
                </div>
              ) : (
                <div className="mt-6">
                  <p className="text-sm text-[var(--v2j-ink-muted)]">
                    Đơn hàng này đã bị huỷ. Bạn có thể tạo đơn mới từ trang Checkout.
                  </p>
                  <Link href={`/checkout?journey=${order.journey_id}`} className="v2j-btn-primary mt-4">
                    <RefreshCw className="size-4" aria-hidden="true" />
                    Tạo lại báo giá
                  </Link>
                </div>
              )}
            </section>

            {/* Right Sidebar: Attempt Audit History */}
            <aside className="v2j-sidebar">
              <div className="v2j-dossier-card v2j-dossier-card--ivory">
                <p className="v2j-eyebrow v2j-eyebrow--sage">Lịch sử đối chiếu</p>
                {history && history.attempts.length > 0 ? (
                  <ul className="mt-3 grid gap-2 text-xs">
                    {history.attempts.map((a) => (
                      <li
                        key={a.id}
                        className="flex items-center justify-between border-b border-[var(--v2j-hairline)] pb-2"
                      >
                        <span>Kịch bản: {a.outcome}</span>
                        <span className="v2j-pill">{a.status}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2 text-xs text-[var(--v2j-ink-muted)]">
                    Chưa có lượt mô phỏng nào cho đơn hàng này.
                  </p>
                )}
              </div>
            </aside>
          </div>
        )}
      </main>
      <SiteFooter />
    </div>
  );
}

export default function CheckoutOrderPage() {
  return (
    <Suspense
      fallback={
        <div className="v2j-page">
          <SiteHeader tone="solid" current="journey" />
          <main className="v2j-shell" style={{ paddingTop: "3rem" }}>
            <div className="v2j-card">
              <p style={{ margin: 0, color: "var(--v2j-ink-soft)" }}>
                Đang tải trạng thái đơn hàng ADORA…
              </p>
            </div>
          </main>
          <SiteFooter />
        </div>
      }
    >
      <CheckoutOrderContent />
    </Suspense>
  );
}
