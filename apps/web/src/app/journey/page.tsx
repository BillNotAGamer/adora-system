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
import { customerFetch, readCustomerSession, responseMessage } from "@/lib/customer-session";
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
    subtitle: "Rừng thông và hồ · 3 ngày · Nhịp chậm",
  },
  {
    cluster: "hanoi",
    name: "Hà Nội",
    subtitle: "Phố cổ & bảo tàng · 3 ngày · Cân bằng",
  },
  {
    cluster: "danang-hoian",
    name: "Đà Nẵng – Hội An",
    subtitle: "Biển & phố cổ · 3 ngày · Cân bằng",
  },
] as const;

function JourneyHubInner() {
  const router = useRouter();
  const params = useSearchParams();
  const { open } = useConcierge();

  const [conversations, setConversations] = useState<ConciergeConversationSummary[]>([]);
  const [savedJourneys, setSavedJourneys] = useState<SavedJourneyItem[]>([]);
  const [creating, setCreating] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const startClusterWorkspace = async (cluster: "dalat" | "hanoi" | "danang-hoian") => {
    setCreating(cluster);
    setError("");
    try {
      const createResp = await customerFetch("/api/customer/concierge?action=create", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ai_consent: false }),
      });
      if (!createResp.ok) {
        throw new Error(
          await responseMessage(createResp, "Chưa mở được Không gian hành trình. Vui lòng thử lại."),
        );
      }
      const created = (await createResp.json()) as { id: string; revision: number };

      const initResp = await customerFetch(`/api/customer/concierge?action=workspace&id=${created.id}`, {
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
      if (!initResp.ok) {
        throw new Error(
          await responseMessage(initResp, "Chưa dựng được lịch trình đầu tiên. Vui lòng thử lại."),
        );
      }
      try {
        window.sessionStorage.setItem("adora.v2.activeConversationId", created.id);
      } catch {
        // ignore
      }
      router.replace(`/journey/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chưa tạo được lịch trình.");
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
        const session = await readCustomerSession();
        if (session.state === "unavailable") throw new Error();
        const [listResp, savedResp] = await Promise.all([
          customerFetch("/api/customer/concierge?action=list"),
          session.state === "member"
            ? customerFetch("/api/customer?resource=journeys", {}, session.user.id)
            : null,
        ]);
        if (!listResp.ok || (savedResp && !savedResp.ok)) throw new Error();
        const drafts = (await listResp.json()) as ConciergeConversationSummary[];
        const saved = savedResp ? ((await savedResp.json()) as SavedJourneyItem[]) : [];
        if (!active) return;
        const savedIds = new Set(saved.map((item) => item.id));
        setSavedJourneys(saved);
        // A draft that was saved is listed once, as the journey it became.
        setConversations(
          drafts.filter((item) => !item.saved_journey_id || !savedIds.has(item.saved_journey_id)),
        );
      } catch {
        if (active) setError("Chưa tải được danh sách hành trình.");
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
          <JourneyWorkspaceSkeleton label="Đang mở Không gian hành trình" />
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
            <p className="v2j-eyebrow v2j-eyebrow--sage">Không gian hành trình</p>
            <h1 className="v2j-serif mt-3 text-[clamp(2.4rem,5vw,4.2rem)] leading-[0.98]">
              Tiếp tục chuyến đi của bạn.
            </h1>
          </div>
          <button
            type="button"
            className="v2j-btn-gold"
            onClick={(e) => open(e.currentTarget)}
          >
            <Sparkles className="size-4" aria-hidden="true" />
            Tạo cùng Trợ lý ADORA
          </button>
        </div>

        {error ? (
          <div className="v2j-alert v2j-alert--error mt-6" role="alert">
            {error}
          </div>
        ) : null}

        {creating ? (
          <div className="v2j-dossier-card v2j-dossier-card--ivory mt-8">
            <p className="v2j-eyebrow">Đang tạo lịch trình</p>
            <p className="mt-2 text-sm text-[var(--v2j-ink-muted)]">
              ADORA đang xếp các ngày và phương tiện mô phỏng…
            </p>
          </div>
        ) : loading ? (
          <div className="v2j-dossier-card v2j-dossier-card--ivory mt-8">
            <p className="text-sm text-[var(--v2j-ink-muted)]">Đang tải hành trình của bạn…</p>
          </div>
        ) : (
          <div className="mt-10 grid gap-12">
            {/* Active Concierge / Workspace Sessions */}
            {conversations.length > 0 ? (
              <section aria-labelledby="active-ws-heading">
                <h2 id="active-ws-heading" className="v2j-serif text-3xl">
                  Đang lên kế hoạch ({conversations.length})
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
                            {item.owner_scope === "authenticated" ? "Tài khoản" : "Chưa đăng nhập"}
                          </span>
                        </div>
                        <h3 className="v2j-serif mt-3 text-2xl">{item.title}</h3>
                        <p className="mt-1 text-xs text-[var(--v2j-ink-muted)]">
                          {item.destination_name ?? "Đang khám phá"}
                          {item.days ? ` · ${item.days} ngày` : ""}
                        </p>
                      </div>
                      <span className="inline-flex items-center gap-1.5 text-xs font-bold tracking-[0.1em] uppercase text-[var(--v2j-forest)]">
                        Mở lịch trình
                        <ArrowUpRight className="size-3.5" aria-hidden="true" />
                      </span>
                    </Link>
                  ))}
                </div>
              </section>
            ) : null}

            {/* Saved Journeys (Authenticated Customer) */}
            {savedJourneys.length > 0 ? (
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
                        href={`/journey/saved/${sj.id}`}
                        className="v2j-btn-primary v2j-btn-sm w-full"
                      >
                        Xem hành trình →
                      </Link>
                    </div>
                  ))}
                </div>
              </section>
            ) : null}

            {/* Quick-start a supported Pilot Cluster Workspace */}
            <section aria-labelledby="quickstart-heading">
              <p className="v2j-eyebrow v2j-eyebrow--sage">Bắt đầu nhanh</p>
              <h2 id="quickstart-heading" className="v2j-serif mt-2 text-3xl">
                {PILOT_QUICK_STARTS.length} khu vực có sẵn lịch trình
              </h2>
              <p className="mt-2 text-sm text-[var(--v2j-ink-muted)]">
                Bản đầu tiên tính cho 2 người đi từ TP. Hồ Chí Minh. Bạn đổi được sau khi mở.
              </p>
              <div className="mt-5 grid gap-4 sm:grid-cols-3">
                {PILOT_QUICK_STARTS.map((item) => (
                  <div key={item.cluster} className="v2j-catalog-row">
                    <div>
                      <span className="v2j-pill v2j-pill--pilot">Có sẵn lịch trình</span>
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
                      Mở lịch trình {item.name}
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
