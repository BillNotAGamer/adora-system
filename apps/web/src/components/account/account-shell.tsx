"use client";

import {
  CheckCircle2,
  Compass,
  FileText,
  LogOut,
  Map,
  MessageSquare,
  Receipt,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  User,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import "@/components/account/v2-account.css";
import { useConcierge } from "@/components/concierge/concierge-provider";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import {
  broadcastCustomerAuthChange,
  buildAuthHref,
  loadCustomerSession,
  type CustomerSessionUser,
} from "@/lib/account-client";

export type AccountSectionId =
  | "overview"
  | "journeys"
  | "conversations"
  | "orders"
  | "documents"
  | "profile"
  | "security";

const NAV_ITEMS: Array<{
  id: AccountSectionId;
  href: string;
  label: string;
  icon: typeof Compass;
}> = [
  { id: "overview", href: "/account", label: "Tổng quan", icon: Compass },
  { id: "journeys", href: "/account/journeys", label: "Hành trình", icon: Map },
  { id: "conversations", href: "/account/conversations", label: "Lịch sử trò chuyện", icon: MessageSquare },
  { id: "orders", href: "/account/orders", label: "Đơn hàng", icon: Receipt },
  { id: "documents", href: "/account/documents", label: "Tài liệu & biên nhận", icon: FileText },
  { id: "profile", href: "/account/profile", label: "Thông tin cá nhân", icon: User },
  { id: "security", href: "/account/security", label: "Bảo mật", icon: ShieldCheck },
];

interface AccountShellProps {
  section: AccountSectionId;
  title: string;
  subtitle: string;
  children: (customer: CustomerSessionUser, refreshMember: () => Promise<void>) => ReactNode;
}

export function AccountShell({
  section,
  title,
  subtitle,
  children,
}: Readonly<AccountShellProps>) {
  const router = useRouter();
  const pathname = usePathname();
  const { openWithContext } = useConcierge();

  const [customer, setCustomer] = useState<CustomerSessionUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [signingOut, setSigningOut] = useState(false);

  const hydrate = useCallback(async () => {
    try {
      const user = await loadCustomerSession();
      if (!user) {
        const loginUrl = buildAuthHref("/login", { returnTo: pathname || "/account" });
        router.replace(loginUrl);
        return;
      }
      setCustomer(user);
      setLoadFailed(false);
    } catch {
      setLoadFailed(true);
    } finally {
      setLoading(false);
    }
  }, [pathname, router]);

  useEffect(() => {
    const timer = window.setTimeout(() => void hydrate(), 0);
    return () => window.clearTimeout(timer);
  }, [hydrate]);

  useEffect(() => {
    const onAuthChanged = () => {
      void loadCustomerSession()
        .then((user) => {
          if (!user) {
            router.replace("/login?expired=1");
          } else {
            setCustomer(user);
          }
        })
        .catch(() => {
          // Unknown is not signed out: keep the current page.
        });
    };
    window.addEventListener("adora:customer-auth-changed", onAuthChanged);
    return () => window.removeEventListener("adora:customer-auth-changed", onAuthChanged);
  }, [router]);

  const handleLogout = async () => {
    if (signingOut) return;
    setSigningOut(true);
    try {
      await fetch("/api/customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "logout" }),
      });
      broadcastCustomerAuthChange();
      router.replace("/login");
    } finally {
      setSigningOut(false);
    }
  };

  return (
    <div className="v2a-account-page" data-v2a-account-shell={section}>
      <SiteHeader tone="solid" current="account" />

      <section className="v2a-account-hero">
        <div className="v2a-account-container py-8 sm:py-10">
          <div className="flex flex-wrap items-end justify-between gap-6">
            <div>
              <p className="v2a-eyebrow">Tài khoản ADORA</p>
              <h1 className="v2a-serif mt-2 text-[clamp(1.9rem,3.6vw,2.9rem)] leading-[1.06] text-[#f6f2ea]">
                {title}
              </h1>
              <p className="mt-2 max-w-2xl text-sm leading-6 text-[#d5cec1]">{subtitle}</p>
            </div>

            {customer ? (
              <div className="flex flex-wrap items-center gap-2.5">
                {customer.email_verified ? (
                  <span
                    className="inline-flex items-center gap-1.5 border border-[#b89352]/40 bg-[#183128] px-3 py-1.5 text-xs font-semibold text-[#cbe5d7]"
                    data-v2a-verified-badge
                  >
                    <CheckCircle2 className="size-3.5" aria-hidden="true" />
                    Email đã xác minh
                  </span>
                ) : (
                  <Link
                    href="/account/security"
                    className="inline-flex items-center gap-1.5 border border-[#e3b963]/45 bg-[#352a16] px-3 py-1.5 text-xs font-semibold text-[#f3d89c] hover:bg-[#49391d]"
                    data-v2a-unverified-badge
                  >
                    <ShieldAlert className="size-3.5" aria-hidden="true" />
                    Chưa xác minh email
                  </Link>
                )}

                <button
                  type="button"
                  className="v2a-btn-gold v2a-btn-sm"
                  onClick={(e) => openWithContext(e.currentTarget)}
                  data-v2a-open-concierge
                >
                  <Sparkles className="size-3.5" aria-hidden="true" />
                  Mở Trợ lý ADORA
                </button>

                <button
                  type="button"
                  className="inline-flex min-h-9.5 items-center gap-1.5 border border-white/25 px-3 !text-xs font-semibold text-[#f4efe6] transition-colors hover:bg-white hover:text-[#0d1411]"
                  disabled={signingOut}
                  onClick={() => void handleLogout()}
                  data-v2a-signout-btn
                >
                  <LogOut className="size-3.5" aria-hidden="true" />
                  {signingOut ? "Đang đăng xuất…" : "Đăng xuất"}
                </button>
              </div>
            ) : null}
          </div>
        </div>
      </section>

      <main id="main-content" className="v2a-account-container">
        <div className="v2a-account-layout">
          <nav aria-label="Điều hướng tài khoản" className="v2a-sidebar" data-v2a-account-nav>
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isCurrent = item.id === section;
              return (
                <Link
                  key={item.id}
                  href={item.href}
                  aria-current={isCurrent ? "page" : undefined}
                  className="v2a-nav-link"
                  data-v2a-nav-item={item.id}
                >
                  <Icon className="size-4 shrink-0" aria-hidden="true" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <div className="min-w-0 v2a-enter">
            {loadFailed && !customer ? (
              <section className="v2a-surface grid justify-items-start gap-3" role="alert">
                <p className="text-sm text-[var(--v2a-ink-muted)]">
                  Chưa kết nối được tài khoản của bạn. Bạn vẫn đang đăng nhập, hãy thử lại.
                </p>
                <button
                  type="button"
                  className="v2a-btn-outline v2a-btn-sm"
                  onClick={() => void hydrate()}
                >
                  Thử lại
                </button>
              </section>
            ) : loading || !customer ? (
              <section className="v2a-surface" aria-busy="true">
                <p className="text-sm text-[var(--v2a-ink-muted)]">
                  Đang tải tài khoản của bạn…
                </p>
              </section>
            ) : (
              children(customer, hydrate)
            )}
          </div>
        </div>
      </main>

      <SiteFooter />
    </div>
  );
}
