"use client";

import { ArrowUpRight, BookmarkCheck, Lock, LogOut, ShieldCheck, User, UserPlus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import {
  broadcastCustomerAuthChange,
  buildAuthHref,
  sanitizeAuthReturnPath,
} from "@/lib/account-client";
import { isCatalogueChange, type ConciergeConversation } from "@/lib/concierge-v2";
import type { Customer } from "@/lib/customer-contract";
import { customerFetch, responseMessage } from "@/lib/customer-session";

export interface AuthHandoffCardProps {
  conversation: ConciergeConversation;
  customer: Customer | null;
  returnTo: string;
  onCustomerChange: (customer: Customer | null) => void;
  onConversationChange: (conversation: ConciergeConversation) => void;
  onJourneySaved?: (journeyId: string) => void;
  /** Lays the same stops out again on today's catalogue, after a save was refused for it. */
  onUpdateToCurrentCatalogue?: () => Promise<void>;
}

/**
 * Standalone-Route Authentication, Explicit Ownership Attachment & Save-Journey Handoff card.
 * Replaces transitional embedded auth forms with dedicated `/login` and `/register` routes
 * while preserving anonymous drafts and requiring explicit user confirmation before attach.
 */
export function AuthHandoffCard({
  conversation,
  customer,
  returnTo,
  onCustomerChange,
  onConversationChange,
  onJourneySaved,
  onUpdateToCurrentCatalogue,
}: Readonly<AuthHandoffCardProps>) {
  const safeReturnTo = sanitizeAuthReturnPath(returnTo, `/journey/${conversation.id}`);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  // Until the traveler types a name, follow the suggestion so it always states the current length.
  const [typedTitle, setSaveTitle] = useState<string | null>(null);
  const saveTitle =
    typedTitle ??
    conversation.canvas.save_preview?.suggested_title ??
    `Hành trình ${conversation.canvas.selected_destination?.name ?? "ADORA"}`;
  const [confirmSave, setConfirmSave] = useState(false);
  const [catalogChanged, setCatalogChanged] = useState(false);
  const [savedJourneyId, setSavedJourneyId] = useState<string | null>(null);

  const loginHref = buildAuthHref("/login", { returnTo: safeReturnTo, handoff: "attach" });
  const registerHref = buildAuthHref("/register", { returnTo: safeReturnTo, handoff: "attach" });

  const handleLogout = async () => {
    setBusy(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "logout" }),
      });
      onCustomerChange(null);
      setSavedJourneyId(null);
      setConfirmSave(false);
      broadcastCustomerAuthChange();
      setStatusMsg("Đã đăng xuất khỏi trình duyệt này.");
    } finally {
      setBusy(false);
    }
  };

  const handleAttach = async () => {
    if (!customer) return;
    setBusy(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      const resp = await customerFetch(`/api/customer/concierge?action=attach&id=${conversation.id}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ confirm_attach: true }),
      }, customer.id);
      if (!resp.ok) {
        throw new Error(
          await responseMessage(
            resp,
            "Chưa gắn được cuộc trò chuyện vào tài khoản. Vui lòng thử lại.",
          ),
        );
      }
      const updated = (await resp.json()) as ConciergeConversation;
      onConversationChange(updated);
      setStatusMsg("Đã gắn hành trình và cuộc trò chuyện vào tài khoản.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Chưa gắn được hành trình.");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveJourney = async () => {
    if (!customer || !confirmSave || !saveTitle.trim()) return;
    setBusy(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      const resp = await customerFetch(
        `/api/customer/concierge?action=save-journey&id=${conversation.id}`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ title: saveTitle.trim(), confirm_save: true }),
        },
        customer.id,
      );
      if (!resp.ok) {
        const message = await responseMessage(resp, "Chưa lưu được hành trình. Vui lòng thử lại.");
        setCatalogChanged(isCatalogueChange(message));
        throw new Error(message);
      }
      const saved = (await resp.json()) as { journey_id: string };
      setSavedJourneyId(saved.journey_id);
      setConfirmSave(false);
      setCatalogChanged(false);
      // Saving also moves the draft into the account.
      if (conversation.owner_scope === "anonymous") {
        onConversationChange({ ...conversation, owner_scope: "authenticated" });
      }
      setStatusMsg("Đã lưu hành trình vào tài khoản. Chưa tạo đơn hay thu tiền.");
      onJourneySaved?.(saved.journey_id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Chưa lưu được hành trình.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section
      className="v2j-dossier-card v2j-dossier-card--obsidian"
      aria-label="Lưu hành trình và tiếp tục thanh toán"
      data-v2j-handoff-card
      data-return-to={safeReturnTo}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="v2j-eyebrow">Lưu & Tiếp tục</span>
        <span className="v2j-pill v2j-pill--dark">
          {customer ? customer.display_name : "Chưa đăng nhập"}
        </span>
      </div>

      {!customer ? (
        <div className="mt-4 grid gap-3">
          <p className="text-xs leading-6 text-[#cfc8ba]">
            Bản nháp được giữ trên trình duyệt này 7 ngày kể từ khi tạo. Đăng nhập để lưu và xem báo
            giá.
          </p>
          <Link href={loginHref} className="v2j-btn-gold w-full" data-v2j-open-auth>
            <Lock className="size-3.5" aria-hidden="true" />
            Đăng nhập để lưu hành trình
          </Link>
          <Link href={registerHref} className="v2j-btn-ghost w-full" data-v2j-open-register>
            <UserPlus className="size-3.5" aria-hidden="true" />
            Tạo tài khoản
          </Link>
        </div>
      ) : (
        <div className="mt-4 grid gap-3.5">
          <div className="flex items-center justify-between gap-2 border-b border-white/15 pb-3">
            <div className="min-w-0">
              <span className="block truncate text-xs text-[#dfd7c8]" data-v2j-signed-in-email>
                {customer.email}
              </span>
              <Link
                href="/account"
                className="mt-1 inline-flex items-center gap-1 text-[0.72rem] text-[#d8b878] underline underline-offset-4 hover:text-white"
                data-v2j-account-link
              >
                <User className="size-3" aria-hidden="true" />
                Mở tài khoản
              </Link>
            </div>
            <button
              type="button"
              className="v2j-btn-ghost v2j-btn-sm shrink-0"
              disabled={busy}
              onClick={handleLogout}
              data-v2j-logout-btn
            >
              <LogOut className="size-3.5" aria-hidden="true" />
              Đăng xuất
            </button>
          </div>

          {conversation.owner_scope === "anonymous" ? (
            <div
              className="grid gap-2.5 border border-[#b89352]/40 bg-[#b89352]/10 p-3"
              data-v2j-attach-prompt
            >
              <p className="text-xs leading-5 text-[#f0e6d2]">
                Bản nháp chỉ được gắn khi bạn xác nhận. Tài khoản:{" "}
                <strong>{customer.display_name}</strong>.
              </p>
              <button
                type="button"
                className="v2j-btn-gold w-full"
                disabled={busy}
                onClick={handleAttach}
                data-v2j-attach-btn
              >
                <ShieldCheck className="size-4" aria-hidden="true" />
                {busy ? "Đang gắn bản nháp…" : "Gắn vào tài khoản"}
              </button>
            </div>
          ) : null}

          {conversation.canvas.can_save_journey ? (
            <div className="grid gap-3">
              <label className="grid gap-1 text-xs text-[#e8e0d2]">
                Tên hành trình để lưu
                <input
                  type="text"
                  maxLength={120}
                  value={saveTitle}
                  onChange={(e) => {
                    setSaveTitle(e.target.value);
                    setConfirmSave(false);
                  }}
                  data-v2j-save-title
                  className="min-h-10 border border-white/25 bg-[#09110e] px-3 text-sm text-white"
                />
              </label>
              <label className="flex items-start gap-2 text-xs leading-5 text-[#cfc8ba]">
                <input
                  type="checkbox"
                  checked={confirmSave}
                  onChange={(e) => setConfirmSave(e.target.checked)}
                  data-v2j-save-confirm
                  className="mt-0.5 size-4 accent-[var(--v2j-gold)]"
                />
                <span>
                  Tôi xác nhận lưu hành trình này vào tài khoản của tôi.
                </span>
              </label>
              <button
                type="button"
                className="v2j-btn-gold w-full"
                disabled={busy || !confirmSave || !saveTitle.trim()}
                onClick={handleSaveJourney}
                data-v2j-save-journey-btn
              >
                <BookmarkCheck className="size-4" aria-hidden="true" />
                {busy ? "Đang lưu…" : "Lưu hành trình"}
              </button>
            </div>
          ) : (
            <p className="text-xs leading-5 text-[#cfc8ba]">
              Hoàn thiện lịch trình ở một vùng có lịch theo ngày để lưu.
            </p>
          )}

          {savedJourneyId ? (
            <div className="grid gap-2 border-t border-white/15 pt-3" data-v2j-saved-ready={savedJourneyId}>
              <Link
                href={`/checkout?journey=${savedJourneyId}`}
                className="v2j-btn-gold w-full"
                data-v2j-proceed-checkout
              >
                Xem báo giá & xác nhận
                <ArrowUpRight className="size-4" aria-hidden="true" />
              </Link>
              <Link
                href={`/journey/saved/${savedJourneyId}`}
                className="v2j-btn-ghost w-full"
                data-v2j-open-saved
              >
                Xem hành trình đã lưu
              </Link>
            </div>
          ) : null}
        </div>
      )}

      {statusMsg ? (
        <p className="mt-3 text-xs leading-5 text-[#b9e1ce]" role="status" data-v2j-handoff-status>
          {statusMsg}
        </p>
      ) : null}
      {errorMsg ? (
        <p className="mt-3 text-xs leading-5 text-[#f4b4ae]" role="alert" data-v2j-handoff-error>
          {errorMsg}
        </p>
      ) : null}
      {catalogChanged && onUpdateToCurrentCatalogue ? (
        <button
          type="button"
          className="v2j-btn-ghost v2j-btn-sm mt-3 w-full"
          disabled={busy}
          onClick={() => {
            setErrorMsg("");
            setCatalogChanged(false);
            void onUpdateToCurrentCatalogue();
          }}
          data-v2j-update-catalogue
        >
          Cập nhật lịch trình theo danh mục mới
        </button>
      ) : null}
    </section>
  );
}
