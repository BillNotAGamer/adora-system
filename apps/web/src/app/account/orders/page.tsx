"use client";

import { ArrowUpRight, Ban, FileText, Receipt } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { AccountShell } from "@/components/account/account-shell";
import {
  ORDER_STATUS_VI,
  formatViDateTime,
  formatVndAmount,
  type AccountOrdersPageDto,
  type CustomerSessionUser,
} from "@/lib/account-client";

const PAGE_SIZE = 10;

const STATUS_FILTERS = [
  { id: "all", label: "Tất cả" },
  { id: "paid_demo", label: "Đã hoàn tất (Demo)" },
  { id: "pending_payment", label: "Chờ thanh toán" },
  { id: "paid", label: "Đã nhận VietQR" },
  { id: "manual_review", label: "Đang đối soát" },
  { id: "cancelled", label: "Đã huỷ" },
] as const;

function OrdersContent({ customer }: Readonly<{ customer: CustomerSessionUser }>) {
  const [page, setPage] = useState<AccountOrdersPageDto | null>(null);
  const [statusFilter, setStatusFilter] = useState<(typeof STATUS_FILTERS)[number]["id"]>("all");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [cancelTargetId, setCancelTargetId] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const fetchOrders = useCallback(async () => {
    setLoading(true);
    setErrorMsg("");
    try {
      const qs = new URLSearchParams({
        section: "orders",
        status: statusFilter,
        limit: String(PAGE_SIZE),
        offset: String(offset),
      });
      const resp = await fetch(`/api/customer/account?${qs.toString()}`, {
        cache: "no-store",
        headers: { "X-Adora-Expected-Customer": customer.id },
      });
      if (!resp.ok) throw new Error("Không thể tải lịch sử đơn dịch vụ mô phỏng.");
      setPage((await resp.json()) as AccountOrdersPageDto);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Đã có lỗi xảy ra.");
    } finally {
      setLoading(false);
    }
  }, [customer.id, offset, statusFilter]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void fetchOrders();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [fetchOrders]);

  const handleCancelOrder = async (orderId: string) => {
    setBusyId(orderId);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const resp = await fetch(`/api/customer?resource=commerce&action=cancel&id=${orderId}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Adora-Expected-Customer": customer.id,
        },
        body: "{}",
      });
      if (!resp.ok) throw new Error("Không thể huỷ đơn này (có thể đơn đã hoàn tất hoặc đã huỷ).");
      setCancelTargetId(null);
      setStatusMsg("Đã huỷ đơn dịch vụ đang chờ thanh toán.");
      await fetchOrders();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Huỷ đơn thất bại.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="grid gap-5" data-v2a-orders-page>
      <div className="v2a-banner v2a-banner--info">
        <strong>Lưu ý phạm vi:</strong> Tất cả đơn tại đây là <strong>Đơn dịch vụ mô phỏng ADORA (DEMO — KHÔNG THU TIỀN THẬT)</strong>. Đơn không đại diện cho đặt phòng khách sạn, vé máy bay hay cam kết nhà cung cấp bên thứ ba.
      </div>

      <div className="flex flex-wrap gap-2" role="group" aria-label="Lọc trạng thái đơn hàng">
        {STATUS_FILTERS.map((f) => (
          <button
            key={f.id}
            type="button"
            className="v2a-chip-btn"
            data-active={statusFilter === f.id}
            onClick={() => {
              setStatusFilter(f.id);
              setOffset(0);
            }}
          >
            {f.label}
          </button>
        ))}
      </div>

      {statusMsg ? (
        <div className="v2a-banner v2a-banner--success" role="status">
          {statusMsg}
        </div>
      ) : null}
      {errorMsg ? (
        <div className="v2a-banner v2a-banner--error" role="alert">
          {errorMsg}
        </div>
      ) : null}

      {loading ? (
        <section className="v2a-surface" aria-busy="true">
          <p className="text-sm text-[var(--v2a-ink-muted)]">Đang tải lịch sử đơn dịch vụ…</p>
        </section>
      ) : !page || page.items.length === 0 ? (
        <section className="v2a-surface v2a-surface--white py-10 text-center" data-v2a-orders-empty>
          <Receipt className="mx-auto size-8 text-[var(--v2a-gold)]" aria-hidden="true" />
          <h2 className="v2a-serif mt-3 text-2xl">Chưa có đơn dịch vụ mô phỏng nào</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-[var(--v2a-ink-muted)]">
            Khi bạn xác nhận tạo báo giá và hoàn tất Checkout từ một Hành trình đã lưu, đơn dịch vụ sẽ xuất hiện tại đây.
          </p>
        </section>
      ) : (
        <div className="grid gap-4">
          {page.items.map((ord) => (
            <article
              key={ord.id}
              className="v2a-surface v2a-surface--white grid gap-3.5"
              data-v2a-order-card={ord.id}
              data-v2a-order-status={ord.status}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`v2a-pill ${
                        ord.status === "paid_demo" || ord.status === "paid"
                          ? "v2a-pill--verified"
                          : ord.status === "pending_payment"
                            ? "v2a-pill--pending"
                            : ""
                      }`}
                    >
                      {ORDER_STATUS_VI[ord.status] ?? ord.status}
                    </span>
                    <span className="v2a-pill">{ord.payment_mode === "sepay_commercial" ? "Dịch vụ ADORA · VietQR" : ord.payment_mode === "sepay_demo" ? "Trình diễn VietQR" : `DEMO · ${ord.service_sku}`}</span>
                  </div>
                  <h2 className="v2a-serif mt-2 text-2xl text-[var(--v2a-ink)]">
                    {ord.journey_title}
                  </h2>
                  <p className="mt-1 text-xs text-[var(--v2a-ink-muted)]">
                    {ord.destination_label} · Phiên bản hành trình #{ord.journey_revision} · Mã đơn{" "}
                    <code>{ord.id.slice(0, 8)}</code> · Tạo lúc {formatViDateTime(ord.created_at)}
                  </p>
                </div>

                <div className="text-right">
                  <p className="v2a-serif text-2xl text-[var(--v2a-ink)]" data-v2a-order-amount>
                    {formatVndAmount(ord.status === "paid" ? (ord.received_amount ?? ord.amount_vnd) : (ord.charge_amount ?? ord.amount_vnd))}
                  </p>
                  <p className="text-[0.7rem] uppercase tracking-[0.08em] text-[var(--v2a-ink-muted)]">
                    {ord.payment_mode && ord.payment_mode !== "simulated" ? (ord.status === "paid" ? "Số tiền thực nhận" : "Số tiền phải trả") : "Mô phỏng · không thu tiền thật"}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--v2a-hairline)] pt-3">
                <span className="text-xs text-[var(--v2a-ink-muted)]">{ord.service_name}</span>
                <div className="flex flex-wrap gap-2">
                  {ord.payment_mode && ord.payment_mode !== "simulated" ? (
                    <Link href={`/checkout/${ord.id}`} className="v2a-btn-gold v2a-btn-sm">
                      Xem giao dịch VietQR <ArrowUpRight className="size-3.5" aria-hidden="true" />
                    </Link>
                  ) : ord.status === "pending_payment" ? (
                    <>
                      <Link href={`/checkout/${ord.id}`} className="v2a-btn-gold v2a-btn-sm">
                        Tiếp tục thanh toán demo
                        <ArrowUpRight className="size-3.5" aria-hidden="true" />
                      </Link>
                      <button
                        type="button"
                        className="v2a-btn-danger v2a-btn-sm"
                        onClick={() => setCancelTargetId(cancelTargetId === ord.id ? null : ord.id)}
                      >
                        <Ban className="size-3.5" aria-hidden="true" />
                        Huỷ đơn
                      </button>
                    </>
                  ) : null}

                  {ord.status === "paid_demo" ? (
                    <>
                      <Link
                        href={`/checkout/${ord.id}/complete`}
                        className="v2a-btn-primary v2a-btn-sm"
                        data-v2a-order-complete-link
                      >
                        <FileText className="size-3.5" aria-hidden="true" />
                        Xem Travel Dossier
                      </Link>
                      <Link href="/account/documents" className="v2a-btn-outline v2a-btn-sm">
                        Thư viện PDF
                      </Link>
                    </>
                  ) : null}
                </div>
              </div>

              {cancelTargetId === ord.id ? (
                <div className="v2a-banner v2a-banner--warn flex flex-wrap items-center justify-between gap-3">
                  <span>Xác nhận huỷ đơn dịch vụ mô phỏng đang chờ thanh toán này?</span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={busyId === ord.id}
                      onClick={() => void handleCancelOrder(ord.id)}
                      className="v2a-btn-danger v2a-btn-sm"
                    >
                      Xác nhận huỷ đơn
                    </button>
                    <button
                      type="button"
                      onClick={() => setCancelTargetId(null)}
                      className="v2a-btn-outline v2a-btn-sm"
                    >
                      Giữ lại
                    </button>
                  </div>
                </div>
              ) : null}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

export default function AccountOrdersPage() {
  return (
    <AccountShell
      section="orders"
      title="Lịch sử Đơn dịch vụ Demo"
      subtitle="Theo dõi các đơn dịch vụ ADORA gắn với tài khoản, tiếp tục đơn đang chờ hoặc mở Hồ sơ Travel Dossier bất biến."
    >
      {(customer) => <OrdersContent customer={customer} />}
    </AccountShell>
  );
}
