"use client";

import {
  ArrowRight,
  Check,
  MessageSquare,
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
  formatViDate,
  formatViDateTime,
  type AccountConversationDto,
  type AccountConversationsPageDto,
  type CustomerSessionUser,
} from "@/lib/account-client";

const PAGE_SIZE = 10;

function ConversationsContent({ customer }: Readonly<{ customer: CustomerSessionUser }>) {
  const { openWithContext } = useConcierge();
  const [page, setPage] = useState<AccountConversationsPageDto | null>(null);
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
        section: "conversations",
        limit: String(PAGE_SIZE),
        offset: String(offset),
      });
      if (query.trim()) qs.set("q", query.trim());
      const resp = await fetch(`/api/customer/account?${qs.toString()}`, {
        cache: "no-store",
        headers: { "X-Adora-Expected-Customer": customer.id },
      });
      if (!resp.ok) throw new Error("Không thể tải lịch sử hội thoại Concierge.");
      setPage((await resp.json()) as AccountConversationsPageDto);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Đã có lỗi xảy ra.");
    } finally {
      setLoading(false);
    }
  }, [customer.id, offset, query]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void fetchList();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [fetchList]);

  const handleRename = async (item: AccountConversationDto) => {
    if (!editTitle.trim()) return;
    setBusyId(item.id);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const resp = await fetch(`/api/customer/concierge?action=rename&id=${item.id}`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          "X-Adora-Expected-Customer": customer.id,
        },
        body: JSON.stringify({ title: editTitle.trim() }),
      });
      if (!resp.ok) throw new Error("Không thể đổi tên hội thoại.");
      setEditingId(null);
      setStatusMsg("Đã cập nhật tên cuộc trò chuyện.");
      await fetchList();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Đổi tên thất bại.");
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (id: string) => {
    setBusyId(id);
    setStatusMsg("");
    setErrorMsg("");
    try {
      const resp = await fetch(`/api/customer/concierge?action=delete&id=${id}`, {
        method: "DELETE",
        headers: { "X-Adora-Expected-Customer": customer.id },
      });
      if (!resp.ok) throw new Error("Không thể xoá hội thoại này.");
      setConfirmDeleteId(null);
      setStatusMsg(
        "Đã xoá cuộc trò chuyện khỏi lịch sử. Hành trình đã lưu độc lập, đơn hàng và Travel Dossier không bị ảnh hưởng.",
      );
      await fetchList();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Xoá hội thoại thất bại.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="grid gap-5" data-v2a-conversations-page>
      <div className="v2a-surface v2a-surface--white flex flex-wrap items-center justify-between gap-3">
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
            placeholder="Tìm theo tên hội thoại hoặc điểm đến…"
            aria-label="Tìm kiếm hội thoại"
            className="v2a-input v2a-input--search"
            data-v2a-conv-search
          />
        </div>
        <button
          type="button"
          className="v2a-btn-primary"
          onClick={(e) => openWithContext(e.currentTarget)}
        >
          <Sparkles className="size-4" aria-hidden="true" />
          Hội thoại mới
        </button>
      </div>

      <p className="text-xs leading-5 text-[var(--v2a-ink-muted)]">
        Hội thoại gắn tài khoản được lưu tối đa 30 ngày. Việc xoá một hội thoại chỉ gỡ lịch sử trò chuyện và không làm mất các Hành trình đã lưu, đơn hàng hay Travel Dossier đã phát hành.
      </p>

      {statusMsg ? (
        <div className="v2a-banner v2a-banner--success" role="status" data-v2a-conv-status>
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
          <p className="text-sm text-[var(--v2a-ink-muted)]">Đang tải danh sách hội thoại…</p>
        </section>
      ) : !page || page.items.length === 0 ? (
        <section className="v2a-surface v2a-surface--white text-center py-10" data-v2a-conv-empty>
          <MessageSquare className="mx-auto size-8 text-[var(--v2a-gold)]" aria-hidden="true" />
          <h2 className="v2a-serif mt-3 text-2xl">Chưa có cuộc trò chuyện nào phù hợp</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-[var(--v2a-ink-muted)]">
            Bắt đầu trao đổi với ADORA Travel Concierge để gợi ý điểm đến, phương tiện mô phỏng và lịch trình theo ngày.
          </p>
        </section>
      ) : (
        <div className="grid gap-3.5">
          {page.items.map((item) => {
            const isEditing = editingId === item.id;
            const isConfirmingDelete = confirmDeleteId === item.id;
            return (
              <article
                key={item.id}
                className="v2a-surface v2a-surface--white grid gap-3"
                data-v2a-conv-card={item.id}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    {isEditing ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          type="text"
                          maxLength={120}
                          value={editTitle}
                          onChange={(e) => setEditTitle(e.target.value)}
                          className="v2a-input max-w-md"
                          aria-label="Tên mới cho hội thoại"
                          data-v2a-conv-rename-input
                        />
                        <button
                          type="button"
                          disabled={busyId === item.id || !editTitle.trim()}
                          onClick={() => void handleRename(item)}
                          className="v2a-btn-primary v2a-btn-sm"
                          data-v2a-conv-rename-save
                        >
                          <Check className="size-3.5" aria-hidden="true" />
                          Lưu
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingId(null)}
                          className="v2a-btn-outline v2a-btn-sm"
                        >
                          <X className="size-3.5" aria-hidden="true" />
                          Huỷ
                        </button>
                      </div>
                    ) : (
                      <h2 className="v2a-serif text-xl text-[var(--v2a-ink)]" data-v2a-conv-title>
                        {item.title}
                      </h2>
                    )}
                    <p className="mt-1 text-xs text-[var(--v2a-ink-muted)]">
                      {item.destination_name ? `${item.destination_name} · ` : ""}
                      {item.days ? `${item.days} ngày · ` : ""}
                      {item.message_count} tin nhắn · Cập nhật {formatViDateTime(item.updated_at)} ·
                      Lưu đến {formatViDate(item.expires_at)}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <span className="v2a-pill">
                      {item.has_itinerary ? "Có lịch trình" : "Khám phá"}
                    </span>
                    <button
                      type="button"
                      className="v2a-btn-primary v2a-btn-sm"
                      onClick={(e) => openWithContext(e.currentTarget, { conversationId: item.id })}
                      data-v2a-conv-resume
                    >
                      Tiếp tục Concierge
                      <ArrowRight className="size-3.5" aria-hidden="true" />
                    </button>
                    {item.has_itinerary ? (
                      <Link
                        href={`/journey/${item.id}`}
                        className="v2a-btn-outline v2a-btn-sm"
                        data-v2a-conv-workspace
                      >
                        Mở Workspace
                      </Link>
                    ) : null}
                    <button
                      type="button"
                      aria-label="Đổi tên hội thoại"
                      className="v2a-btn-outline v2a-btn-sm"
                      onClick={() => {
                        setEditingId(item.id);
                        setEditTitle(item.title);
                      }}
                      data-v2a-conv-rename-btn
                    >
                      <Pencil className="size-3.5" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      aria-label="Xoá hội thoại"
                      className="v2a-btn-danger v2a-btn-sm"
                      onClick={() => setConfirmDeleteId(isConfirmingDelete ? null : item.id)}
                      data-v2a-conv-delete-btn
                    >
                      <Trash2 className="size-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </div>

                {isConfirmingDelete ? (
                  <div className="v2a-banner v2a-banner--warn flex flex-wrap items-center justify-between gap-3">
                    <span>
                      Xác nhận xoá vĩnh viễn lịch sử hội thoại này? Hành trình đã lưu và đơn hàng độc lập vẫn được giữ nguyên.
                    </span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={busyId === item.id}
                        onClick={() => void handleDelete(item.id)}
                        className="v2a-btn-danger v2a-btn-sm"
                        data-v2a-conv-delete-confirm
                      >
                        Xác nhận xoá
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
                Hiển thị {offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} / {page.total} hội thoại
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

export default function AccountConversationsPage() {
  return (
    <AccountShell
      section="conversations"
      title="Lịch sử Travel Concierge"
      subtitle="Tiếp nối ngay đúng bối cảnh cuộc trò chuyện trước đây, đổi tên để dễ nhận diện hoặc chủ động dọn dẹp."
    >
      {(customer) => <ConversationsContent customer={customer} />}
    </AccountShell>
  );
}
