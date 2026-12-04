"use client";

import { ArrowUpRight, Bookmark, Compass, Sparkles } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import "@/components/journey/v2-journey.css";
import { useConcierge } from "@/components/concierge/concierge-provider";
import { JourneyWorkspaceSkeleton } from "@/components/journey/personal-journey-workspace";
import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import type { ConciergeConversationSummary } from "@/lib/concierge-v2";
import { sessionSchema, type Customer } from "@/lib/customer-contract";
import { travelDate } from "@/lib/travel-presentation";

interface SavedJourneyItem {
  id: string;
  title: string;
  revision: number;
  updated_at: string;
  request?: { cluster?: string; days?: number };
}

const PILOT_QUICK_STARTS = [
  {
    cluster: "dalat",
    name: "Đà Lạt",
    subtitle: "Cao nguyên thông xanh · 3 ngày · Nhịp chậm",
  },
  {
    cluster: "hanoi",
    name: "Hà Nội",
    subtitle: "Phố cổ & bảo tàng di sản · 3 ngày · Cân bằng",
  },
  {
    cluster: "danang-hoian",
    name: "Đà Nẵng – Hội An",
    subtitle: "Duyên hải & phố cổ tách biệt · 3 ngày · Cân bằng",
  },
] as const;

function JourneyHubInner() {
  const router = useRouter();
  const params = useSearchParams();
  const { open } = useConcierge();

  const [conversations, setConversations] = useState<ConciergeConversationSummary[]>([]);
  const [savedJourneys, setSavedJourneys] = useState<SavedJourneyItem[]>([]);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [creating, setCreating] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const startClusterWorkspace = async (cluster: "dalat" | "hanoi" | "danang-hoian") => {
    setCreating(cluster);
    setError("");
    try {
      const createResp = await fetch("/api/customer/concierge?action=create", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ai_consent: false }),
      });
      if (!createResp.ok) throw new Error("Không khởi tạo được không gian hành trình.");
      const created = (await createResp.json()) as { id: string; revision: number };

      const initResp = await fetch(`/api/customer/concierge?action=workspace&id=${created.id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          expected_revision: created.revision,
          destination_cluster: cluster,
          origin: "SGN",
          days: 3,
          pace: cluster === "dalat" ? "slow" : "balanced",
          travelers: 2,
        }),
      });
      if (!initResp.ok) throw new Error("Không ghép được lịch trình khởi đầu.");
      try {
        window.sessionStorage.setItem("adora.v2.activeConversationId", created.id);
      } catch {
        // ignore
      }
      router.replace(`/journey/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Khởi tạo Workspace thất bại.");
      setCreating(null);
    }
  };

  useEffect(() => {
    const destParam = params.get("destination");
    if (destParam === "dalat" || destParam === "hanoi" || destParam === "danang-hoian") {
      const timer = window.setTimeout(() => {
        void startClusterWorkspace(destParam);
      }, 0);
      return () => window.clearTimeout(timer);
    }

    let active = true;
    (async () => {
      try {
        const [listResp, authResp] = await Promise.all([
          fetch("/api/customer/concierge?action=list", { cache: "no-store" }),
          fetch("/api/customer", { cache: "no-store" }),
        ]);
        if (listResp.ok && active) {
          setConversations((await listResp.json()) as ConciergeConversationSummary[]);
        }
        if (authResp.ok && active) {
          const parsed = sessionSchema.parse(await authResp.json());
          setCustomer(parsed.user);
          if (parsed.user) {
            const jResp = await fetch("/api/customer?resource=journeys", {
              cache: "no-store",
              headers: { "X-Adora-Expected-Customer": parsed.user.id },
            });
            if (jResp.ok && active) {
              setSavedJourneys((await jResp.json()) as SavedJourneyItem[]);
            }
          }
        }
      } catch {
        if (active) setError("Chưa thể tải danh sách hành trình hiện có.");
      } finally {
        if (active) setLoading(false);
      }
    })();

    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params]);

  const destParam = params.get("destination");
  const isAutoLaunchingCluster =
    destParam === "dalat" || destParam === "hanoi" || destParam === "danang-hoian";

  if ((isAutoLaunchingCluster || creating) && !error) {
    return (
      <div className="v2j-page">
        <SiteHeader tone="solid" current="journey" />
        <main id="main-content" className="min-h-[100dvh] overflow-x-clip" data-v2j-journey-hub>
          <JourneyWorkspaceSkeleton label="Đang khởi tạo Không gian Hành trình Cá nhân" />
        </main>
        <SiteFooter />
      </div>
    );
  }

  return (
    <div className="v2j-page">
      <SiteHeader tone="solid" current="journey" />
      <main id="main-content" className="v2j-container min-h-[100dvh] py-14 sm:py-20" data-v2j-journey-hub>
        <div className="flex flex-wrap items-end justify-between gap-6 border-b border-[var(--v2j-hairline)] pb-8">
          <div>
            <p className="v2j-eyebrow v2j-eyebrow--sage">Không gian Hành trình Cá nhân</p>
            <h1 className="v2j-serif mt-3 text-[clamp(2.4rem,5vw,4.2rem)] leading-[0.98]">
              Tiếp tục hồ sơ chuyến đi của bạn.
            </h1>
          </div>
          <button
            type="button"
            className="v2j-btn-gold"
            onClick={(e) => open(e.currentTarget)}
          >
            <Sparkles className="size-4" aria-hidden="true" />
            Tạo mới bằng AI Concierge
          </button>
        </div>

        {error ? (
          <div className="v2j-alert v2j-alert--error mt-6" role="alert">
            {error}
          </div>
        ) : null}

        {creating ? (
          <div className="v2j-dossier-card v2j-dossier-card--ivory mt-8">
            <p className="v2j-eyebrow">Đang khởi tạo Hồ sơ Hành trình</p>
            <p className="mt-2 text-sm text-[var(--v2j-ink-muted)]">
              Đang đối chiếu phương tiện mô phỏng và ghép khung ngày có nguồn từ máy chủ ADORA…
            </p>
          </div>
        ) : loading ? (
          <div className="v2j-dossier-card v2j-dossier-card--ivory mt-8">
            <p className="text-sm text-[var(--v2j-ink-muted)]">Đang đồng bộ danh sách hành trình…</p>
          </div>
        ) : (
          <div className="mt-10 grid gap-12">
            {/* Active Concierge / Workspace Sessions */}
            {conversations.length > 0 ? (
              <section aria-labelledby="active-ws-heading">
                <h2 id="active-ws-heading" className="v2j-serif text-3xl">
                  Hành trình đang thiết kế ({conversations.length})
                </h2>
                <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {conversations.map((item) => (
                    <Link
                      key={item.id}
                      href={`/journey/${item.id}`}
                      className="v2j-catalog-row"
                      data-v2j-resume-workspace={item.id}
                    >
                      <div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="v2j-pill v2j-pill--pilot">
                            Phiên bản #{item.revision}
                          </span>
                          <span className="v2j-pill">
                            {item.owner_scope === "authenticated" ? "Tài khoản" : "Ẩn danh"}
                          </span>
                        </div>
                        <h3 className="v2j-serif mt-3 text-2xl">{item.title}</h3>
                        <p className="mt-1 text-xs text-[var(--v2j-ink-muted)]">
                          {item.destination_name ?? "Đang khám phá"}
                          {item.days ? ` · ${item.days} ngày` : ""}
                        </p>
                      </div>
                      <span className="inline-flex items-center gap-1.5 text-xs font-bold tracking-[0.1em] uppercase text-[var(--v2j-forest)]">
                        Mở Workspace
                        <ArrowUpRight className="size-3.5" aria-hidden="true" />
                      </span>
                    </Link>
                  ))}
                </div>
              </section>
            ) : null}

            {/* Saved Journeys (Authenticated Customer) */}
            {customer && savedJourneys.length > 0 ? (
              <section aria-labelledby="saved-journeys-heading">
                <h2 id="saved-journeys-heading" className="v2j-serif text-3xl">
                  Hành trình đã lưu ({savedJourneys.length})
                </h2>
                <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {savedJourneys.map((sj) => (
                    <div
                      key={sj.id}
                      className="v2j-catalog-row"
                      data-v2j-saved-item={sj.id}
                    >
                      <div>
                        <span className="v2j-pill v2j-pill--pilot">
                          <Bookmark className="size-3" aria-hidden="true" />
                          Đã lưu · #{sj.revision}
                        </span>
                        <h3 className="v2j-serif mt-3 text-2xl">{sj.title}</h3>
                        <p className="mt-1 text-xs text-[var(--v2j-ink-muted)]">
                          Cập nhật: {travelDate(sj.updated_at.slice(0, 10))}
                        </p>
                      </div>
                      <Link
                        href={`/checkout?journey=${sj.id}`}
                        className="v2j-btn-primary v2j-btn-sm w-full"
                      >
                        Checkout · Travel Dossier →
                      </Link>
                    </div>
                  ))}
                </div>
              </section>
            ) : null}

            {/* Quick-start a supported Pilot Cluster Workspace */}
            <section aria-labelledby="quickstart-heading">
              <p className="v2j-eyebrow v2j-eyebrow--sage">Khởi tạo nhanh</p>
              <h2 id="quickstart-heading" className="v2j-serif mt-2 text-3xl">
                Bắt đầu trực tiếp từ 3 cụm hỗ trợ lập kế hoạch
              </h2>
              <div className="mt-5 grid gap-4 sm:grid-cols-3">
                {PILOT_QUICK_STARTS.map((item) => (
                  <div key={item.cluster} className="v2j-catalog-row">
                    <div>
                      <span className="v2j-pill v2j-pill--pilot">Hỗ trợ đầy đủ</span>
                      <h3 className="v2j-serif mt-3 text-2xl">{item.name}</h3>
                      <p className="mt-1 text-xs text-[var(--v2j-ink-muted)]">{item.subtitle}</p>
                    </div>
                    <button
                      type="button"
                      className="v2j-btn-primary v2j-btn-sm w-full"
                      data-v2j-quickstart={item.cluster}
                      onClick={() => void startClusterWorkspace(item.cluster)}
                    >
                      <Compass className="size-3.5" aria-hidden="true" />
                      Mở Workspace {item.name}
                    </button>
                  </div>
                ))}
              </div>
            </section>
          </div>
        )}
      </main>
      <SiteFooter />
    </div>
  );
}

export default function JourneyHubPage() {
  return (
    <Suspense
      fallback={
        <div className="v2j-page">
          <SiteHeader tone="solid" current="journey" />
          <main id="main-content" className="min-h-[100dvh] overflow-x-clip">
            <JourneyWorkspaceSkeleton />
          </main>
          <SiteFooter />
        </div>
      }
    >
      <JourneyHubInner />
    </Suspense>
  );
}
