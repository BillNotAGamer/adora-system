"use client";

import {
  ArrowRight,
  ArrowUpRight,
  Compass,
  FileText,
  Map,
  MessageSquare,
  Receipt,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { AccountShell } from "@/components/account/account-shell";
import { useConcierge } from "@/components/concierge/concierge-provider";
import {
  ORDER_STATUS_VI,
  formatViDateTime,
  formatVndAmount,
  type AccountOverviewDto,
  type CustomerSessionUser,
} from "@/lib/account-client";

function AccountOverviewContent({ customer }: Readonly<{ customer: CustomerSessionUser }>) {
  const { openWithContext } = useConcierge();
  const [overview, setOverview] = useState<AccountOverviewDto | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      setLoading(true);
      setErrorMsg("");
      void fetch("/api/customer/account?section=overview", {
        cache: "no-store",
        headers: { "X-Adora-Expected-Customer": customer.id },
      })
        .then(async (resp) => {
          if (!active) return;
          if (!resp.ok) throw new Error("Không thể tải tổng quan tài khoản.");
          setOverview((await resp.json()) as AccountOverviewDto);
        })
        .catch((err: unknown) => {
          if (active) setErrorMsg(err instanceof Error ? err.message : "Đã có lỗi xảy ra.");
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 0);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [customer.id]);

  if (loading) {
    return (
      <section className="v2a-surface" aria-busy="true">
        <p className="text-sm text-[var(--v2a-ink-muted)]">Đang tổng hợp hành trình và hồ sơ của bạn…</p>
      </section>
    );
  }

  if (errorMsg || !overview) {
    return (
      <div className="v2a-banner v2a-banner--error" role="alert">
        {errorMsg || "Không thể hiển thị tổng quan tài khoản lúc này."}
      </div>
    );
  }

  const isFreshMember =
    overview.counts.saved_journeys === 0 &&
    overview.counts.active_drafts === 0 &&
    overview.counts.conversations === 0 &&
    overview.counts.orders === 0;

  return (
    <div className="grid gap-6" data-v2a-overview-loaded>
      {/* Real Server-Backed Summary Counts */}
      <section className="v2a-stat-grid" aria-label="Tóm tắt dữ liệu tài khoản">
        <div className="v2a-stat-card">
          <span className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--v2a-ink-muted)]">
            Hành trình đã lưu
          </span>
          <span className="v2a-serif text-3xl text-[var(--v2a-ink)]" data-v2a-count-saved>
            {overview.counts.saved_journeys}
          </span>
          <span className="text-xs text-[var(--v2a-ink-muted)]">
            {overview.counts.active_drafts} bản nháp đang mở
          </span>
        </div>

        <div className="v2a-stat-card">
          <span className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--v2a-ink-muted)]">
            Hội thoại Concierge
          </span>
          <span className="v2a-serif text-3xl text-[var(--v2a-ink)]" data-v2a-count-conversations>
            {overview.counts.conversations}
          </span>
          <span className="text-xs text-[var(--v2a-ink-muted)]">Lưu trữ 30 ngày</span>
        </div>

        <div className="v2a-stat-card">
          <span className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--v2a-ink-muted)]">
            Đơn dịch vụ Demo
          </span>
          <span className="v2a-serif text-3xl text-[var(--v2a-ink)]" data-v2a-count-orders>
            {overview.counts.orders}
          </span>
          <span className="text-xs text-[var(--v2a-ink-muted)]">
            {overview.counts.paid_orders} đơn đã hoàn tất
          </span>
        </div>

        <div className="v2a-stat-card">
          <span className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--v2a-ink-muted)]">
            Hồ sơ & Chứng từ
          </span>
          <span className="v2a-serif text-3xl text-[var(--v2a-ink)]" data-v2a-count-documents>
            {overview.counts.documents}
          </span>
          <span className="text-xs text-[var(--v2a-ink-muted)]">Travel Dossier & biên nhận</span>
        </div>
      </section>

      {/* Intentional New Member Welcome OR Featured Active Journey */}
      {isFreshMember ? (
        <section className="v2a-surface v2a-surface--obsidian" data-v2a-empty-welcome>
          <p className="v2a-eyebrow">Chào mừng thành viên mới · {overview.profile.display_name}</p>
          <h2 className="v2a-serif mt-2 text-[clamp(1.6rem,3vw,2.35rem)] leading-[1.12] text-[#f6f2ea]">
            Không gian hành trình của bạn đã sẵn sàng.
          </h2>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-[#d8d0c2]">
            Bạn chưa có hành trình hay cuộc trò chuyện nào được lưu. Hãy bắt đầu bằng một cuộc trao đổi tự nhiên với ADORA Travel Concierge hoặc duyệt 170 điểm đến có nguồn trên khắp Việt Nam.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <button
              type="button"
              className="v2a-btn-gold"
              onClick={(e) => openWithContext(e.currentTarget)}
            >
              <Sparkles className="size-4" aria-hidden="true" />
              Bắt đầu trò chuyện cùng AI Concierge
            </button>
            <Link
              href="/destinations"
              className="inline-flex min-h-11 items-center gap-2 border border-white/30 px-5 text-xs font-semibold uppercase tracking-[0.08em] text-[#f4efe6] hover:bg-white hover:text-[#0d1411]"
            >
              <Compass className="size-4" aria-hidden="true" />
              Khám phá điểm đến
            </Link>
          </div>
        </section>
      ) : overview.featured_journey ? (
        <section className="v2a-surface v2a-surface--obsidian" data-v2a-featured-journey>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="v2a-eyebrow">Hành trình gần nhất</span>
            <span className="v2a-pill v2a-pill--obsidian border border-white/25">
              {overview.featured_journey.kind === "saved" ? "Hành trình đã lưu" : "Bản nháp đang mở"}
            </span>
          </div>
          <h2 className="v2a-serif mt-2.5 text-[clamp(1.5rem,2.8vw,2.2rem)] leading-[1.14] text-[#f6f2ea]">
            {overview.featured_journey.title}
          </h2>
          <p className="mt-2 text-sm text-[#d8d0c2]">
            {overview.featured_journey.destination_label}
            {overview.featured_journey.days ? ` · ${overview.featured_journey.days} ngày` : ""}
            {overview.featured_journey.stop_count > 0
              ? ` · ${overview.featured_journey.stop_count} điểm tham chiếu`
              : ""}{" "}
            · Cập nhật {formatViDateTime(overview.featured_journey.updated_at)}
          </p>
          <div className="mt-5 flex flex-wrap gap-3">
            {overview.featured_journey.can_open_workspace ? (
              <Link
                href={`/journey/${overview.featured_journey.id}`}
                className="v2a-btn-gold"
              >
                Tiếp tục Không gian Hành trình
                <ArrowRight className="size-4" aria-hidden="true" />
              </Link>
            ) : (
              <Link
                href={`/checkout?journey=${overview.featured_journey.id}`}
                className="v2a-btn-gold"
              >
                Mở Checkout Travel Dossier
                <ArrowUpRight className="size-4" aria-hidden="true" />
              </Link>
            )}
            <Link
              href="/account/journeys"
              className="inline-flex min-h-11 items-center gap-2 border border-white/30 px-4 text-xs font-semibold uppercase tracking-[0.08em] text-[#f4efe6] hover:bg-white hover:text-[#0d1411]"
            >
              Xem toàn bộ bộ sưu tập
            </Link>
          </div>
        </section>
      ) : null}

      {/* Two-Column Recent Activity */}
      <div className="v2a-card-grid">
        <section className="v2a-surface v2a-surface--white">
          <div className="flex items-center justify-between gap-2 border-b border-[var(--v2a-hairline)] pb-3">
            <h3 className="flex items-center gap-2 text-sm font-bold uppercase tracking-[0.08em]">
              <Map className="size-4 text-[var(--v2a-gold)]" aria-hidden="true" />
              Bộ sưu tập Hành trình
            </h3>
            <Link href="/account/journeys" className="text-xs font-semibold text-[var(--v2a-forest)] underline underline-offset-4">
              Xem tất cả
            </Link>
          </div>
          {overview.recent_journeys.length === 0 ? (
            <p className="mt-4 text-sm text-[var(--v2a-ink-muted)]">
              Chưa có hành trình đã lưu. Bạn có thể lưu bất kỳ lịch trình có nguồn nào từ Không gian Hành trình.
            </p>
          ) : (
            <ul className="mt-3 grid gap-3">
              {overview.recent_journeys.map((item) => (
                <li
                  key={item.id}
                  className="flex items-center justify-between gap-3 border-b border-[var(--v2a-hairline)] pb-3 last:border-b-0 last:pb-0"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-[var(--v2a-ink)]">{item.title}</p>
                    <p className="text-xs text-[var(--v2a-ink-muted)]">
                      {item.destination_label} · {item.kind === "saved" ? "Đã lưu" : "Bản nháp"} ·{" "}
                      {formatViDateTime(item.updated_at)}
                    </p>
                  </div>
                  <Link
                    href={item.can_open_workspace ? `/journey/${item.id}` : `/checkout?journey=${item.id}`}
                    className="v2a-btn-outline v2a-btn-sm shrink-0"
                  >
                    Mở
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="v2a-surface v2a-surface--white">
          <div className="flex items-center justify-between gap-2 border-b border-[var(--v2a-hairline)] pb-3">
            <h3 className="flex items-center gap-2 text-sm font-bold uppercase tracking-[0.08em]">
              <MessageSquare className="size-4 text-[var(--v2a-gold)]" aria-hidden="true" />
              Hội thoại AI gần đây
            </h3>
            <Link href="/account/conversations" className="text-xs font-semibold text-[var(--v2a-forest)] underline underline-offset-4">
              Xem tất cả
            </Link>
          </div>
          {overview.recent_conversations.length === 0 ? (
            <p className="mt-4 text-sm text-[var(--v2a-ink-muted)]">
              Chưa có hội thoại nào gắn với tài khoản. Hãy trò chuyện với AI Concierge để lên kế hoạch.
            </p>
          ) : (
            <ul className="mt-3 grid gap-3">
              {overview.recent_conversations.map((conv) => (
                <li
                  key={conv.id}
                  className="flex items-center justify-between gap-3 border-b border-[var(--v2a-hairline)] pb-3 last:border-b-0 last:pb-0"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-[var(--v2a-ink)]">{conv.title}</p>
                    <p className="text-xs text-[var(--v2a-ink-muted)]">
                      {conv.message_count} tin nhắn · {formatViDateTime(conv.updated_at)}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="v2a-btn-outline v2a-btn-sm shrink-0"
                    onClick={(e) => openWithContext(e.currentTarget, { conversationId: conv.id })}
                  >
                    Tiếp tục
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {/* Recent Orders & Documents */}
      <div className="v2a-card-grid">
        <section className="v2a-surface v2a-surface--white">
          <div className="flex items-center justify-between gap-2 border-b border-[var(--v2a-hairline)] pb-3">
            <h3 className="flex items-center gap-2 text-sm font-bold uppercase tracking-[0.08em]">
              <Receipt className="size-4 text-[var(--v2a-gold)]" aria-hidden="true" />
              Đơn dịch vụ Demo gần đây
            </h3>
            <Link href="/account/orders" className="text-xs font-semibold text-[var(--v2a-forest)] underline underline-offset-4">
              Quản lý đơn
            </Link>
          </div>
          {overview.recent_orders.length === 0 ? (
            <p className="mt-4 text-sm text-[var(--v2a-ink-muted)]">
              Chưa có đơn dịch vụ mô phỏng nào. Đơn chỉ được tạo khi bạn xác nhận trong trang Checkout.
            </p>
          ) : (
            <ul className="mt-3 grid gap-3">
              {overview.recent_orders.map((ord) => (
                <li
                  key={ord.id}
                  className="flex items-center justify-between gap-3 border-b border-[var(--v2a-hairline)] pb-3 last:border-b-0 last:pb-0"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold">{ord.journey_title}</p>
                    <p className="text-xs text-[var(--v2a-ink-muted)]">
                      {formatVndAmount(ord.amount_vnd)} · {ORDER_STATUS_VI[ord.status] ?? ord.status}
                    </p>
                  </div>
                  <Link
                    href={ord.status === "paid_demo" ? `/checkout/${ord.id}/complete` : `/checkout/${ord.id}`}
                    className="v2a-btn-outline v2a-btn-sm shrink-0"
                  >
                    Chi tiết
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="v2a-surface v2a-surface--white">
          <div className="flex items-center justify-between gap-2 border-b border-[var(--v2a-hairline)] pb-3">
            <h3 className="flex items-center gap-2 text-sm font-bold uppercase tracking-[0.08em]">
              <FileText className="size-4 text-[var(--v2a-gold)]" aria-hidden="true" />
              Hồ sơ Travel Dossier & Chứng từ
            </h3>
            <Link href="/account/documents" className="text-xs font-semibold text-[var(--v2a-forest)] underline underline-offset-4">
              Mở thư viện
            </Link>
          </div>
          {overview.recent_documents.length === 0 ? (
            <p className="mt-4 text-sm text-[var(--v2a-ink-muted)]">
              Các Hồ sơ Travel Dossier và biên nhận demo đã phát hành sẽ xuất hiện tại đây để tải lại bất cứ lúc nào.
            </p>
          ) : (
            <ul className="mt-3 grid gap-3">
              {overview.recent_documents.map((doc) => (
                <li
                  key={`${doc.document_type}-${doc.order_id}-${doc.attempt_id ?? "pack"}`}
                  className="flex items-center justify-between gap-3 border-b border-[var(--v2a-hairline)] pb-3 last:border-b-0 last:pb-0"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold">
                      {doc.document_type === "travel_dossier" ? "Travel Dossier"
                        : doc.document_type === "sepay_receipt" ? "Biên nhận VietQR" : "Biên nhận Demo"} ·{" "}
                      {doc.journey_title}
                    </p>
                    <p className="text-xs text-[var(--v2a-ink-muted)]">
                      Phát hành {formatViDateTime(doc.issued_at)}
                    </p>
                  </div>
                  <Link href="/account/documents" className="v2a-btn-outline v2a-btn-sm shrink-0">
                    Tải PDF
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

export default function AccountOverviewPage() {
  return (
    <AccountShell
      section="overview"
      title="Tổng quan Tài khoản"
      subtitle="Nơi hội tụ các hành trình có nguồn, hội thoại Travel Concierge, đơn dịch vụ mô phỏng và Hồ sơ Travel Dossier của riêng bạn."
    >
      {(customer) => <AccountOverviewContent customer={customer} />}
    </AccountShell>
  );
}
