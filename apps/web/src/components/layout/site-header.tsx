"use client";

import { LogOut, Menu, User, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useConcierge } from "@/components/concierge/concierge-provider";
import { ConciergeTrigger } from "@/components/concierge/concierge-trigger";
import {
  broadcastCustomerAuthChange,
  loadCustomerSession,
  type CustomerSessionUser,
} from "@/lib/account-client";

export type NavSection =
  | "discover"
  | "destinations"
  | "journey"
  | "experiences"
  | "trips"
  | "account";

const navigation: { href: string; label: string; section?: NavSection }[] = [
  { href: "/discover", label: "Khám phá", section: "discover" },
  { href: "/destinations", label: "Điểm đến", section: "destinations" },
  { href: "/journey", label: "Hành trình", section: "journey" },
  { href: "/experiences", label: "Trải nghiệm", section: "experiences" },
  { href: "/trips", label: "Chuyến đi mẫu", section: "trips" },
];

type SiteHeaderProps = {
  /** `overlay` sits on top of a dark hero; `cinematic` pins cleanly above the dark scrollytelling stage; `solid` is used on light editorial pages. */
  tone?: "overlay" | "solid" | "cinematic";
  /** Marks the matching primary link with `aria-current` and a visible indicator. */
  current?: NavSection;
};

export function SiteHeader({ tone = "overlay", current }: Readonly<SiteHeaderProps>) {
  const { menuOpen: isOpen, setMenuOpen: updateMenu } = useConcierge();
  const [member, setMember] = useState<CustomerSessionUser | null>(null);
  const [signingOut, setSigningOut] = useState(false);

  useEffect(() => {
    let active = true;
    const syncMember = () => {
      void loadCustomerSession()
        .then((user) => {
          if (active) setMember(user);
        })
        .catch(() => {
          // Unknown is not signed out: keep showing the current member.
        });
    };
    syncMember();

    const onCustom = () => syncMember();
    window.addEventListener("adora:customer-auth-changed", onCustom);
    let channel: BroadcastChannel | null = null;
    if (typeof BroadcastChannel !== "undefined") {
      try {
        channel = new BroadcastChannel("adora-customer-session");
        channel.onmessage = () => syncMember();
      } catch {
        channel = null;
      }
    }
    return () => {
      active = false;
      window.removeEventListener("adora:customer-auth-changed", onCustom);
      channel?.close();
    };
  }, []);

  const handleQuickLogout = async () => {
    if (signingOut) return;
    setSigningOut(true);
    try {
      await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "logout" }),
      });
      setMember(null);
      updateMenu(false);
      broadcastCustomerAuthChange();
    } finally {
      setSigningOut(false);
    }
  };

  const isOverlay = tone === "overlay";
  const isCinematic = tone === "cinematic";
  const isDark = isOverlay || isCinematic;

  const headerClass = isCinematic
    ? "fixed inset-x-0 top-0 z-40 border-b border-[#f4efe6]/18 bg-gradient-to-b from-[#080c0a]/80 via-[#080c0a]/42 to-transparent text-[#f4efe6] backdrop-blur-[2px]"
    : isOverlay
      ? "absolute inset-x-0 top-0 z-40 border-b border-white/18 text-white"
      : "relative z-40 border-b border-[var(--adora-hairline)] bg-[var(--adora-paper)] text-[var(--adora-ink)]";
  const linkClass = isDark
    ? "text-xs font-semibold tracking-[0.08em] text-white/82 transition-colors hover:text-white"
    : "text-xs font-semibold tracking-[0.08em] text-[var(--adora-text-secondary)] transition-colors hover:text-[var(--adora-ink)]";
  const ctaClass = isDark
    ? "inline-flex min-h-11 items-center border border-white/55 bg-[#080c0a]/35 px-4 text-xs font-bold tracking-[0.1em] transition-colors hover:bg-white hover:text-[var(--adora-ink)]"
    : "inline-flex min-h-11 items-center border border-[var(--adora-ink)] px-4 text-xs font-bold tracking-[0.1em] transition-colors hover:bg-[var(--adora-ink)] hover:text-[var(--adora-paper)]";
  const memberBtnClass = isDark
    ? "inline-flex min-h-11 items-center gap-2 border border-white/35 bg-white/8 px-3.5 text-xs font-semibold tracking-[0.05em] text-white transition-colors hover:bg-white hover:text-[var(--adora-ink)]"
    : "inline-flex min-h-11 items-center gap-2 border border-[var(--adora-hairline)] bg-[var(--adora-ivory)] px-3.5 text-xs font-semibold tracking-[0.05em] text-[var(--adora-ink)] transition-colors hover:border-[var(--adora-ink)]";
  const toggleClass = isDark
    ? "inline-flex size-11 items-center justify-center border border-white/40 bg-[#080c0a]/35 lg:hidden"
    : "inline-flex size-11 items-center justify-center border border-[var(--adora-ink)]/40 lg:hidden";
  const panelClass = isCinematic
    ? "border-t border-[#f4efe6]/18 bg-[#0b0e0c]/96 text-[#f4efe6] backdrop-blur-md"
    : isOverlay
      ? "border-t border-white/18 bg-[var(--adora-ink)] text-white"
      : "border-t border-[var(--adora-hairline)] bg-[var(--adora-ivory)] text-[var(--adora-ink)]";
  const panelLinkClass = isDark ? "border-b border-white/14" : "border-b border-[var(--adora-hairline)]";

  return (
    <header className={headerClass}>
      <div
        className={
          isCinematic
            ? "flex h-20 w-full items-center justify-between px-[clamp(1.25rem,4vw,3.75rem)] lg:h-24"
            : "adora-container flex h-20 items-center justify-between lg:h-24"
        }
      >
        <Link
          href="/"
          className="text-base font-bold tracking-[0.36em] sm:text-lg"
          aria-label="ADORA — trang chủ"
        >
          ADORA
        </Link>

        <nav aria-label="Điều hướng chính" className="hidden items-center gap-6 xl:gap-7 lg:flex">
          {navigation.map((item) => {
            const isCurrent = item.section !== undefined && item.section === current;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={isCurrent ? "page" : undefined}
                className={`${linkClass} ${isCurrent ? "border-b border-[var(--adora-gold)] pb-1 !text-inherit" : ""}`}
              >
                {item.label}
              </Link>
            );
          })}
          {member ? (
            <Link
              href="/account"
              aria-current={current === "account" ? "page" : undefined}
              className={`${memberBtnClass} ${current === "account" ? "!border-[var(--adora-gold)]" : ""}`}
              data-header-account-link
            >
              <User className="size-3.5" aria-hidden="true" />
              <span className="max-w-[9rem] truncate">{member.display_name}</span>
            </Link>
          ) : (
            <Link href="/login" className={memberBtnClass} data-header-login-link>
              <User className="size-3.5" aria-hidden="true" />
              <span>Đăng nhập</span>
            </Link>
          )}
          <ConciergeTrigger href="/ai-planner" className={ctaClass}>
            Trợ lý ADORA
          </ConciergeTrigger>
        </nav>

        <button
          type="button"
          className={toggleClass}
          aria-expanded={isOpen}
          aria-controls="mobile-navigation"
          aria-label={isOpen ? "Đóng trình đơn" : "Mở trình đơn"}
          onClick={() => updateMenu(!isOpen)}
        >
          {isOpen ? <X className="size-5" aria-hidden="true" /> : <Menu className="size-5" aria-hidden="true" />}
        </button>
      </div>

      <nav
        id="mobile-navigation"
        aria-label="Điều hướng di động"
        className={`${isOpen ? "grid" : "hidden"} ${panelClass} px-[var(--adora-gutter)] py-7 lg:hidden`}
      >
        {navigation.map((item) => {
          const isCurrent = item.section !== undefined && item.section === current;
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={isCurrent ? "page" : undefined}
              className={`${panelLinkClass} flex min-h-12 items-center py-3 text-sm font-medium`}
              onClick={() => updateMenu(false)}
            >
              {item.label}
            </Link>
          );
        })}

        {member ? (
          <>
            <Link
              href="/account"
              aria-current={current === "account" ? "page" : undefined}
              className={`${panelLinkClass} flex min-h-12 items-center justify-between py-3 text-sm font-semibold`}
              onClick={() => updateMenu(false)}
              data-mobile-account-link
            >
              <span>Tài khoản · {member.display_name}</span>
              <User className="size-4" aria-hidden="true" />
            </Link>
            <button
              type="button"
              onClick={() => void handleQuickLogout()}
              disabled={signingOut}
              className={`${panelLinkClass} flex min-h-12 items-center justify-between py-3 text-left text-sm font-medium opacity-85`}
              data-mobile-logout-btn
            >
              <span>{signingOut ? "Đang đăng xuất…" : "Đăng xuất"}</span>
              <LogOut className="size-4" aria-hidden="true" />
            </button>
          </>
        ) : (
          <Link
            href="/login"
            className={`${panelLinkClass} flex min-h-12 items-center justify-between py-3 text-sm font-semibold`}
            onClick={() => updateMenu(false)}
            data-mobile-login-link
          >
            <span>Đăng nhập / Tài khoản</span>
            <User className="size-4" aria-hidden="true" />
          </Link>
        )}

        <ConciergeTrigger
          href="/ai-planner"
          className={`${isDark ? "light-cta" : "dark-cta"} mt-6 inline-flex min-h-12 items-center justify-center px-5 text-xs font-bold tracking-[0.1em]`}
          onClick={() => updateMenu(false)}
        >
          Trợ lý ADORA
        </ConciergeTrigger>
      </nav>
    </header>
  );
}
