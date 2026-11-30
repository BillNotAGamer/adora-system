"use client";

import { ArrowUpRight, BookmarkCheck, Lock, LogOut, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import type { ConciergeConversation } from "@/lib/concierge-v2";
import { sessionSchema, type Customer } from "@/lib/customer-contract";
import { sanitizeReturnPath } from "@/lib/safe-markdown-parser";

export interface AuthHandoffCardProps {
  conversation: ConciergeConversation;
  customer: Customer | null;
  returnTo: string;
  onCustomerChange: (customer: Customer | null) => void;
  onConversationChange: (conversation: ConciergeConversation) => void;
  onJourneySaved?: (journeyId: string) => void;
}

/**
 * Decoupled Authentication, Ownership Attachment & Save-Journey Handoff card.
 * Preserves anonymous drafts safely and establishes a clean relative `returnTo` contract
 * compatible with future V2-03 standalone `/login` & `/register` routes.
 */
export function AuthHandoffCard({
  conversation,
  customer,
  returnTo,
  onCustomerChange,
  onConversationChange,
  onJourneySaved,
}: Readonly<AuthHandoffCardProps>) {
  const safeReturnTo = sanitizeReturnPath(returnTo, `/journey/${conversation.id}`);
  const [showAuthForm, setShowAuthForm] = useState(false);
  const [registering, setRegistering] = useState(false);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const [saveTitle, setSaveTitle] = useState(
    conversation.canvas.save_preview?.suggested_title ??
      `Hành trình ${conversation.canvas.selected_destination?.name ?? "ADORA"}`,
  );
  const [confirmSave, setConfirmSave] = useState(false);
  const [savedJourneyId, setSavedJourneyId] = useState<string | null>(null);

  const handleAuth = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setErrorMsg("");
    setStatusMsg("");
    const form = event.currentTarget;
    const data = new FormData(form);
    const email = String(data.get("email") ?? "").trim();
    const password = String(data.get("password") ?? "");
    const displayName = String(data.get("display_name") ?? "").trim();

    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: registering ? "register" : "login",
          email,
          password,
          ...(registering ? { display_name: displayName } : {}),
        }),
      });
      if (!resp.ok) {
        throw new Error(
          resp.status === 429
            ? "Quá nhiều lần thử. Vui lòng đợi vài giây rồi thử lại."
            : "Không thể xác thực tài khoản. Kiểm tra lại email và mật khẩu.",
        );
      }
      if (registering) {
        setStatusMsg("Đã tạo tài khoản thành công. Đăng nhập ngay để gắn và lưu hành trình.");
        setRegistering(false);
        form.reset();
      } else {
        const parsed = sessionSchema.parse(await resp.json());
        onCustomerChange(parsed.user);
        setShowAuthForm(false);
        setStatusMsg("Đã đăng nhập thành công. Hành trình ẩn danh của bạn vẫn được giữ nguyên.");
        form.reset();
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Xác thực thất bại.");
    } finally {
      setBusy(false);
    }
  };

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
      setStatusMsg("Đã đăng xuất an toàn và xoá trạng thái tài khoản trên trình duyệt.");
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
      const resp = await fetch(`/api/customer/concierge?action=attach&id=${conversation.id}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Adora-Expected-Customer": customer.id,
        },
        body: JSON.stringify({ confirm_attach: true }),
      });
      if (!resp.ok) {
        throw new Error("Không thể gắn hội thoại ẩn danh này vào tài khoản.");
      }
      const updated = (await resp.json()) as ConciergeConversation;
      onConversationChange(updated);
      setStatusMsg("Đã gắn hành trình và lịch sử hội thoại vào tài khoản của bạn.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Gắn hành trình thất bại.");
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
      const resp = await fetch(
        `/api/customer/concierge?action=save-journey&id=${conversation.id}`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Adora-Expected-Customer": customer.id,
          },
          body: JSON.stringify({ title: saveTitle.trim(), confirm_save: true }),
        },
      );
      if (!resp.ok) {
        throw new Error("Không thể lưu hành trình. Vui lòng đảm bảo lịch trình đã ghép đủ dữ liệu.");
      }
      const saved = (await resp.json()) as { journey_id: string };
      setSavedJourneyId(saved.journey_id);
      setConfirmSave(false);
      setStatusMsg("Đã lưu hành trình vào tài khoản. Không tạo đơn hay thu tiền tự động.");
      onJourneySaved?.(saved.journey_id);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Lưu hành trình thất bại.");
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
          {customer ? customer.display_name : "Phiên ẩn danh"}
        </span>
      </div>

      {!customer ? (
        <div className="mt-4 grid gap-3">
          <p className="text-xs leading-6 text-[#cfc8ba]">
            Hành trình ẩn danh đang được bảo lưu an toàn theo phiên trình duyệt (tối đa 7 ngày). Đăng nhập hoặc tạo tài khoản để lưu vĩnh viễn và mở trang Thanh toán Travel Dossier.
          </p>
          {!showAuthForm ? (
            <button
              type="button"
              className="v2j-btn-gold w-full"
              data-v2j-open-auth
              onClick={() => setShowAuthForm(true)}
            >
              <Lock className="size-3.5" aria-hidden="true" />
              Đăng nhập / Tạo tài khoản để lưu
            </button>
          ) : (
            <form onSubmit={handleAuth} className="grid gap-3" data-v2j-auth-form>
              <label className="grid gap-1 text-xs text-[#e8e0d2]">
                Email
                <input
                  name="email"
                  type="email"
                  required
                  maxLength={254}
                  autoComplete="username"
                  className="min-h-10 border border-white/25 bg-[#09110e] px-3 text-sm text-white"
                />
              </label>
              {registering ? (
                <label className="grid gap-1 text-xs text-[#e8e0d2]">
                  Tên hiển thị
                  <input
                    name="display_name"
                    type="text"
                    required
                    maxLength={120}
                    autoComplete="nickname"
                    className="min-h-10 border border-white/25 bg-[#09110e] px-3 text-sm text-white"
                  />
                </label>
              ) : null}
              <label className="grid gap-1 text-xs text-[#e8e0d2]">
                Mật khẩu
                <input
                  name="password"
                  type="password"
                  required
                  minLength={registering ? 12 : 1}
                  maxLength={128}
                  autoComplete={registering ? "new-password" : "current-password"}
                  className="min-h-10 border border-white/25 bg-[#09110e] px-3 text-sm text-white"
                />
              </label>
              <div className="flex flex-wrap gap-2">
                <button
                  type="submit"
                  className="v2j-btn-gold v2j-btn-sm flex-1"
                  disabled={busy}
                  data-v2j-auth-submit
                >
                  {registering ? "Tạo tài khoản" : "Đăng nhập"}
                </button>
                <button
                  type="button"
                  className="v2j-btn-ghost v2j-btn-sm"
                  disabled={busy}
                  data-v2j-auth-toggle
                  onClick={() => setRegistering((v) => !v)}
                >
                  {registering ? "Đã có tài khoản" : "Tạo tài khoản mới"}
                </button>
              </div>
            </form>
          )}
        </div>
      ) : (
        <div className="mt-4 grid gap-3.5">
          <div className="flex items-center justify-between gap-2 border-b border-white/15 pb-3">
            <span className="truncate text-xs text-[#dfd7c8]" data-v2j-signed-in-email>
              {customer.email}
            </span>
            <button
              type="button"
              className="v2j-btn-ghost v2j-btn-sm"
              disabled={busy}
              onClick={handleLogout}
              data-v2j-logout-btn
            >
              <LogOut className="size-3.5" aria-hidden="true" />
              Đăng xuất
            </button>
          </div>

          {conversation.owner_scope === "anonymous" ? (
            <button
              type="button"
              className="v2j-btn-gold w-full"
              disabled={busy}
              onClick={handleAttach}
              data-v2j-attach-btn
            >
              <ShieldCheck className="size-4" aria-hidden="true" />
              Gắn hành trình này vào tài khoản
            </button>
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
                  Tôi xác nhận lưu bản nháp hành trình có nguồn này vào tài khoản của mình.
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
              Hoàn thiện lịch trình trên 1 trong 3 cụm hỗ trợ để kích hoạt Lưu hành trình.
            </p>
          )}

          {savedJourneyId ? (
            <div className="border-t border-white/15 pt-3" data-v2j-saved-ready={savedJourneyId}>
              <Link
                href={`/checkout?journey=${savedJourneyId}`}
                className="v2j-btn-gold w-full"
                data-v2j-proceed-checkout
              >
                Tiếp tục Checkout · Travel Dossier
                <ArrowUpRight className="size-4" aria-hidden="true" />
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
    </section>
  );
}
