"use client";

import { CheckCircle2, Download, FileCheck2, FileText, Sparkles } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import "@/components/journey/v2-journey.css";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { loadCustomerSession, type CustomerSessionUser } from "@/lib/account-client";
import { completionView, type CompletionReceipt } from "@/lib/checkout-completion";
import { travelDate } from "@/lib/travel-presentation";

interface OrderView {
  id: string;
  journey_id: string;
  journey_revision: number;
  amount_vnd: number;
  status: "pending_payment" | "cancelled" | "paid_demo" | "paid" | "manual_review";
  payment_mode?: "simulated" | "sepay_demo" | "sepay_commercial";
  received_amount?: number | null;
  created_at: string;
  updated_at: string;
  service_snapshot: {
    name: string;
    description: string;
  };
}

interface SimulationHistory {
  attempts: Array<{
    id: string;
    status: string;
    receipt_available: boolean;
  }>;
  order_status: string;
  reconciled: boolean;
}

function CheckoutCompleteContent() {
  const params = useParams<{ orderId: string }>();
  const orderId = params.orderId;

  const [customer, setCustomer] = useState<CustomerSessionUser | null>(null);
  const [order, setOrder] = useState<OrderView | null>(null);
  const [receiptSimId, setReceiptSimId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [dossierHash, setDossierHash] = useState<string | null>(null);
  const [dossierBytes, setDossierBytes] = useState<number | null>(null);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const user = await loadCustomerSession();
        if (!user || !active) return;
        setCustomer(user);

        const [oResp, sResp] = await Promise.all([
          fetch(`/api/customer?resource=commerce&action=orders&id=${orderId}`, {
            cache: "no-store",
            headers: { "X-Adora-Expected-Customer": user.id },
          }),
          fetch(`/api/customer?resource=commerce&action=simulations&id=${orderId}`, {
            cache: "no-store",
            headers: { "X-Adora-Expected-Customer": user.id },
          }),
        ]);
        if (oResp.ok && active) {
          setOrder((await oResp.json()) as OrderView);
        }
        if (sResp.ok && active) {
          const hist = (await sResp.json()) as SimulationHistory;
          const okAttempt = hist.attempts.find((a) => a.receipt_available);
          if (okAttempt) setReceiptSimId(okAttempt.id);
        }
      } catch {
        if (active) setErrorMsg("Chưa tải được hồ sơ hành trình.");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [orderId]);

  const view = order ? completionView(order, order.amount_vnd, receiptSimId) : null;
  const receipt = view?.receipt ?? null;

  const downloadPdf = async (
    action: "travel-pack" | CompletionReceipt["action"],
    targetId: string,
    filename: string,
  ) => {
    if (!customer || downloading) return;
    setDownloading(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      const resp = await fetch(`/api/customer?resource=commerce&action=${action}&id=${targetId}`, {
        cache: "no-store",
        headers: { "X-Adora-Expected-Customer": customer.id },
      });
      if (!resp.ok) {
        throw new Error("Chưa tải được tệp PDF. Vui lòng thử lại.");
      }
      const bytes = await resp.arrayBuffer();
      const digestBuf = await crypto.subtle.digest("SHA-256", bytes);
      const hex = Array.from(new Uint8Array(digestBuf))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("");

      const blob = new Blob([bytes], { type: "application/pdf" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);

      if (action === "travel-pack") {
        setDossierHash(hex);
        setDossierBytes(bytes.byteLength);
        setStatusMsg("Đã tải hồ sơ hành trình (PDF).");
      } else {
        setStatusMsg(receipt?.downloadedMessage ?? "Đã tải biên nhận (PDF).");
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Chưa tải được tệp PDF.");
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="v2j-page">
      <SiteHeader tone="solid" current="journey" />
      <main id="main-content" className="v2j-container py-12 sm:py-16" data-v2j-checkout-complete>
        <div className="v2j-steps-bar">
          <div className="v2j-step-item" data-state="done">
            <span className="v2j-step-num">1</span>
            <span>Hành trình đã lưu</span>
          </div>
          <div className="v2j-step-item" data-state="done">
            <span className="v2j-step-num">2</span>
            <span>Báo giá & Đơn hàng</span>
          </div>
          <div className="v2j-step-item" data-state="done">
            <span className="v2j-step-num">3</span>
            <span>{view?.paymentStepLabel ?? "Thanh toán"}</span>
          </div>
          <div className="v2j-step-item" data-state="active">
            <span className="v2j-step-num">4</span>
            <span>Hồ sơ hành trình</span>
          </div>
        </div>

        {loading ? (
          <div className="v2j-dossier-card v2j-dossier-card--ivory mt-8">
            <p className="text-sm text-[var(--v2j-ink-muted)]">Đang mở hồ sơ hành trình…</p>
          </div>
        ) : !order || !view ? (
          <div className="v2j-dossier-card mt-8">
            <p className="v2j-eyebrow">Chưa hoàn tất thanh toán</p>
            <p className="mt-2 text-sm text-[var(--v2j-ink-muted)]">
              Đơn hàng chưa hoàn tất hoặc không thuộc tài khoản này.
            </p>
            <Link href={`/checkout/${orderId}`} className="v2j-btn-primary mt-4">
              Quay lại thanh toán
            </Link>
          </div>
        ) : (
          <div className="v2j-panel-enter mt-8 grid gap-8">
            {/* Travel Dossier hero card */}
            <section className="v2j-dossier-card v2j-dossier-card--obsidian p-8 sm:p-12">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="inline-flex items-center gap-2 text-xs font-bold tracking-[0.18em] uppercase text-[var(--v2j-gold-bright)]">
                  <CheckCircle2 className="size-4" aria-hidden="true" />
                  {view.eyebrow}
                </span>
                <span className="v2j-pill v2j-pill--dark">
                  {view.disclosure}
                </span>
              </div>

              <h1 className="v2j-serif mt-4 text-[clamp(2.4rem,5.5vw,4.4rem)] leading-[0.98] text-[#f9f6f0]">
                Hồ sơ hành trình đã sẵn sàng.
              </h1>
              <p className="mt-3 max-w-2xl text-sm leading-7 text-[#cfc8ba]">
                Tệp PDF giữ nguyên nội dung tại thời điểm đặt:{" "}
                <strong>{order.service_snapshot.name}</strong> ({view.paymentSummary}), hành trình phiên bản #{order.journey_revision}.
              </p>

              <div className="mt-6 grid gap-3 border-y border-white/15 py-5 text-xs text-[#dfd7c8] sm:grid-cols-3">
                <div>
                  <span className="block text-[0.65rem] tracking-[0.16em] uppercase text-[#a8a092]">
                    Mã đơn
                  </span>
                  <code className="mt-1 block" data-v2j-complete-order-id>
                    {order.id}
                  </code>
                </div>
                <div>
                  <span className="block text-[0.65rem] tracking-[0.16em] uppercase text-[#a8a092]">
                    Ngày xác nhận
                  </span>
                  <strong className="mt-1 block">{travelDate(order.updated_at.slice(0, 10))}</strong>
                </div>
                <div>
                  <span className="block text-[0.65rem] tracking-[0.16em] uppercase text-[#a8a092]">
                    Quyền tải
                  </span>
                  <strong className="mt-1 block">Chỉ chủ tài khoản</strong>
                </div>
              </div>

              <div className="mt-7 flex flex-wrap gap-3">
                <button
                  type="button"
                  className="v2j-btn-gold"
                  disabled={downloading}
                  data-v2j-download-dossier
                  onClick={() =>
                    void downloadPdf("travel-pack", order.id, view.dossierFilename)
                  }
                >
                  <Download className="size-4" aria-hidden="true" />
                  {downloading ? "Đang tải PDF…" : "Tải hồ sơ (PDF)"}
                </button>
                {receipt ? (
                  <button
                    type="button"
                    className="v2j-btn-ghost"
                    disabled={downloading}
                    data-v2j-download-receipt
                    onClick={() =>
                      void downloadPdf(receipt.action, receipt.targetId, receipt.filename)
                    }
                  >
                    <FileCheck2 className="size-4" aria-hidden="true" />
                    {receipt.buttonLabel}
                  </button>
                ) : null}
                <Link href="/account/documents" className="v2j-btn-ghost">
                  <FileText className="size-4" aria-hidden="true" />
                  Xem tài liệu & biên nhận
                </Link>
                <Link href="/journey" className="v2j-btn-ghost">
                  <Sparkles className="size-4" aria-hidden="true" />
                  Mở Không gian hành trình
                </Link>
              </div>

              {statusMsg ? (
                <p
                  className="mt-4 text-xs leading-6 text-[#b9e1ce]"
                  role="status"
                  data-v2j-dossier-status
                >
                  {statusMsg}
                </p>
              ) : null}
              {dossierHash ? (
                <p
                  className="mt-2 font-mono text-[0.72rem] text-[#cfc8ba]"
                  data-v2j-dossier-sha256={dossierHash}
                >
                  Mã kiểm tra tệp: {dossierHash} ({dossierBytes?.toLocaleString("vi-VN")} byte)
                </p>
              ) : null}
              {errorMsg ? (
                <p className="mt-4 text-xs text-[#f4b4ae]" role="alert">
                  {errorMsg}
                </p>
              ) : null}
            </section>
          </div>
        )}
      </main>
      <SiteFooter />
    </div>
  );
}

export default function CheckoutCompletePage() {
  return (
    <Suspense
      fallback={
        <div className="v2j-page">
          <SiteHeader tone="solid" current="journey" />
          <main className="v2j-shell" style={{ paddingTop: "3rem" }}>
            <div className="v2j-card">
              <p style={{ margin: 0, color: "var(--v2j-ink-soft)" }}>
                Đang mở hồ sơ hành trình…
              </p>
            </div>
          </main>
          <SiteFooter />
        </div>
      }
    >
      <CheckoutCompleteContent />
    </Suspense>
  );
}
