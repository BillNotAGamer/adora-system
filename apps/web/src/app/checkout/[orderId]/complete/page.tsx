"use client";

import { CheckCircle2, Download, FileCheck2, Sparkles } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import "@/components/journey/v2-journey.css";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { formatVnd } from "@/lib/concierge-v2";
import { sessionSchema, type Customer } from "@/lib/customer-contract";
import { travelDate } from "@/lib/travel-presentation";

interface OrderView {
  id: string;
  journey_id: string;
  journey_revision: number;
  amount_vnd: number;
  status: "pending_payment" | "cancelled" | "paid_demo";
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

  const [customer, setCustomer] = useState<Customer | null>(null);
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
        const authResp = await fetch("/api/customer", { cache: "no-store" });
        if (!authResp.ok) return;
        const parsed = sessionSchema.parse(await authResp.json());
        if (!parsed.user || !active) return;
        setCustomer(parsed.user);

        const [oResp, sResp] = await Promise.all([
          fetch(`/api/customer?resource=commerce&action=orders&id=${orderId}`, {
            cache: "no-store",
            headers: { "X-Adora-Expected-Customer": parsed.user.id },
          }),
          fetch(`/api/customer?resource=commerce&action=simulations&id=${orderId}`, {
            cache: "no-store",
            headers: { "X-Adora-Expected-Customer": parsed.user.id },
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
        if (active) setErrorMsg("Chưa thể tải Hồ sơ Travel Dossier.");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [orderId]);

  const downloadPdf = async (action: "travel-pack" | "receipt", targetId: string, filename: string) => {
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
        throw new Error("Không thể tải tài liệu PDF từ máy chủ ADORA.");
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
        setStatusMsg("Đã tải Hồ sơ Travel Dossier (PDF bất biến). Mọi lần tải lại đều trùng khớp từng byte.");
      } else {
        setStatusMsg("Đã tải biên nhận giao dịch mô phỏng (PDF).");
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Tải PDF thất bại.");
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
            <span>Thanh toán Demo</span>
          </div>
          <div className="v2j-step-item" data-state="active">
            <span className="v2j-step-num">4</span>
            <span>Travel Dossier</span>
          </div>
        </div>

        {loading ? (
          <div className="v2j-dossier-card v2j-dossier-card--ivory mt-8">
            <p className="text-sm text-[var(--v2j-ink-muted)]">Đang mở Hồ sơ Travel Dossier…</p>
          </div>
        ) : !order || order.status !== "paid_demo" ? (
          <div className="v2j-dossier-card mt-8">
            <p className="v2j-eyebrow">Chưa hoàn tất thanh toán mô phỏng</p>
            <p className="mt-2 text-sm text-[var(--v2j-ink-muted)]">
              Đơn hàng này chưa đạt trạng thái <code>paid_demo</code> hoặc thuộc tài khoản khác.
            </p>
            <Link href={`/checkout/${orderId}`} className="v2j-btn-primary mt-4">
              Quay lại trang Thanh toán
            </Link>
          </div>
        ) : (
          <div className="v2j-panel-enter mt-8 grid gap-8">
            {/* Luxury Travel Dossier Reveal Hero Card */}
            <section className="v2j-dossier-card v2j-dossier-card--obsidian p-8 sm:p-12">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="inline-flex items-center gap-2 text-xs font-bold tracking-[0.18em] uppercase text-[var(--v2j-gold-bright)]">
                  <CheckCircle2 className="size-4" aria-hidden="true" />
                  Đơn hàng mô phỏng đã hoàn tất · paid_demo
                </span>
                <span className="v2j-pill v2j-pill--dark">
                  DEMO — NOT A TAX INVOICE · NOT VALID FOR TRAVEL
                </span>
              </div>

              <h1 className="v2j-serif mt-4 text-[clamp(2.4rem,5.5vw,4.4rem)] leading-[0.98] text-[#f9f6f0]">
                Hồ sơ Travel Dossier của bạn đã sẵn sàng.
              </h1>
              <p className="mt-3 max-w-2xl text-sm leading-7 text-[#cfc8ba]">
                Tài liệu PDF được đóng băng từ bản chụp bất biến của đơn dịch vụ{" "}
                <strong>{order.service_snapshot.name}</strong> ({formatVnd(order.amount_vnd)} · mô phỏng) và phiên bản hành trình #{order.journey_revision}.
              </p>

              <div className="mt-6 grid gap-3 border-y border-white/15 py-5 text-xs text-[#dfd7c8] sm:grid-cols-3">
                <div>
                  <span className="block text-[0.65rem] tracking-[0.16em] uppercase text-[#a8a092]">
                    Mã đơn tham chiếu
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
                    Trạng thái lưu trữ
                  </span>
                  <strong className="mt-1 block">Bất biến · Chỉ chủ tài khoản tải được</strong>
                </div>
              </div>

              <div className="mt-7 flex flex-wrap gap-3">
                <button
                  type="button"
                  className="v2j-btn-gold"
                  disabled={downloading}
                  data-v2j-download-dossier
                  onClick={() =>
                    void downloadPdf(
                      "travel-pack",
                      order.id,
                      `ADORA-Travel-Pack-DEMO-${order.id}.pdf`,
                    )
                  }
                >
                  <Download className="size-4" aria-hidden="true" />
                  {downloading ? "Đang tải PDF…" : "Tải Travel Dossier (PDF)"}
                </button>
                {receiptSimId ? (
                  <button
                    type="button"
                    className="v2j-btn-ghost"
                    disabled={downloading}
                    data-v2j-download-receipt
                    onClick={() =>
                      void downloadPdf("receipt", receiptSimId, `adora-demo-${receiptSimId}.pdf`)
                    }
                  >
                    <FileCheck2 className="size-4" aria-hidden="true" />
                    Tải biên nhận Demo (PDF)
                  </button>
                ) : null}
                <Link href="/journey" className="v2j-btn-ghost">
                  <Sparkles className="size-4" aria-hidden="true" />
                  Quay lại Hành trình của tôi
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
                  SHA-256: {dossierHash} ({dossierBytes?.toLocaleString("vi-VN")} bytes · Cache-Control: no-store)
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
                Đang mở Hồ sơ Hành trình hoàn tất…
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
