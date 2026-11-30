"use client";

import Link from "next/link";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type RefObject,
} from "react";

import "@/components/concierge/concierge-v2.css";
import { ConciergeJourneyCanvas } from "@/components/concierge/concierge-journey-canvas";
import { useConcierge } from "@/components/concierge/concierge-provider";
import { SafeMarkdown } from "@/lib/safe-markdown";
import {
  ACTIVE_CONVERSATION_STORAGE_KEY,
  STARTER_PROMPTS,
  TOOL_LABEL_VI,
  createClientRequestKey,
  formatMinutes,
  formatVnd,
  isNearBottom,
  modeBadgeCopy,
  parseSseBuffer,
  type ConciergeConversation,
  type ConciergeConversationSummary,
  type ConciergeStatus,
  type JourneyCanvasState,
  type ToolExecutionRecord,
} from "@/lib/concierge-v2";
import { sessionSchema, type Customer } from "@/lib/customer-contract";

export interface LiveConciergeExperienceProps {
  variant?: "modal" | "page";
  titleId?: string;
  headingRef?: RefObject<HTMLHeadingElement | null>;
  onClose?: () => void;
  onMinimize?: (summaryTitle: string) => void;
  onNavigateAway?: () => void;
}

const EMPTY_CANVAS: JourneyCanvasState = {
  selected_destination: null,
  recommendations: [],
  preferences: {
    origin: null,
    destination_id: null,
    destination_cluster: null,
    destination_name: null,
    requested_unsupported_destination: null,
    start_date: null,
    days: null,
    interests: [],
    budget: null,
    pace: null,
    travelers: null,
    avoid_flight: false,
    preferred_transport_mode: null,
    transport_id: null,
    mobility: "car",
    excluded_ids: [],
    crowd_preference: null,
  },
  transport_options: [],
  selected_transport: null,
  accommodation_area: null,
  composition: null,
  budget_estimate: null,
  unresolved_decisions: [
    "Điểm xuất phát (TP.HCM, Hà Nội hoặc Đà Nẵng)",
    "Chọn một điểm đến hỗ trợ ghép lịch trình (Hà Nội, Đà Lạt hoặc Đà Nẵng – Hội An)",
  ],
  planning_coverage_note: null,
  can_save_journey: false,
  save_preview: null,
  updated_sections: [],
};

async function fetchCustomerSession(): Promise<Customer | null> {
  const resp = await fetch("/api/customer", { cache: "no-store" });
  if (!resp.ok) return null;
  const parsed = sessionSchema.parse(await resp.json());
  if (!parsed.user && parsed.can_restore) {
    const refreshed = await fetch("/api/customer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "restore" }),
    });
    if (!refreshed.ok) return null;
    return sessionSchema.parse(await refreshed.json()).user;
  }
  return parsed.user;
}

export function LiveConciergeExperience({
  variant = "modal",
  titleId,
  headingRef,
  onClose,
  onMinimize,
  onNavigateAway,
}: Readonly<LiveConciergeExperienceProps>) {
  const isModal = variant === "modal";
  const {
    preferredConversationId,
    setPreferredConversationId,
    consumePendingPrompt,
    syncVersion,
    notifyConversationUpdated,
  } = useConcierge();
  const [statusInfo, setStatusInfo] = useState<ConciergeStatus | null>(null);
  const [conversation, setConversation] = useState<ConciergeConversation | null>(null);
  const [historyList, setHistoryList] = useState<ConciergeConversationSummary[]>([]);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [consent, setConsent] = useState(false);

  const [menuOpen, setMenuOpen] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [streamingText, setStreamingText] = useState("");
  const [activeToolName, setActiveToolName] = useState<string | null>(null);
  const [liveTools, setLiveTools] = useState<ToolExecutionRecord[]>([]);
  const [pendingUserText, setPendingUserText] = useState<string | null>(null);
  const [liveCanvas, setLiveCanvas] = useState<JourneyCanvasState | null>(null);

  const [errorMessage, setErrorMessage] = useState("");
  const [lastFailedText, setLastFailedText] = useState<string | null>(null);
  const [mobileView, setMobileView] = useState<"conversation" | "canvas">("conversation");
  const [canvasPulseCount, setCanvasPulseCount] = useState(0);

  const [authBusy, setAuthBusy] = useState(false);
  const [authMessage, setAuthMessage] = useState("");
  const [showScrollPill, setShowScrollPill] = useState(false);

  const threadRef = useRef<HTMLDivElement | null>(null);
  const stickToBottomRef = useRef(true);
  const abortRef = useRef<AbortController | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);

  const activeCanvas = liveCanvas ?? conversation?.canvas ?? EMPTY_CANVAS;

  const rememberActiveId = useCallback((id: string | null) => {
    try {
      if (id) window.sessionStorage.setItem(ACTIVE_CONVERSATION_STORAGE_KEY, id);
      else window.sessionStorage.removeItem(ACTIVE_CONVERSATION_STORAGE_KEY);
    } catch {
      // sessionStorage unavailable
    }
  }, []);

  const refreshStatus = useCallback(async () => {
    const resp = await fetch("/api/customer/concierge?action=status", { cache: "no-store" });
    if (resp.ok) {
      setStatusInfo((await resp.json()) as ConciergeStatus);
    }
  }, []);

  const refreshList = useCallback(async () => {
    const resp = await fetch("/api/customer/concierge?action=list", { cache: "no-store" });
    if (resp.ok) {
      const items = (await resp.json()) as ConciergeConversationSummary[];
      setHistoryList(items);
      return items;
    }
    return [];
  }, []);

  const loadConversationById = useCallback(
    async (id: string): Promise<ConciergeConversation | null> => {
      const resp = await fetch(`/api/customer/concierge?action=get&id=${id}`, {
        cache: "no-store",
      });
      if (!resp.ok) return null;
      const data = (await resp.json()) as ConciergeConversation;
      setConversation(data);
      setLiveCanvas(null);
      setConsent(data.ai_consent_granted);
      rememberActiveId(data.id);
      return data;
    },
    [rememberActiveId],
  );

  // Initial bootstrap: status, customer session, reopen active/owned conversation cleanly
  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const [stResp, user] = await Promise.all([
          fetch("/api/customer/concierge?action=status", { cache: "no-store" }),
          fetchCustomerSession().catch(() => null),
        ]);
        if (!active) return;
        if (stResp.ok) {
          setStatusInfo((await stResp.json()) as ConciergeStatus);
        }
        setCustomer(user);

        const items = await refreshList();
        if (!active) return;

        let remembered: string | null = preferredConversationId;
        if (!remembered) {
          try {
            remembered = window.sessionStorage.getItem(ACTIVE_CONVERSATION_STORAGE_KEY);
          } catch {
            remembered = null;
          }
        }
        let loaded = remembered ? await loadConversationById(remembered) : null;
        if (!loaded && items[0]?.id && items[0].id !== remembered) {
          loaded = await loadConversationById(items[0].id);
        }
        if (!loaded && remembered) {
          rememberActiveId(null);
        }
        if (preferredConversationId) {
          setPreferredConversationId(null);
        }
        const queuedPrompt = consumePendingPrompt();
        if (queuedPrompt && active) {
          setDraft(queuedPrompt);
          requestAnimationFrame(() => composerRef.current?.focus());
        }
      } catch {
        if (active) {
          setErrorMessage(
            "Chưa thể kết nối dịch vụ ADORA Concierge. Vui lòng thử tải lại hoặc kiểm tra kết nối.",
          );
        }
      }
    })();
    return () => {
      active = false;
      abortRef.current?.abort();
    };
  }, [
    consumePendingPrompt,
    loadConversationById,
    preferredConversationId,
    refreshList,
    rememberActiveId,
    setPreferredConversationId,
  ]);

  useEffect(() => {
    if (syncVersion > 0 && conversation?.id && !sending) {
      const targetId = conversation.id;
      const timer = window.setTimeout(() => {
        void loadConversationById(targetId);
      }, 0);
      return () => window.clearTimeout(timer);
    }
    return undefined;
  }, [conversation?.id, loadConversationById, sending, syncVersion]);

  const scrollToBottom = useCallback((smooth = false) => {
    const el = threadRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: smooth ? "smooth" : "auto" });
    stickToBottomRef.current = true;
    setShowScrollPill(false);
  }, []);

  useEffect(() => {
    if (stickToBottomRef.current) {
      const el = threadRef.current;
      if (el) el.scrollTop = el.scrollHeight;
    }
  }, [conversation?.messages.length, streamingText, pendingUserText]);

  const handleThreadScroll = () => {
    const el = threadRef.current;
    if (!el) return;
    const near = isNearBottom(el.scrollTop, el.clientHeight, el.scrollHeight);
    stickToBottomRef.current = near;
    setShowScrollPill(!near && Boolean(conversation?.messages.length || streamingText));
  };

  const ensureConversation = useCallback(async (): Promise<ConciergeConversation> => {
    if (conversation) return conversation;
    const resp = await fetch("/api/customer/concierge?action=create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ai_consent: consent }),
    });
    if (!resp.ok) {
      const err = (await resp.json().catch(() => ({}))) as { message?: string };
      throw new Error(err.message ?? "Không thể khởi tạo cuộc trò chuyện mới.");
    }
    const created = (await resp.json()) as ConciergeConversation;
    setConversation(created);
    rememberActiveId(created.id);
    void refreshList();
    return created;
  }, [consent, conversation, refreshList, rememberActiveId]);

  const handleToggleConsent = async (checked: boolean) => {
    setConsent(checked);
    if (!conversation) return;
    try {
      const resp = await fetch(`/api/customer/concierge?action=consent&id=${conversation.id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ai_consent: checked }),
      });
      if (resp.ok) {
        const updated = (await resp.json()) as ConciergeConversation;
        setConversation(updated);
      }
    } catch {
      // Keep local consent choice until next turn syncs
    }
  };

  const sendMessage = useCallback(
    async (rawText: string) => {
      const content = rawText.trim();
      if (!content || sending) return;

      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setMenuOpen(false);
      setConfirmDelete(false);
      setSending(true);
      setErrorMessage("");
      setLastFailedText(null);
      setPendingUserText(content);
      setStreamingText("");
      setActiveToolName(null);
      setLiveTools([]);
      setDraft("");
      stickToBottomRef.current = true;
      setShowScrollPill(false);

      try {
        const activeConv = await ensureConversation();
        const requestKey = createClientRequestKey();
        const resp = await fetch(`/api/customer/concierge?action=stream&id=${activeConv.id}`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...(customer ? { "X-Adora-Expected-Customer": customer.id } : {}),
          },
          body: JSON.stringify({
            content,
            client_request_key: requestKey,
            ai_consent: consent,
            expected_revision: activeConv.revision,
          }),
          signal: controller.signal,
        });

        if (!resp.ok) {
          const err = (await resp.json().catch(() => ({}))) as { message?: string };
          throw new Error(err.message ?? "Yêu cầu không thành công. Vui lòng thử lại.");
        }

        if (!resp.body) {
          throw new Error("Phản hồi luồng không khả dụng.");
        }

        const reader = resp.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";
        let finishedConv: ConciergeConversation | null = null;

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const parsed = parseSseBuffer(buffer);
          buffer = parsed.remainder;

          for (const frame of parsed.frames) {
            if (frame.event === "status" && typeof frame.data === "object" && frame.data !== null) {
              if ((frame.data as { reset_stream?: boolean }).reset_stream) {
                setStreamingText("");
                setActiveToolName(null);
              }
            } else if (
              frame.event === "delta" &&
              typeof frame.data === "object" &&
              frame.data !== null
            ) {
              const delta = (frame.data as { text?: string }).text ?? "";
              if (delta) {
                setActiveToolName(null);
                setStreamingText((prev) => prev + delta);
              }
            } else if (
              frame.event === "tool_start" &&
              typeof frame.data === "object" &&
              frame.data !== null
            ) {
              const tName = (frame.data as { tool_name?: string }).tool_name ?? null;
              setActiveToolName(tName);
            } else if (
              frame.event === "tool_result" &&
              typeof frame.data === "object" &&
              frame.data !== null
            ) {
              const rec = frame.data as ToolExecutionRecord;
              setActiveToolName(null);
              setLiveTools((prev) => [...prev, rec]);
            } else if (
              frame.event === "canvas_update" &&
              typeof frame.data === "object" &&
              frame.data !== null
            ) {
              setLiveCanvas(frame.data as JourneyCanvasState);
              setCanvasPulseCount((c) => c + 1);
            } else if (
              frame.event === "done" &&
              typeof frame.data === "object" &&
              frame.data !== null
            ) {
              const conv = (frame.data as { conversation?: ConciergeConversation }).conversation;
              if (conv) finishedConv = conv;
            } else if (
              frame.event === "error" &&
              typeof frame.data === "object" &&
              frame.data !== null
            ) {
              const msg = (frame.data as { message?: string }).message;
              throw new Error(msg ?? "Phản hồi bị gián đoạn.");
            }
          }
        }

        if (finishedConv) {
          setConversation(finishedConv);
          setLiveCanvas(null);
          rememberActiveId(finishedConv.id);
          void refreshList();
          void refreshStatus();
          notifyConversationUpdated();
        } else {
          await loadConversationById(activeConv.id);
          notifyConversationUpdated();
        }
      } catch (error) {
        if (error instanceof Error && error.name === "AbortError") {
          setErrorMessage("Đã dừng phản hồi theo yêu cầu của bạn.");
          setLastFailedText(content);
        } else {
          const rawMsg = error instanceof Error ? error.message : "";
          const friendly =
            !rawMsg || /failed to fetch|networkerror|load failed/i.test(rawMsg)
              ? "Mất kết nối tới ADORA Concierge. Vui lòng kiểm tra mạng và bấm Thử gửi lại."
              : rawMsg;
          setErrorMessage(friendly);
          setLastFailedText(content);
        }
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
        setSending(false);
        setPendingUserText(null);
        setStreamingText("");
        setActiveToolName(null);
        setLiveTools([]);
      }
    },
    [
      consent,
      customer,
      ensureConversation,
      loadConversationById,
      notifyConversationUpdated,
      refreshList,
      refreshStatus,
      rememberActiveId,
      sending,
    ],
  );

  const handleStop = () => {
    abortRef.current?.abort();
  };

  const handleNewConversation = async () => {
    abortRef.current?.abort();
    setConversation(null);
    setLiveCanvas(null);
    setPendingUserText(null);
    setStreamingText("");
    setActiveToolName(null);
    setLiveTools([]);
    setErrorMessage("");
    setLastFailedText(null);
    setCanvasPulseCount(0);
    setMenuOpen(false);
    setConfirmDelete(false);
    rememberActiveId(null);
    composerRef.current?.focus();
  };

  const handleDeleteConversation = async () => {
    if (!conversation) return;
    const resp = await fetch(`/api/customer/concierge?action=delete&id=${conversation.id}`, {
      method: "DELETE",
      headers: customer ? { "X-Adora-Expected-Customer": customer.id } : {},
    });
    if (resp.ok || resp.status === 204) {
      await handleNewConversation();
      await refreshList();
    }
  };

  const handleAuthSubmit = async (
    action: "login" | "register",
    email: string,
    password: string,
    displayName?: string,
  ) => {
    setAuthBusy(true);
    setAuthMessage("");
    try {
      const resp = await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action,
          email,
          password,
          ...(action === "register" ? { display_name: displayName } : {}),
        }),
      });
      if (!resp.ok) {
        throw new Error(
          resp.status === 429
            ? "Quá nhiều lần thử. Vui lòng đợi trước khi tiếp tục."
            : "Không thể xác thực tài khoản. Vui lòng kiểm tra thông tin.",
        );
      }
      if (action === "register") {
        setAuthMessage("Đã tạo tài khoản thành công. Hãy đăng nhập để gắn hội thoại.");
      } else {
        const parsed = sessionSchema.parse(await resp.json());
        setCustomer(parsed.user);
        setAuthMessage(
          conversation?.owner_scope === "anonymous"
            ? "Đã đăng nhập. Bấm “Gắn hội thoại này vào tài khoản” để giữ lịch sử trò chuyện."
            : "Đã đăng nhập thành công.",
        );
        void refreshList();
      }
    } catch (error) {
      setAuthMessage(error instanceof Error ? error.message : "Không thể hoàn tất xác thực.");
    } finally {
      setAuthBusy(false);
    }
  };

  const handleLogout = async () => {
    setAuthBusy(true);
    setAuthMessage("");
    try {
      await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "logout" }),
      });
      setCustomer(null);
      if (conversation?.owner_scope === "authenticated") {
        await handleNewConversation();
      }
      await refreshList();
      setAuthMessage("Đã đăng xuất an toàn.");
    } finally {
      setAuthBusy(false);
    }
  };

  const handleAttachConversation = async () => {
    if (!conversation || !customer) return;
    setAuthBusy(true);
    setAuthMessage("");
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
      const attached = (await resp.json()) as ConciergeConversation;
      setConversation(attached);
      rememberActiveId(attached.id);
      await refreshList();
      setAuthMessage("Đã gắn hội thoại vào tài khoản của bạn. Bạn có thể mở lại bất cứ lúc nào.");
    } catch (error) {
      setAuthMessage(error instanceof Error ? error.message : "Gắn hội thoại thất bại.");
    } finally {
      setAuthBusy(false);
    }
  };

  const handleSaveJourney = async (title: string): Promise<{ journey_id: string } | null> => {
    if (!conversation || !customer) return null;
    const resp = await fetch(`/api/customer/concierge?action=save-journey&id=${conversation.id}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Adora-Expected-Customer": customer.id,
      },
      body: JSON.stringify({ title, confirm_save: true }),
    });
    if (!resp.ok) {
      setAuthMessage("Không thể lưu hành trình. Vui lòng kiểm tra lại lịch trình đã ghép.");
      return null;
    }
    return (await resp.json()) as { journey_id: string };
  };

  const handleComposerSubmit = (event: FormEvent) => {
    event.preventDefault();
    void sendMessage(draft);
  };

  const liveAuthorized = conversation?.live_ai_authorized ?? statusInfo?.live_ai_authorized ?? false;
  const badge = modeBadgeCopy(
    conversation?.mode ?? "fallback",
    conversation?.provider_status ?? statusInfo?.authorization_reason ?? "awaiting-message",
    liveAuthorized,
    consent,
  );

  const RootTag = isModal ? "div" : "main";
  const HeadingTag = isModal ? "h2" : "h1";
  const messages = conversation?.messages ?? [];
  const lastAssistant = [...messages].reverse().find((m) => m.role === "assistant");

  return (
    <RootTag
      id={isModal ? undefined : "main-content"}
      className={`v2-root ${isModal ? "v2-root--modal" : "v2-root--page"}`}
      data-v2-concierge-root
      data-v2-mode={conversation?.mode ?? "fallback"}
      data-v2-variant={variant}
    >
      {/* Simplified Calm Header */}
      <header className="v2-topbar">
        <div className="v2-brand-group">
          {isModal ? (
            <span className="v2-brand">ADORA</span>
          ) : (
            <Link href="/" className="v2-brand" aria-label="ADORA — trở về trang chủ">
              ADORA
            </Link>
          )}
          <span className="v2-title-sep" aria-hidden="true">
            ·
          </span>
          <HeadingTag
            id={titleId}
            ref={headingRef}
            tabIndex={isModal ? -1 : undefined}
            className="v2-title-label"
          >
            Travel Concierge
          </HeadingTag>
          <span
            className="v2-mode-pill"
            data-tone={badge.tone}
            data-busy={sending}
            data-v2-mode-badge
          >
            <span className="v2-mode-dot" aria-hidden="true" />
            <span className="v2-mode-full">{sending ? "AI đang phản hồi…" : badge.label}</span>
            <span className="v2-mode-short">{sending ? "Đang trả lời…" : badge.shortLabel}</span>
          </span>
        </div>

        <div className="v2-topbar-actions">
          <button
            type="button"
            className="v2-top-btn"
            aria-expanded={menuOpen}
            aria-controls="v2-conversation-drawer"
            onClick={() => {
              setMenuOpen((prev) => !prev);
              setConfirmDelete(false);
            }}
            data-v2-menu-toggle
          >
            Hội thoại
          </button>
          {isModal ? (
            <>
              {onMinimize ? (
                <button
                  type="button"
                  className="v2-top-btn v2-hide-mobile"
                  aria-label="Thu gọn Travel Concierge"
                  onClick={() => onMinimize(conversation?.title ?? "ADORA Concierge")}
                  data-v2-minimize-btn
                >
                  Thu gọn
                </button>
              ) : null}
              <button
                type="button"
                className="v2-top-btn v2-top-btn--primary"
                aria-label="Đóng Travel Concierge"
                onClick={() => onClose?.()}
                data-v2-close-btn
              >
                Đóng ×
              </button>
            </>
          ) : (
            <Link href="/" className="v2-top-btn v2-top-btn--primary">
              ← Trang chủ
            </Link>
          )}
        </div>
      </header>

      {/* Intentional Conversation Management Drawer */}
      {menuOpen ? (
        <div
          id="v2-conversation-drawer"
          className="v2-drawer-panel"
          role="region"
          aria-label="Quản lý hội thoại và tuỳ chọn AI"
          data-v2-conversation-drawer
        >
          <div className="v2-drawer-head">
            <h3 className="v2-drawer-title">Quản lý hội thoại</h3>
            <button
              type="button"
              className="v2-top-btn"
              onClick={() => setMenuOpen(false)}
              aria-label="Đóng bảng quản lý"
            >
              ×
            </button>
          </div>

          <div className="v2-drawer-section">
            <div className="v2-drawer-row">
              <button
                type="button"
                className="v2-canvas-cta"
                style={{ flex: 1 }}
                onClick={() => void handleNewConversation()}
                data-v2-new-conversation
              >
                + Bắt đầu hội thoại mới
              </button>
            </div>

            {historyList.length > 0 ? (
              <>
                <label htmlFor="v2-conversation-select" className="v2-drawer-label">
                  Hội thoại đã lưu trong phiên ({historyList.length})
                </label>
                <select
                  id="v2-conversation-select"
                  className="v2-drawer-select"
                  value={conversation?.id ?? ""}
                  onChange={(e) => {
                    if (e.target.value) {
                      void loadConversationById(e.target.value);
                      setMenuOpen(false);
                    }
                  }}
                  data-v2-conversation-select
                >
                  {!conversation ? <option value="">Chọn hội thoại…</option> : null}
                  {historyList.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.title} ({item.owner_scope === "authenticated" ? "Tài khoản" : "Ẩn danh"})
                    </option>
                  ))}
                </select>
              </>
            ) : null}

            {conversation ? (
              <div className="v2-drawer-row">
                {!confirmDelete ? (
                  <button
                    type="button"
                    className="v2-drawer-danger"
                    onClick={() => setConfirmDelete(true)}
                    data-v2-delete-conversation
                  >
                    Xoá hội thoại hiện tại
                  </button>
                ) : (
                  <>
                    <button
                      type="button"
                      className="v2-drawer-danger"
                      onClick={() => void handleDeleteConversation()}
                      data-v2-confirm-delete
                    >
                      Xác nhận xoá vĩnh viễn
                    </button>
                    <button
                      type="button"
                      className="v2-top-btn"
                      onClick={() => setConfirmDelete(false)}
                    >
                      Huỷ
                    </button>
                  </>
                )}
              </div>
            ) : null}
          </div>

          <div className="v2-drawer-section">
            <label className="v2-drawer-check">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => void handleToggleConsent(e.target.checked)}
                data-v2-drawer-consent
              />
              <span>
                Cho phép xử lý nội dung trò chuyện bằng AI trực tiếp của ADORA. Không chia sẻ mật khẩu, số thẻ hay giấy tờ tuỳ thân.
              </span>
            </label>
          </div>

          <div className="v2-drawer-row">
            {isModal ? (
              <>
                {onMinimize ? (
                  <button
                    type="button"
                    className="v2-top-btn"
                    onClick={() => {
                      setMenuOpen(false);
                      onMinimize(conversation?.title ?? "ADORA Concierge");
                    }}
                  >
                    Thu gọn xuống góc
                  </button>
                ) : null}
                <Link
                  href="/ai-planner"
                  className="v2-top-btn"
                  onClick={() => onNavigateAway?.()}
                >
                  Mở toàn trang ↗
                </Link>
              </>
            ) : (
              <Link href="/ai-planner?mode=smart" className="v2-top-btn">
                Smart Planner (Tham chiếu)
              </Link>
            )}
          </div>

          {/* Internal / Development Diagnostics Disclosure (Non-prominent) */}
          <details className="v2-diagnostics" data-v2-diagnostics>
            <summary>Thông tin kỹ thuật phiên</summary>
            <dl>
              <dt>Trạng thái AI</dt>
              <dd>{liveAuthorized ? "Được cấp phép" : "Chế độ tham chiếu"}</dd>
              <dt>Phiên bản</dt>
              <dd>{statusInfo?.operation ?? "adora-concierge-v1"}</dd>
              {statusInfo?.approved_max_calls ? (
                <>
                  <dt>Lượt khả dụng</dt>
                  <dd>
                    {statusInfo.calls_remaining ?? 0}/{statusInfo.approved_max_calls}
                  </dd>
                </>
              ) : null}
              <dt>Độ phủ khám phá</dt>
              <dd>{statusInfo?.discovery_entry_count ?? 170} điểm / 34 đơn vị</dd>
            </dl>
          </details>
        </div>
      ) : null}

      {/* Mobile Tab Switcher */}
      <div className="v2-mobile-tabs" role="tablist" aria-label="Chuyển đổi góc nhìn">
        <button
          type="button"
          role="tab"
          aria-selected={mobileView === "conversation"}
          className="v2-mobile-tab"
          data-v2-tab-conversation
          onClick={() => setMobileView("conversation")}
        >
          Trò chuyện
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mobileView === "canvas"}
          className="v2-mobile-tab"
          data-v2-tab-canvas
          onClick={() => setMobileView("canvas")}
        >
          Hành trình
          {activeCanvas.composition || canvasPulseCount > 0 ? (
            <span className="v2-tab-count">
              {activeCanvas.preferences.days ? `${activeCanvas.preferences.days}N` : "Mới"}
            </span>
          ) : null}
        </button>
      </div>

      {/* Split-Panel Workspace */}
      <div className="v2-workspace" data-mobile-view={mobileView}>
        {/* Left Column: Editorial Conversational Studio */}
        <section className="v2-chat-col" aria-label="Trò chuyện cùng ADORA Travel Concierge">
          <div className="v2-thread-wrap">
            <div
              ref={threadRef}
              className="v2-thread-scroll"
              onScroll={handleThreadScroll}
              role="log"
              aria-label="Lịch sử trò chuyện"
              aria-live="polite"
              aria-relevant="additions text"
              data-v2-thread
            >
              <div className="v2-thread-inner">
                {messages.length === 0 && !pendingUserText ? (
                  <div className="v2-welcome" data-v2-welcome>
                    <span className="v2-eyebrow">ADORA · Travel Atelier</span>
                    <h3 className="v2-welcome-title">
                      Kể cho ADORA nghe chuyến đi bạn đang hình dung.
                    </h3>
                    <p className="v2-welcome-lead">
                      Nhắn tự nhiên bằng tiếng Việt về điểm xuất phát, số ngày, nhịp đi hay điều bạn muốn tránh.
                      Mọi gợi ý điểm đến, phương tiện mô phỏng và lịch trình theo ngày sẽ tự động định hình ở bảng Hành trình bên cạnh.
                    </p>
                    <div className="v2-starter-grid" aria-label="Gợi ý câu mở đầu">
                      {STARTER_PROMPTS.map((prompt) => (
                        <button
                          key={prompt}
                          type="button"
                          className="v2-starter-chip"
                          onClick={() => void sendMessage(prompt)}
                          data-v2-starter-prompt
                        >
                          “{prompt}”
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="v2-msg-list">
                    {messages.map((msg) => (
                      <article
                        key={msg.id}
                        className="v2-msg"
                        data-role={msg.role}
                        data-mode={msg.mode ?? undefined}
                        data-v2-message
                      >
                        <div className="v2-msg-meta">
                          <span>{msg.role === "user" ? "Bạn" : "ADORA Concierge"}</span>
                          {msg.role === "assistant" ? (
                            <span className="v2-msg-tag" data-live={msg.mode === "live-ai"}>
                              {msg.mode === "live-ai" ? "AI trực tiếp" : "Chế độ tham chiếu"}
                            </span>
                          ) : null}
                        </div>
                        <div className="v2-msg-body">
                          {msg.role === "assistant" ? (
                            <SafeMarkdown content={msg.content} />
                          ) : (
                            <p className="v2-md-p">{msg.content}</p>
                          )}
                        </div>

                        {msg.redaction_notices.length > 0 ? (
                          <p className="v2-composer-foot" style={{ margin: 0 }}>
                            Đã tự động ẩn thông tin nhạy cảm ({msg.redaction_notices.join(", ")}) để bảo vệ quyền riêng tư.
                          </p>
                        ) : null}

                        {msg.tools_used.length > 0 ? (
                          <div className="v2-tool-strip" aria-label="Dữ liệu đã đối chiếu">
                            {msg.tools_used.map((tool, idx) => (
                              <span
                                key={`${msg.id}-tool-${idx}`}
                                className="v2-tool-chip"
                                data-status={tool.status}
                                data-v2-tool-chip={tool.tool_name}
                                title={tool.summary}
                              >
                                {tool.status === "ok" ? "✓ " : tool.status === "blocked" ? "⊘ " : "! "}
                                {TOOL_LABEL_VI[tool.tool_name] ?? tool.tool_name}
                              </span>
                            ))}
                          </div>
                        ) : null}

                        {msg.destination_cards.length > 0 ? (
                          <div className="v2-dest-grid" aria-label="Gợi ý điểm đến có nguồn">
                            {msg.destination_cards.map((card) => (
                              <div
                                key={card.id}
                                className="v2-dest-card"
                                data-v2-dest-card={card.cluster}
                              >
                                <div>
                                  <div className="v2-dest-card-head">
                                    <h4>{card.name}</h4>
                                    <span
                                      className="v2-dest-badge"
                                      data-eligible={card.planning_eligible}
                                    >
                                      {card.planning_eligible ? "Ghép lịch trình" : "Chỉ khám phá"}
                                    </span>
                                  </div>
                                  <p style={{ marginTop: "0.3rem" }}>
                                    {card.province_name}
                                    {card.transport_summary ? ` · ${card.transport_summary}` : ""}
                                  </p>
                                  {card.story ? (
                                    <p style={{ marginTop: "0.3rem" }}>{card.story}</p>
                                  ) : null}
                                  {card.min_fare_vnd !== null ? (
                                    <p style={{ marginTop: "0.3rem", fontWeight: 600 }}>
                                      Từ {formatVnd(card.min_fare_vnd)} ·{" "}
                                      {formatMinutes(card.min_minutes)}
                                    </p>
                                  ) : null}
                                </div>
                                {card.planning_eligible ? (
                                  <button
                                    type="button"
                                    className="v2-dest-action"
                                    disabled={sending}
                                    onClick={() => void sendMessage(`Tôi chọn ${card.name}.`)}
                                    data-v2-pick-dest={card.cluster}
                                  >
                                    Chọn {card.name} →
                                  </button>
                                ) : null}
                              </div>
                            ))}
                          </div>
                        ) : null}
                      </article>
                    ))}

                    {/* Optimistic User Turn + Streaming / Tool Progress */}
                    {pendingUserText ? (
                      <>
                        <article className="v2-msg" data-role="user">
                          <div className="v2-msg-meta">
                            <span>Bạn</span>
                          </div>
                          <p className="v2-msg-body">{pendingUserText}</p>
                        </article>
                        <article className="v2-msg" data-role="assistant" aria-busy="true">
                          <div className="v2-msg-meta">
                            <span>ADORA Concierge</span>
                            <span className="v2-msg-tag" data-live={liveAuthorized && consent}>
                              {activeToolName
                                ? `Đang ${(TOOL_LABEL_VI[activeToolName] ?? activeToolName).toLowerCase()}…`
                                : streamingText
                                  ? "Đang phản hồi…"
                                  : "Đang xử lý…"}
                            </span>
                          </div>
                          {liveTools.length > 0 ? (
                            <div className="v2-tool-strip">
                              {liveTools.map((tool, i) => (
                                <span
                                  key={`live-tool-${i}`}
                                  className="v2-tool-chip"
                                  data-status={tool.status}
                                >
                                  ✓ {TOOL_LABEL_VI[tool.tool_name] ?? tool.tool_name}
                                </span>
                              ))}
                            </div>
                          ) : null}
                          <div className="v2-msg-body">
                            {streamingText ? (
                              <SafeMarkdown content={streamingText} />
                            ) : (
                              <p className="v2-md-p">
                                Đang lắng nghe yêu cầu và đối chiếu dữ liệu hành trình ADORA…
                              </p>
                            )}
                            <span className="v2-stream-cursor" aria-hidden="true" />
                          </div>
                        </article>
                      </>
                    ) : null}

                    {/* Context-aware Follow-up Suggestions */}
                    {!sending && lastAssistant && lastAssistant.quick_suggestions.length > 0 ? (
                      <div className="v2-suggestions" aria-label="Gợi ý bước tiếp theo">
                        {lastAssistant.quick_suggestions.map((suggestion) => (
                          <button
                            key={suggestion}
                            type="button"
                            className="v2-suggestion-btn"
                            onClick={() => void sendMessage(suggestion)}
                            data-v2-quick-suggestion
                          >
                            {suggestion}
                          </button>
                        ))}
                      </div>
                    ) : null}
                  </div>
                )}

                {errorMessage ? (
                  <div className="v2-error-box" role="alert" data-v2-error-box>
                    <span>{errorMessage}</span>
                    {lastFailedText ? (
                      <button
                        type="button"
                        className="v2-retry-btn"
                        onClick={() => void sendMessage(lastFailedText)}
                        data-v2-retry-btn
                      >
                        Thử gửi lại
                      </button>
                    ) : null}
                  </div>
                ) : null}
              </div>
            </div>

            {/* Non-overlapping floating scroll-to-latest button */}
            {showScrollPill ? (
              <div className="v2-scroll-pill-dock">
                <button
                  type="button"
                  className="v2-scroll-pill"
                  onClick={() => scrollToBottom(true)}
                  data-v2-scroll-pill
                >
                  Tin nhắn mới ↓
                </button>
              </div>
            ) : null}
          </div>

          {/* Compact Non-Intrusive Explicit AI Consent Bar (only shown until affirmatively enabled) */}
          {!consent ? (
            <div className="v2-consent-compact" data-v2-consent-bar>
              <label className="v2-consent-toggle">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => void handleToggleConsent(e.target.checked)}
                  data-v2-consent-checkbox
                />
                <span>Cho phép AI trực tiếp xử lý tin nhắn của tôi</span>
              </label>
              <p className="v2-consent-hint">
                Không gửi thông tin cá nhân nhạy cảm, mật khẩu hay thẻ thanh toán.
              </p>
            </div>
          ) : null}

          {/* Sticky Multiline Composer */}
          <form className="v2-composer" onSubmit={handleComposerSubmit}>
            <div className="v2-composer-inner">
              <label htmlFor="v2-concierge-input" className="sr-only">
                Nhập tin nhắn trò chuyện với ADORA Travel Concierge
              </label>
              <div className="v2-composer-row">
                <textarea
                  id="v2-concierge-input"
                  ref={composerRef}
                  rows={2}
                  maxLength={2000}
                  value={draft}
                  placeholder="Nhắn tự nhiên bằng tiếng Việt, ví dụ: “Đi 3 ngày từ TP.HCM, thích thiên nhiên yên tĩnh…”"
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                      e.preventDefault();
                      void sendMessage(draft);
                    }
                  }}
                  data-v2-composer-input
                />
                {sending ? (
                  <button
                    type="button"
                    className="v2-stop-btn"
                    onClick={handleStop}
                    data-v2-stop-btn
                  >
                    Dừng ■
                  </button>
                ) : (
                  <button
                    type="submit"
                    className="v2-send-btn"
                    disabled={!draft.trim()}
                    data-v2-send-btn
                  >
                    Gửi ↗
                  </button>
                )}
              </div>
              <div className="v2-composer-foot">
                <span>Enter để gửi · Shift+Enter xuống dòng · Dữ liệu di chuyển chỉ mang tính mô phỏng</span>
                <span>{draft.length}/2000</span>
              </div>
            </div>
          </form>
        </section>

        {/* Right Column: Live Journey Canvas */}
        <ConciergeJourneyCanvas
          conversation={conversation}
          canvas={activeCanvas}
          customer={customer}
          authBusy={authBusy}
          authMessage={authMessage}
          onAuthSubmit={handleAuthSubmit}
          onLogout={handleLogout}
          onAttachConversation={handleAttachConversation}
          onSaveJourney={handleSaveJourney}
          onQuickPrompt={(prompt) => void sendMessage(prompt)}
          onNavigateAway={onNavigateAway}
        />
      </div>
    </RootTag>
  );
}
