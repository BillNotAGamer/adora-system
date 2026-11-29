"use client";

import { useEffect, useId, useRef } from "react";

import "@/components/concierge/concierge-v2.css";
import { useConcierge } from "@/components/concierge/concierge-provider";
import { LiveConciergeExperience } from "@/components/concierge/live-concierge-experience";

/**
 * Full-viewport immersive modal <dialog> host for ADORA V2-01 Live Travel Concierge.
 * Preserves homepage scroll position, inert background isolation, focus trapping & restoration,
 * Escape handling, and Minimize/Resume dock behavior.
 */
export default function LiveConciergeModal() {
  const { close, minimize } = useConcierge();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    const element = dialogRef.current;
    if (!element) return;
    const root = document.documentElement;
    const previousOverflow = root.style.overflow;
    const previousOverscroll = root.style.overscrollBehavior;
    root.style.overflow = "hidden";
    root.style.overscrollBehavior = "contain";

    if (!element.open && typeof element.showModal === "function") {
      element.showModal();
    }
    const focusTarget =
      element.querySelector<HTMLElement>("[data-v2-composer-input]") ??
      headingRef.current ??
      element;
    focusTarget.focus({ preventScroll: true });

    const frame = requestAnimationFrame(() => {
      performance.mark("adora-concierge-painted");
    });

    return () => {
      cancelAnimationFrame(frame);
      if (element.open) element.close();
      root.style.overflow = previousOverflow;
      root.style.overscrollBehavior = previousOverscroll;
    };
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className="v2-concierge-dialog"
      aria-labelledby={titleId}
      aria-describedby={descId}
      aria-modal="true"
      data-v2-concierge-modal
      onCancel={(event) => {
        event.preventDefault();
        close(true);
      }}
      onClick={(event) => {
        // Click directly on backdrop closes modal cleanly
        if (event.target === event.currentTarget) {
          close(true);
        }
      }}
      onKeyDown={(event) => {
        if (event.key !== "Tab") return;
        const controls = Array.from(
          event.currentTarget.querySelectorAll<HTMLElement>(
            'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), summary, [tabindex="0"]',
          ),
        ).filter((el) => el.checkVisibility());
        const first = controls[0];
        const last = controls.at(-1);
        if (!first || !last) return;
        if (
          event.shiftKey &&
          (document.activeElement === first ||
            document.activeElement === headingRef.current ||
            document.activeElement === event.currentTarget)
        ) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }}
    >
      <p id={descId} className="sr-only">
        Không gian ADORA Travel Concierge trò chuyện tiếng Việt và cập nhật bảng Hành trình sống.
        Nhấn Escape hoặc nút Đóng để trở về đúng vị trí trước đó trên trang chủ.
      </p>
      <div className="v2-modal-frame">
        <LiveConciergeExperience
          variant="modal"
          titleId={titleId}
          headingRef={headingRef}
          onClose={() => close(true)}
          onMinimize={(summaryTitle) => minimize(summaryTitle)}
          onNavigateAway={() => close(false, { navigating: true })}
        />
      </div>
    </dialog>
  );
}
