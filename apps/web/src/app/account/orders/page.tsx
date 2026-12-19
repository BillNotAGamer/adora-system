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
import { PAYMENT_STATE_VI } from "@/lib/payment-view";

const PAGE_SIZE = 10;

const STATUS_FILTERS = [
  { id: "all", label: "Tất cả" },
  { id: "paid_demo", label: "Hoàn tất (mô phỏng)" },
  { id: "pending_payment", label: "Chờ thanh toán" },
  { id: "expired", label: "Đã hết hạn" },
  { id: "paid", label: "Đã nhận VietQR" },
  { id: "manual_review", label: "Đang đối soát" },
  { id: "cancelled", label: "Đã hủy" },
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
      if (!resp.ok) throw new Error("Không thể tải đơn hàng.");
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

  const copyId = async (orderId: string) => {
    try {
      await navigator.clipboard.writeText(orderId);
      setStatusMsg("Đã sao chép mã đơn.");
    } catch {
      setErrorMsg("Chưa sao chép được. Hãy chọn mã đơn và sao chép trực tiếp.");
    }
  };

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
      if (!resp.ok) throw new Error("Không thể hủy đơn này (đơn có thể đã hoàn tất hoặc đã hủy).");
      setCancelTargetId(null);
      setStatusMsg("Đã hủy đơn đang chờ thanh toán.");
      await fetchOrders();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Hủy đơn thất bại.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="grid gap-5" data-v2a-orders-page>
      <div className="v2a-banner v2a-banner--info">
        Đơn có nhãn <strong>VietQR</strong> thu phí dịch vụ ADORA bằng tiền thật. Đơn có nhãn <strong>Mô phỏng</strong> là đơn cũ, không thu tiền. Không đơn nào gồm đặt phòng, vé máy bay hay hóa đơn thuế.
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
          <p className="text-sm text-[var(--v2a-ink-muted)]">Đang tải đơn hàng…</p>
        </section>
      ) : !page || page.items.length === 0 ? (
        <section className="v2a-surface v2a-surface--white py-10 text-center" data-v2a-orders-empty>
          <Receipt className="mx-auto size-8 text-[var(--v2a-gold)]" aria-hidden="true" />
          <h2 className="v2a-serif mt-3 text-2xl">Chưa có đơn hàng</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-[var(--v2a-ink-muted)]">
            Khi bạn xác nhận báo giá cho một hành trình đã lưu, đơn hàng sẽ xuất hiện tại đây.
          </p>
        </section>
      ) : (
        <div className="grid gap-4">
          {page.items.map((ord) => {
            const real = Boolean(ord.payment_mode && ord.payment_mode !== "simulated");
            const transferred = ord.transferred_amount ?? 0;
            return (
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
                          : ord.status === "pending_payment" && ord.payment_state !== "expired"
                            ? "v2a-pill--pending"
                            : ""
                      }`}
                    >
                      {real && ord.payment_state ? PAYMENT_STATE_VI[ord.payment_state] : ORDER_STATUS_VI[ord.status] ?? ord.status}
                    </span>
                    <span className="v2a-pill">{ord.payment_mode === "sepay_commercial" ? "VietQR" : ord.payment_mode === "sepay_demo" ? "VietQR thử nghiệm" : "Mô phỏng"}</span>
                  </div>
                  <h2 className="v2a-serif mt-2 text-2xl text-[var(--v2a-ink)]">
                    {ord.journey_title}
                  </h2>
                  <p className="mt-1 text-xs text-[var(--v2a-ink-muted)]">
                    {ord.destination_label} · Phiên bản hành trình #{ord.journey_revision} · Tạo lúc {formatViDateTime(ord.created_at)}
                  </p>
                  <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-[var(--v2a-ink-muted)]">
                    <span>Mã đơn <code className="break-all">{ord.id}</code></span>
                    <button type="button" className="v2a-btn-outline v2a-btn-sm" onClick={() => void copyId(ord.id)}>Sao chép</button>
                  </p>
                  {real && transferred > 0 && transferred !== (ord.received_amount ?? 0) ? (
                    <p className="mt-1 text-sm">Ngân hàng báo đã nhận {formatVndAmount(transferred)} cho đơn này.</p>
                  ) : null}
                  {ord.refunded_amount ? <p className="mt-1 text-sm">ADORA đã ghi nhận hoàn {formatVndAmount(ord.refunded_amount)}.</p> : null}
                  {ord.payment_state === "expired" ? <p className="mt-1 text-sm">Hạn chuyển khoản là {formatViDateTime(ord.payment_expires_at)}. Đừng chuyển tiền cho đơn này nữa.</p> : null}
                </div>

                <div className="text-right">
                  <p className="v2a-serif text-2xl text-[var(--v2a-ink)]" data-v2a-order-amount>
                    {formatVndAmount(ord.status === "paid" ? (ord.received_amount ?? ord.amount_vnd) : (ord.charge_amount ?? ord.amount_vnd))}
                  </p>
                  <p className="text-[0.7rem] uppercase tracking-[0.08em] text-[var(--v2a-ink-muted)]">
                    {real ? (ord.status === "paid" ? "Số tiền thực nhận" : ord.payment_state === "pending" ? "Số tiền phải trả" : "Phí của đơn") : "Mô phỏng · không thu tiền thật"}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--v2a-hairline)] pt-3">
                <span className="text-xs text-[var(--v2a-ink-muted)]">{ord.service_name}</span>
                <div className="flex flex-wrap gap-2">
                  {real ? (
                    <Link href={`/checkout/${ord.id}`} className="v2a-btn-gold v2a-btn-sm">
                      Xem giao dịch VietQR <ArrowUpRight className="size-3.5" aria-hidden="true" />
                    </Link>
                  ) : ord.status === "pending_payment" ? (
                    <>
                      <Link href={`/checkout/${ord.id}`} className="v2a-btn-gold v2a-btn-sm">
                        Xem đơn mô phỏng
                        <ArrowUpRight className="size-3.5" aria-hidden="true" />
                      </Link>
                      <button
                        type="button"
                        className="v2a-btn-danger v2a-btn-sm"
                        onClick={() => setCancelTargetId(cancelTargetId === ord.id ? null : ord.id)}
                      >
                        <Ban className="size-3.5" aria-hidden="true" />
                        Hủy đơn
                      </button>
                    </>
                  ) : null}

                  {ord.status === "paid_demo" || ord.status === "paid" ? (
                    <>
                      <Link
                        href={`/checkout/${ord.id}/complete`}
                        className="v2a-btn-primary v2a-btn-sm"
                        data-v2a-order-complete-link
                      >
                        <FileText className="size-3.5" aria-hidden="true" />
                        Xem hồ sơ hành trình
                      </Link>
                      <Link href="/account/documents" className="v2a-btn-outline v2a-btn-sm">
                        Xem tài liệu
                      </Link>
                    </>
                  ) : null}
                </div>
              </div>

              {cancelTargetId === ord.id ? (
                <div className="v2a-banner v2a-banner--warn flex flex-wrap items-center justify-between gap-3">
                  <span>Hủy đơn mô phỏng đang chờ thanh toán này?</span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={busyId === ord.id}
                      onClick={() => void handleCancelOrder(ord.id)}
                      className="v2a-btn-danger v2a-btn-sm"
                    >
                      Xác nhận hủy đơn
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
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function AccountOrdersPage() {
  return (
    <AccountShell
      section="orders"
      title="Đơn hàng"
      subtitle="Xem trạng thái đơn, thanh toán đơn đang chờ hoặc mở hồ sơ hành trình."
    >
      {(customer) => <OrdersContent customer={customer} />}
    </AccountShell>
  );
}
