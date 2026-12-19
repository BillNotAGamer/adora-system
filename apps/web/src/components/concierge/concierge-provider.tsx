"use client";

import { Sparkles } from "lucide-react";
import { usePathname } from "next/navigation";
import {
  Suspense,
  createContext,
  useCallback,
  useContext,
  useEffect,
  useReducer,
  useRef,
  useState,
  type Dispatch,
  type ReactNode,
} from "react";

import {
  atelierReducer,
  initialAtelierState,
  type AtelierAction,
} from "@/lib/concierge-atelier/engine";
import type { AtelierState } from "@/lib/concierge-atelier/types";
import { INITIAL_REFERENCE_DRAFT, type ReferenceDraft } from "@/lib/reference-session";
import type { SetStateAction } from "react";

export type CinematicMovementId = "01" | "02" | "03" | "04" | "05" | "06";

type CloseOptions = {
  fromPopstate?: boolean;
  navigating?: boolean;
};

type OpenContextOptions = {
  conversationId?: string;
  prompt?: string;
};

type Context = {
  referenceDraft: ReferenceDraft;
  setReferenceDraft: Dispatch<SetStateAction<ReferenceDraft>>;
  atelierState: AtelierState;
  atelierDispatch: Dispatch<AtelierAction>;
  isOpen: boolean;
  isMinimized: boolean;
  open: (origin: HTMLElement) => void;
  openWithContext: (origin: HTMLElement, options?: OpenContextOptions) => void;
  preferredConversationId: string | null;
  setPreferredConversationId: (id: string | null) => void;
  pendingPrompt: string | null;
  consumePendingPrompt: () => string | null;
  syncVersion: number;
  notifyConversationUpdated: () => void;
  minimize: (summaryTitle?: string) => void;
  restoreFromMinimize: () => void;
  close: (restore?: boolean, options?: CloseOptions) => void;
  menuOpen: boolean;
  setMenuOpen: (value: boolean) => void;
  cinematicMovement: CinematicMovementId | null;
  setCinematicMovement: (value: CinematicMovementId | null) => void;
};

const ConciergeContext = createContext<Context | null>(null);

export function useConcierge() {
  const c = useContext(ConciergeContext);
  if (!c) throw new Error("Concierge provider required");
  return c;
}

function restoreFocusAfterClose(
  originEl: HTMLElement | null,
  wasFloating: boolean,
  wasMobileMenu: boolean,
) {
  const pickAndFocus = (): boolean => {
    if (originEl?.isConnected && originEl.checkVisibility()) {
      originEl.focus({ preventScroll: true });
      return true;
    }
    const candidates = [
      wasFloating ? document.querySelector<HTMLElement>("a.concierge-floating") : null,
      wasMobileMenu
        ? document.querySelector<HTMLElement>('button[aria-controls="mobile-navigation"]')
        : null,
      document.querySelector<HTMLElement>("a.concierge-floating"),
      ...Array.from(document.querySelectorAll<HTMLElement>('header a[href="/"], main h1')),
    ];
    const fallback = candidates.find(
      (element): element is HTMLElement =>
        Boolean(element && element.checkVisibility() && !element.closest('[aria-hidden="true"]')),
    );
    if (fallback) {
      if (fallback.tagName === "H1") fallback.tabIndex = -1;
      fallback.focus({ preventScroll: true });
      return true;
    }
    return false;
  };

  requestAnimationFrame(() => {
    // Allow one extra animation frame for floating triggers that remount after isOpen becomes false
    if (!pickAndFocus()) {
      requestAnimationFrame(() => {
        pickAndFocus();
      });
    }
  });
}

function withoutOverlayHistoryFlag(rawState: unknown): Record<string, unknown> {
  if (!rawState || typeof rawState !== "object") return {};
  const copy = { ...(rawState as Record<string, unknown>) };
  delete copy.adoraConciergeOverlay;
  return copy;
}

function PathnameObserver({ onChange }: Readonly<{ onChange: (pathname: string) => void }>) {
  const pathname = usePathname();
  useEffect(() => {
    onChange(pathname);
  }, [pathname, onChange]);
  return null;
}

export function ConciergeProvider({ children }: Readonly<{ children: ReactNode }>) {
  const [referenceDraft, setReferenceDraft] = useState<ReferenceDraft>(INITIAL_REFERENCE_DRAFT);
  useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    const channel = new BroadcastChannel("adora-customer-session");
    channel.onmessage = () => setReferenceDraft(current => current.ownerId ? INITIAL_REFERENCE_DRAFT : current);
    return () => channel.close();
  }, []);
  const [atelierState, atelierDispatch] = useReducer(atelierReducer, initialAtelierState);
  const [isOpen, setOpen] = useState(false);
  const [isMinimized, setIsMinimized] = useState(false);
  const [minimizedTitle, setMinimizedTitle] = useState("Trợ lý ADORA");
  const [ConciergeModalHost, setConciergeModalHost] = useState<
    typeof import("./live-concierge-modal").default | null
  >(null);
  const [loadError, setLoadError] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [cinematicMovement, setCinematicMovement] = useState<CinematicMovementId | null>(null);
  const [preferredConversationId, setPreferredConversationId] = useState<string | null>(null);
  const [pendingPrompt, setPendingPrompt] = useState<string | null>(null);
  const pendingPromptRef = useRef<string | null>(null);
  const [syncVersion, setSyncVersion] = useState(0);

  const notifyConversationUpdated = useCallback(() => {
    setSyncVersion((v) => v + 1);
  }, []);

  const consumePendingPrompt = useCallback(() => {
    const val = pendingPromptRef.current;
    pendingPromptRef.current = null;
    setPendingPrompt(null);
    return val;
  }, []);

  const origin = useRef<HTMLElement | null>(null);
  const originWasFloating = useRef(false);
  const originWasMobileMenu = useRef(false);
  const [path, setPath] = useState<string>("/");
  const previousPath = useRef(path);
  const isOpenRef = useRef(isOpen);
  const handledPopFromCloseRef = useRef(false);
  const closingForNavigationRef = useRef(false);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    if (
      typeof window !== "undefined" &&
      (window.history.state as { adoraConciergeOverlay?: boolean } | null)?.adoraConciergeOverlay ===
        true
    ) {
      window.history.replaceState(
        withoutOverlayHistoryFlag(window.history.state),
        "",
        window.location.href,
      );
    }
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    isOpenRef.current = isOpen;
  }, [isOpen]);

  const ensureConciergeHostLoaded = useCallback(() => {
    if (!ConciergeModalHost) {
      setLoadError(false);
      void import("./live-concierge-modal")
        .then((module) => {
          if (mountedRef.current) setConciergeModalHost(() => module.default);
        })
        .catch(() => {
          if (mountedRef.current) setLoadError(true);
        });
    }
  }, [ConciergeModalHost]);

  const close = useCallback((restore = true, options?: CloseOptions) => {
    isOpenRef.current = false;
    setOpen(false);
    setIsMinimized(false);

    if (options?.navigating) {
      closingForNavigationRef.current = true;
      if (
        typeof window !== "undefined" &&
        (window.history.state as { adoraConciergeOverlay?: boolean } | null)
          ?.adoraConciergeOverlay === true
      ) {
        window.history.replaceState(
          withoutOverlayHistoryFlag(window.history.state),
          "",
          window.location.href,
        );
      }
      return;
    }

    if (
      !options?.fromPopstate &&
      typeof window !== "undefined" &&
      (window.history.state as { adoraConciergeOverlay?: boolean } | null)?.adoraConciergeOverlay ===
        true
    ) {
      handledPopFromCloseRef.current = true;
      window.history.back();
    }

    if (restore) {
      restoreFocusAfterClose(
        origin.current,
        originWasFloating.current,
        originWasMobileMenu.current,
      );
    }
  }, []);

  useEffect(() => {
    const onPopstate = (event: PopStateEvent) => {
      if (handledPopFromCloseRef.current) {
        handledPopFromCloseRef.current = false;
        return;
      }
      if (closingForNavigationRef.current) {
        closingForNavigationRef.current = false;
        isOpenRef.current = false;
        setOpen(false);
        return;
      }
      const wantsOverlay = Boolean(
        (event.state as { adoraConciergeOverlay?: boolean } | null)?.adoraConciergeOverlay,
      );
      const currentPathname = window.location.pathname;
      if (wantsOverlay && currentPathname !== "/ai-planner") {
        ensureConciergeHostLoaded();
        isOpenRef.current = true;
        setIsMinimized(false);
        setOpen(true);
      } else if (isOpenRef.current) {
        close(true, { fromPopstate: true });
      }
    };

    const onHashchange = () => {
      if (isOpenRef.current) {
        close(false, { navigating: true });
      }
    };

    const onDocumentClick = (event: MouseEvent) => {
      const link = (event.target as Element)?.closest("a[href]");
      if (
        link &&
        !link.hasAttribute("data-concierge-trigger") &&
        !event.defaultPrevented &&
        !event.ctrlKey &&
        !event.metaKey &&
        isOpenRef.current
      ) {
        close(false, { navigating: true });
      }
    };

    window.addEventListener("popstate", onPopstate);
    window.addEventListener("hashchange", onHashchange);
    document.addEventListener("click", onDocumentClick);
    return () => {
      window.removeEventListener("popstate", onPopstate);
      window.removeEventListener("hashchange", onHashchange);
      document.removeEventListener("click", onDocumentClick);
    };
  }, [close, ensureConciergeHostLoaded]);

  useEffect(() => {
    if (previousPath.current !== path) {
      previousPath.current = path;
      closingForNavigationRef.current = false;
      isOpenRef.current = false;
      setOpen(false);
      setIsMinimized(false);
      setMenuOpen(false);
    }
  }, [path]);

  const minimize = useCallback((summaryTitle?: string) => {
    isOpenRef.current = false;
    setOpen(false);
    setMinimizedTitle(summaryTitle || "Trợ lý ADORA");
    setIsMinimized(true);
    if (
      typeof window !== "undefined" &&
      (window.history.state as { adoraConciergeOverlay?: boolean } | null)?.adoraConciergeOverlay ===
        true
    ) {
      handledPopFromCloseRef.current = true;
      window.history.back();
    }
  }, []);

  const restoreFromMinimize = useCallback(() => {
    setIsMinimized(false);
    isOpenRef.current = true;
    setOpen(true);
    if (
      typeof window !== "undefined" &&
      (window.history.state as { adoraConciergeOverlay?: boolean } | null)
        ?.adoraConciergeOverlay !== true
    ) {
      const baseState = withoutOverlayHistoryFlag(window.history.state);
      window.history.pushState(
        { ...baseState, adoraConciergeOverlay: true },
        "",
        window.location.href,
      );
    }
    ensureConciergeHostLoaded();
  }, [ensureConciergeHostLoaded]);

  const open = useCallback(
    (element: HTMLElement) => {
      const currentPathname = typeof window !== "undefined" ? window.location.pathname : path;
      if (currentPathname === "/ai-planner") {
        const focusTarget = document.querySelector<HTMLElement>(
          "[data-v2-composer-input], #cxp04-composer-input, [data-cxp04-start-btn], main h1",
        );
        focusTarget?.focus();
        return;
      }
      if (isOpenRef.current) return;

      origin.current = element;
      originWasFloating.current = element.classList.contains("concierge-floating");
      originWasMobileMenu.current = Boolean(element.closest("#mobile-navigation"));
      closingForNavigationRef.current = false;

      isOpenRef.current = true;
      setMenuOpen(false);
      setIsMinimized(false);
      setOpen(true);

      if (
        typeof window !== "undefined" &&
        (window.history.state as { adoraConciergeOverlay?: boolean } | null)
          ?.adoraConciergeOverlay !== true
      ) {
        const baseState = withoutOverlayHistoryFlag(window.history.state);
        window.history.pushState(
          { ...baseState, adoraConciergeOverlay: true },
          "",
          window.location.href,
        );
      }

      ensureConciergeHostLoaded();
    },
    [ensureConciergeHostLoaded, path],
  );

  const openWithContext = useCallback(
    (element: HTMLElement, options?: OpenContextOptions) => {
      if (options?.conversationId) {
        setPreferredConversationId(options.conversationId);
        try {
          window.sessionStorage.setItem("adora.v2.activeConversationId", options.conversationId);
        } catch {
          // ignore storage quota errors
        }
      }
      if (options?.prompt) {
        pendingPromptRef.current = options.prompt;
        setPendingPrompt(options.prompt);
      }
      open(element);
    },
    [open],
  );

  return (
    <ConciergeContext
      value={{
        referenceDraft,
        setReferenceDraft,
        atelierState,
        atelierDispatch,
        isOpen,
        isMinimized,
        menuOpen,
        setMenuOpen,
        cinematicMovement,
        setCinematicMovement,
        minimize,
        restoreFromMinimize,
        close,
        open,
        openWithContext,
        preferredConversationId,
        setPreferredConversationId,
        pendingPrompt,
        consumePendingPrompt,
        syncVersion,
        notifyConversationUpdated,
      }}
    >
      <Suspense fallback={null}>
        <PathnameObserver onChange={setPath} />
      </Suspense>
      {children}
      {isOpen && path !== "/ai-planner" ? (
        ConciergeModalHost ? (
          <ConciergeModalHost />
        ) : (
          <div role="status" className="concierge-floating">
            {loadError ? "Không mở được Trợ lý ADORA." : "Đang mở Trợ lý ADORA…"}{" "}
            <a href="/ai-planner" onClick={() => close(false, { navigating: true })}>
              Mở trang đầy đủ
            </a>
            <button type="button" onClick={() => close(true)}>
              Đóng
            </button>
          </div>
        )
      ) : null}
      {isMinimized && !isOpen && path !== "/ai-planner" ? (
        <div className="v2-minimized-dock" role="region" aria-label="Tiếp tục với Trợ lý ADORA" data-v2-minimized-dock>
          <button
            type="button"
            className="v2-minimized-resume"
            onClick={restoreFromMinimize}
            data-v2-resume-btn
          >
            <Sparkles aria-hidden="true" width={14} height={14} />
            <span>Tiếp tục: {minimizedTitle}</span>
          </button>
          <button
            type="button"
            className="v2-minimized-close"
            aria-label="Đóng thanh thu gọn"
            onClick={() => setIsMinimized(false)}
          >
            ×
          </button>
        </div>
      ) : null}
    </ConciergeContext>
  );
}
