"use client";

import {
  Archive,
  ArrowRight,
  ArrowUpRight,
  Check,
  Map,
  Pencil,
  Search,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { AccountShell } from "@/components/account/account-shell";
import { useConcierge } from "@/components/concierge/concierge-provider";
import {
  ORDER_STATUS_VI,
  formatViDate,
  formatViDateTime,
  type AccountJourneyDto,
  type AccountJourneysPageDto,
  type CustomerSessionUser,
} from "@/lib/account-client";
import { customerFetch } from "@/lib/customer-session";

const PAGE_SIZE = 10;

const KIND_FILTERS: Array<{ id: "all" | "saved" | "draft" | "ordered" | "archived"; label: string }> = [
  { id: "all", label: "Đang hoạt động" },
  { id: "saved", label: "Đã lưu" },
  { id: "draft", label: "Bản nháp" },
  { id: "ordered", label: "Đã có đơn" },
  { id: "archived", label: "Đã lưu trữ" },
];

function JourneysContent({ customer }: Readonly<{ customer: CustomerSessionUser }>) {
  const { openWithContext } = useConcierge();
  const [page, setPage] = useState<AccountJourneysPageDto | null>(null);
  const [kind, setKind] = useState<"all" | "saved" | "draft" | "ordered" | "archived">("all");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const fetchList = useCallback(async () => {
    setLoading(true);
    setErrorMsg("");
    try {
      const qs = new URLSearchParams({
        section: "journeys",
        kind,
        limit: String(PAGE_SIZE),
        offset: String(offset),
      });
      if (query.trim()) qs.set("q", query.trim());
      const resp = await customerFetch(`/api/customer/account?${qs.toString()}`, {}, customer.id);
      if (!resp.ok) throw new Error("Không thể tải hành trình.");
      setPage((await resp.json()) as AccountJourneysPageDto);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Đã có lỗi xảy ra.");
    } finally {
      setLoading(false);
    }
  }, [customer.id, kind, offset, query]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void fetchList();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [fetchList]);

  const handleRename = async (item: AccountJourneyDto) => {
    if (!editTitle.trim()) return;
    setBusyId(item.id);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const resp = await customerFetch(`/api/customer/account?section=journeys&id=${item.id}`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ title: editTitle.trim() }),
      }, customer.id);
      if (!resp.ok) throw new Error("Không thể đổi tên hành trình.");
      setEditingId(null);
      setStatusMsg(
        "Đã đổi tên. Đơn hàng và hồ sơ hành trình đã phát hành không thay đổi.",
      );
      await fetchList();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Đổi tên thất bại.");
    } finally {
      setBusyId(null);
    }
  };

  const handleDeleteOrArchive = async (item: AccountJourneyDto) => {
    setBusyId(item.id);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const url =
        item.kind === "draft"
          ? `/api/customer/concierge?action=delete&id=${item.id}`
          : `/api/customer/account?section=journeys&id=${item.id}`;
      const resp = await customerFetch(url, { method: "DELETE" }, customer.id);
      if (!resp.ok) throw new Error("Không thể gỡ hành trình này.");
      if (item.kind === "saved") {
        const result = (await resp.json()) as { action: string; message: string };
        setStatusMsg(result.message);
      } else {
        setStatusMsg("Đã xóa bản nháp.");
      }
      setConfirmDeleteId(null);
      await fetchList();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Thao tác thất bại.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="grid gap-5" data-v2a-journeys-page>
      <div className="v2a-surface v2a-surface--white grid gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="relative flex-1 min-w-0">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-[var(--v2a-ink-muted)]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setOffset(0);
              }}
              placeholder="Tìm hành trình theo tên hoặc điểm đến…"
              aria-label="Tìm kiếm hành trình"
              className="v2a-input v2a-input--search"
              data-v2a-journey-search
            />
          </div>
          <button
            type="button"
            className="v2a-btn-primary"
            onClick={(e) => openWithContext(e.currentTarget)}
          >
            <Sparkles className="size-4" aria-hidden="true" />
            Tạo hành trình mới
          </button>
        </div>

        <div className="flex flex-wrap gap-2" role="group" aria-label="Lọc trạng thái hành trình">
          {KIND_FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              className="v2a-chip-btn"
              data-active={kind === f.id}
              data-v2a-journey-filter={f.id}
              onClick={() => {
                setKind(f.id);
                setOffset(0);
              }}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {statusMsg ? (
        <div className="v2a-banner v2a-banner--success" role="status" data-v2a-journey-status>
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
          <p className="text-sm text-[var(--v2a-ink-muted)]">Đang tải hành trình…</p>
        </section>
      ) : !page || page.items.length === 0 ? (
        <section className="v2a-surface v2a-surface--white py-10 text-center" data-v2a-journeys-empty>
          <Map className="mx-auto size-8 text-[var(--v2a-gold)]" aria-hidden="true" />
          <h2 className="v2a-serif mt-3 text-2xl">Chưa có hành trình nào trong mục này</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-[var(--v2a-ink-muted)]">
            Hành trình đã lưu và bản nháp từ Không gian hành trình sẽ hiện tại đây.
          </p>
        </section>
      ) : (
        <div className="grid gap-4">
          {page.items.map((item) => {
            const isEditing = editingId === item.id;
            const isConfirming = confirmDeleteId === item.id;
            return (
              <article
                key={item.id}
                className="v2a-surface v2a-surface--white grid gap-3.5"
                data-v2a-journey-card={item.id}
                data-v2a-journey-kind={item.kind}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`v2a-pill ${item.kind === "saved" ? "v2a-pill--verified" : ""}`}
                      >
                        {item.archived
                          ? "Đã lưu trữ"
                          : item.kind === "saved"
                            ? "Hành trình đã lưu"
                            : "Bản nháp đang mở"}
                      </span>
                      {item.has_orders && item.latest_order_status ? (
                        <span className="v2a-pill v2a-pill--obsidian">
                          Đơn hàng: {ORDER_STATUS_VI[item.latest_order_status] ?? item.latest_order_status}
                        </span>
                      ) : null}
                    </div>

                    {isEditing ? (
                      <div className="mt-2.5 flex flex-wrap items-center gap-2">
                        <input
                          type="text"
                          maxLength={120}
                          value={editTitle}
                          onChange={(e) => setEditTitle(e.target.value)}
                          className="v2a-input max-w-md"
                          aria-label="Tên mới cho hành trình"
                          data-v2a-journey-rename-input
                        />
                        <button
                          type="button"
                          disabled={busyId === item.id || !editTitle.trim()}
                          onClick={() => void handleRename(item)}
                          className="v2a-btn-primary v2a-btn-sm"
                          data-v2a-journey-rename-save
                        >
                          <Check className="size-3.5" aria-hidden="true" />
                          Lưu tên
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingId(null)}
                          className="v2a-btn-outline v2a-btn-sm"
                        >
                          <X className="size-3.5" aria-hidden="true" />
                          Hủy
                        </button>
                      </div>
                    ) : (
                      <h2 className="v2a-serif mt-2 text-2xl text-[var(--v2a-ink)]" data-v2a-journey-title>
                        {item.title}
                      </h2>
                    )}

                    <p className="mt-1 text-xs text-[var(--v2a-ink-muted)]">
                      {item.destination_label}
                      {item.days ? ` · ${item.days} ngày` : ""}
                      {item.stop_count > 0 ? ` · ${item.stop_count} điểm dừng` : ""} · Phiên bản #
                      {item.revision} · Cập nhật {formatViDateTime(item.updated_at)} · Lưu tới{" "}
                      {formatViDate(item.retention_until)}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {item.can_open_workspace ? (
                      <Link
                        href={`/journey/${item.id}`}
                        className="v2a-btn-primary v2a-btn-sm"
                        data-v2a-journey-open-workspace
                      >
                        Mở lịch trình
                        <ArrowRight className="size-3.5" aria-hidden="true" />
                      </Link>
                    ) : null}
                    {item.kind === "saved" ? (
                      <Link
                        href={`/journey/saved/${item.id}`}
                        className="v2a-btn-primary v2a-btn-sm"
                        data-v2a-journey-read
                      >
                        Xem hành trình
                        <ArrowRight className="size-3.5" aria-hidden="true" />
                      </Link>
                    ) : null}
                    {item.can_checkout ? (
                      <Link
                        href={`/checkout?journey=${item.id}`}
                        className="v2a-btn-gold v2a-btn-sm"
                        data-v2a-journey-checkout
                      >
                        Xem báo giá
                        <ArrowUpRight className="size-3.5" aria-hidden="true" />
                      </Link>
                    ) : null}
                    {item.latest_order_id ? (
                      <Link
                        href={
                          item.latest_order_status === "paid_demo"
                            ? `/checkout/${item.latest_order_id}/complete`
                            : `/checkout/${item.latest_order_id}`
                        }
                        className="v2a-btn-outline v2a-btn-sm"
                      >
                        Xem đơn
                      </Link>
                    ) : null}
                    {!item.archived ? (
                      <>
                        <button
                          type="button"
                          aria-label="Đổi tên hành trình"
                          className="v2a-btn-outline v2a-btn-sm"
                          onClick={() => {
                            setEditingId(item.id);
                            setEditTitle(item.title);
                          }}
                          data-v2a-journey-rename-btn
                        >
                          <Pencil className="size-3.5" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          aria-label={item.has_orders ? "Lưu trữ hành trình" : "Xóa hành trình"}
                          className="v2a-btn-danger v2a-btn-sm"
                          onClick={() => setConfirmDeleteId(isConfirming ? null : item.id)}
                          data-v2a-journey-delete-btn
                        >
                          {item.has_orders ? (
                            <Archive className="size-3.5" aria-hidden="true" />
                          ) : (
                            <Trash2 className="size-3.5" aria-hidden="true" />
                          )}
                        </button>
                      </>
                    ) : null}
                  </div>
                </div>

                {isConfirming ? (
                  <div className="v2a-banner v2a-banner--warn flex flex-wrap items-center justify-between gap-3">
                    <span>
                      {item.has_orders
                        ? "Hành trình đã có đơn hàng nên sẽ chuyển sang Lưu trữ để giữ nguyên biên nhận."
                        : "Gỡ hành trình này khỏi tài khoản?"}
                    </span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={busyId === item.id}
                        onClick={() => void handleDeleteOrArchive(item)}
                        className="v2a-btn-danger v2a-btn-sm"
                        data-v2a-journey-delete-confirm
                      >
                        {item.has_orders ? "Xác nhận lưu trữ" : "Xác nhận xóa"}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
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

          {page.total > PAGE_SIZE ? (
            <div className="flex items-center justify-between pt-2 text-xs text-[var(--v2a-ink-muted)]">
              <span>
                Hiển thị {offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} / {page.total} hành trình
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                  className="v2a-btn-outline v2a-btn-sm"
                >
                  Trang trước
                </button>
                <button
                  type="button"
                  disabled={offset + PAGE_SIZE >= page.total}
                  onClick={() => setOffset(offset + PAGE_SIZE)}
                  className="v2a-btn-outline v2a-btn-sm"
                >
                  Trang sau
                </button>
              </div>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}

export default function AccountJourneysPage() {
  return (
    <AccountShell
      section="journeys"
      title="Hành trình"
      subtitle="Đổi tên, mở lịch trình hoặc xem báo giá cho hành trình của bạn."
    >
      {(customer) => <JourneysContent customer={customer} />}
    </AccountShell>
  );
}
