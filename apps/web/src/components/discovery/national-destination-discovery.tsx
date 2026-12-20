"use client";

import {
  ArrowRight,
  ArrowUpRight,
  Compass,
  MapPin,
  Search,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import "@/components/journey/v2-journey.css";
import { useConcierge } from "@/components/concierge/concierge-provider";
import {
  EditorialDestinationArt,
  type EditorialMotif,
} from "@/components/journey/editorial-destination-art";
import { GovernedMediaFrame } from "@/components/journey/governed-media-frame";
import { formatMinutes, formatVnd } from "@/lib/concierge-v2";
import { PLANNED_REGIONS, REGION_PARTS, regionOf } from "@/lib/regions";

interface ProvinceOption {
  code: string;
  name: string;
  entry_count: number;
}

interface FeaturedCluster {
  cluster: string;
  part: "north" | "central" | "highlands" | "south";
  max_days: number;
  slug: string;
  name: string;
  province_code: string;
  province_name: string;
  region_label: string;
  tagline: string;
  story: string;
  exploration_style: string;
  intents: string[];
  hero_image: string | null;
  card_image?: string | null;
  media_alt_text?: string | null;
  media_attribution?: string | null;
  planning_eligible: boolean;
  eligible_activity_count: number;
  accommodation_area_note: string;
  min_fare_vnd: number | null;
  min_minutes: number | null;
  transport_modes: string[];
}

interface NationalEntry {
  id: string;
  slug: string;
  display_name: string;
  source_name: string;
  label_refined: boolean;
  province_code: string;
  province_name: string;
  cluster: string | null;
  cluster_slug: string | null;
  entity_type: string;
  type_label_vi: string;
  reference_kind: "attraction" | "settlement";
  planning_eligible: boolean;
  intent_tags: string[];
  editorial_summary: string;
  hero_image?: string | null;
  card_image?: string | null;
  media_alt_text?: string | null;
  media_attribution?: string | null;
  latitude: number;
  longitude: number;
  quality: string;
  uncertainty: string;
}

interface EditorialCatalogResponse {
  overlay_version: string;
  total_entries: number;
  province_count: number;
  planning_eligible_entries: number;
  discovery_only_entries: number;
  settlement_anchor_count: number;
  attraction_reference_count: number;
  provinces: ProvinceOption[];
  featured_clusters: FeaturedCluster[];
  entries: NationalEntry[];
}

const MOOD_COLLECTIONS: Array<{
  id: string;
  label: string;
  subtitle: string;
}> = [
  { id: "all", label: "Mọi cảm hứng", subtitle: "Tất cả điểm đến trên ADORA" },
  {
    id: "nature",
    label: "Thiên nhiên & yên tĩnh",
    subtitle: "Rừng thông, mặt hồ và nơi yên tĩnh",
  },
  {
    id: "culture",
    label: "Văn hóa & di sản",
    subtitle: "Phố cổ, bảo tàng và kiến trúc địa phương",
  },
  {
    id: "relaxation",
    label: "Nghỉ dưỡng chậm",
    subtitle: "Ít điểm mỗi ngày, nhiều thời gian nghỉ",
  },
  {
    id: "food",
    label: "Nhịp sống & ẩm thực",
    subtitle: "Phố xá và khu vực dễ đi bộ",
  },
  {
    id: "discovery",
    label: "Khám phá vùng đất mới",
    subtitle: "Gợi ý điểm đến khắp Việt Nam",
  },
];

const INTENT_VI: Record<string, string> = {
  nature: "Thiên nhiên",
  culture: "Văn hóa",
  food: "Ẩm thực",
  relaxation: "Thư giãn",
  discovery: "Khám phá",
  family: "Gia đình",
  romantic: "Lãng mạn",
  adventure: "Ngoài trời",
  entertainment: "Giải trí",
  wellness: "Cân bằng",
};

const LEAD_REGIONS = ["hanoi", "danang-hoian"];

function motifOf(cluster: string): EditorialMotif {
  return regionOf(cluster)?.mood ?? "discovery";
}

const PAGE_SIZE = 6;

function normalizeFold(value: string): string {
  return value
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .replace(/đ/gi, "d")
    .toLowerCase();
}

/** Compact region cards, grouped from north to south. */
function RegionShelves({ clusters }: Readonly<{ clusters: FeaturedCluster[] }>) {
  return REGION_PARTS.map((part) => {
    const items = clusters.filter((item) => item.part === part.key);
    if (!items.length) return null;
    return (
      <div key={part.key} className="mb-10 last:mb-0" data-v2j-region-part={part.key}>
        <h3 className="v2j-serif border-b border-[var(--v2j-hairline)] pb-3 text-2xl">{part.name}</h3>
        <ul className="mt-5 grid gap-x-6 gap-y-8 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => (
            <li key={item.cluster} className="flex flex-col" data-v2j-region-card={item.slug}>
              <div className="relative aspect-[4/3] w-full overflow-hidden">
                <GovernedMediaFrame
                  src={item.card_image || item.hero_image}
                  alt={item.media_alt_text || item.name}
                  sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 33vw"
                  badge={item.media_attribution ?? null}
                  testId={`region-${item.slug}`}
                  fallback={
                    <EditorialDestinationArt
                      title={item.name}
                      regionLabel={item.region_label}
                      motif={motifOf(item.cluster)}
                      hideTitle
                      caption="Ảnh minh họa, không phải ảnh chụp địa điểm"
                    />
                  }
                />
              </div>
              <p className="mt-3 text-xs text-[var(--v2j-ink-muted)]">
                {item.province_name} · {item.eligible_activity_count} điểm tham quan
                {item.planning_eligible ? ` · tối đa ${item.max_days} ngày` : ""}
              </p>
              <h4 className="v2j-serif mt-1 text-2xl leading-snug">
                <Link
                  href={`/destinations/${item.slug}`}
                  className="hover:text-[var(--v2j-forest)] hover:underline"
                  data-v2j-view-detail={item.slug}
                >
                  {item.name}
                </Link>
              </h4>
              <p className="mt-1 mb-3 text-sm leading-6 text-[var(--v2j-ink-muted)]">{item.tagline}</p>
              {item.planning_eligible ? (
                <Link
                  href={`/journey?destination=${item.cluster}`}
                  className="v2j-btn-primary v2j-btn-sm mt-auto self-start"
                  data-v2j-start-workspace={item.cluster}
                >
                  Mở lịch trình
                  <ArrowUpRight className="size-3.5" aria-hidden="true" />
                </Link>
              ) : null}
            </li>
          ))}
        </ul>
      </div>
    );
  });
}

export function NationalDestinationDiscovery() {
  const { openWithContext } = useConcierge();
  const [catalog, setCatalog] = useState<EditorialCatalogResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");

  const [query, setQuery] = useState("");
  const [province, setProvince] = useState("all");
  const [intent, setIntent] = useState("all");
  const [coverage, setCoverage] = useState<"all" | "pilot" | "discovery">("all");
  const [kind, setKind] = useState<"all" | "attraction" | "settlement">("all");
  const [showAdvancedFilters, setShowAdvancedFilters] = useState(false);
  const [page, setPage] = useState(1);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const resp = await fetch("/api/customer/concierge?action=destinations", {
          cache: "no-store",
        });
        if (!resp.ok) throw new Error("Không tải được danh mục điểm đến.");
        const data = (await resp.json()) as EditorialCatalogResponse;
        if (active) setCatalog(data);
      } catch {
        if (active) {
          setErrorMsg(
            "Không tải được danh sách điểm đến. Vui lòng tải lại trang hoặc hỏi Trợ lý ADORA.",
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const filteredEntries = useMemo(() => {
    if (!catalog) return [];
    const needle = normalizeFold(query.trim());
    return catalog.entries.filter((entry) => {
      if (province !== "all" && entry.province_code !== province) return false;
      if (intent !== "all" && !entry.intent_tags.includes(intent)) return false;
      if (coverage === "pilot" && !entry.planning_eligible) return false;
      if (coverage === "discovery" && entry.planning_eligible) return false;
      if (kind !== "all" && entry.reference_kind !== kind) return false;
      if (needle) {
        const haystack = normalizeFold(
          `${entry.display_name} ${entry.source_name} ${entry.province_name} ${entry.type_label_vi} ${entry.editorial_summary}`,
        );
        if (!haystack.includes(needle)) return false;
      }
      return true;
    });
  }, [catalog, coverage, intent, kind, province, query]);

  const totalPages = Math.max(1, Math.ceil(filteredEntries.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const visibleEntries = filteredEntries.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const primaryCluster = catalog?.featured_clusters.find((c) => c.cluster === "dalat") ?? null;
  const secondaryClusters =
    catalog?.featured_clusters.filter((c) => LEAD_REGIONS.includes(c.cluster)) ?? [];
  const plannedClusters = catalog?.featured_clusters.filter((c) => c.planning_eligible) ?? [];
  const otherPlanned = plannedClusters.filter(
    (c) => c.cluster !== "dalat" && !LEAD_REGIONS.includes(c.cluster),
  );
  const readingClusters = catalog?.featured_clusters.filter((c) => !c.planning_eligible) ?? [];

  const activeMood = MOOD_COLLECTIONS.find((m) => m.id === intent) ?? MOOD_COLLECTIONS[0];
  const activeFilterCount =
    (province !== "all" ? 1 : 0) +
    (coverage !== "all" ? 1 : 0) +
    (kind !== "all" ? 1 : 0);

  return (
    <div data-v2j-discovery-root>
      {/* Editorial Header */}
      <section className="v2j-container pt-10 pb-10 sm:pt-14 sm:pb-14">
        <div className="v2j-editorial-enter grid gap-6 lg:grid-cols-[minmax(0,1.25fr)_minmax(18rem,0.75fr)] lg:items-end lg:gap-16">
          <div>
            <p className="v2j-eyebrow v2j-eyebrow--sage">Điểm đến · ADORA</p>
            <h1 className="v2j-serif mt-4 max-w-[14ch] text-[clamp(2.5rem,6.5vw,5.4rem)] leading-[0.95] text-[var(--v2j-ink)]">
              Chọn điểm đến cho <em className="text-[#466057]">chuyến đi</em> của bạn.
            </h1>
          </div>
          <div className="lg:pb-2">
            <p className="text-sm leading-7 text-[var(--v2j-ink-muted)] sm:text-base">
              Tìm theo sở thích của bạn. {PLANNED_REGIONS.length} vùng từ Bắc vào Nam đã có sẵn lịch
              trình theo ngày.
            </p>
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <button
                type="button"
                className="v2j-btn-primary v2j-btn-sm"
                onClick={(e) =>
                  openWithContext(e.currentTarget, {
                    prompt:
                      "Gợi ý điểm đến Việt Nam cho chuyến đi 3–4 ngày nhẹ nhàng.",
                  })
                }
              >
                <Sparkles className="size-3.5" aria-hidden="true" />
                Hỏi Trợ lý ADORA
              </button>
              <a
                href="#national-atlas"
                className="inline-flex items-center gap-1.5 text-xs font-semibold tracking-[0.1em] uppercase text-[var(--v2j-forest)] hover:underline"
              >
                Xem tất cả điểm đến
                <ArrowRight className="size-3.5" aria-hidden="true" />
              </a>
            </div>
          </div>
        </div>

        {/* Curated Mood Rail */}
        <div className="v2j-editorial-enter v2j-stagger-1 mt-8 border-t border-[var(--v2j-hairline)] pt-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="v2j-mood-rail" role="group" aria-label="Lọc theo cảm hứng chuyến đi">
              {MOOD_COLLECTIONS.map((mood) => (
                <button
                  key={mood.id}
                  type="button"
                  className="v2j-mood-pill"
                  aria-pressed={intent === mood.id}
                  data-v2j-mood-pill={mood.id}
                  onClick={() => {
                    setIntent(mood.id);
                    setPage(1);
                  }}
                >
                  {mood.label}
                </button>
              ))}
            </div>
            <p className="text-xs text-[var(--v2j-ink-muted)]">{activeMood?.subtitle ?? ""}</p>
          </div>
        </div>
      </section>

      {errorMsg ? (
        <section className="v2j-container pb-10">
          <div className="v2j-alert v2j-alert--error">{errorMsg}</div>
        </section>
      ) : null}

      {/* Chapter 1: 3 Curated Pilot Collections — Magazine Spread + Diptych */}
      <section
        className="border-y border-[var(--v2j-hairline)] bg-[var(--v2j-ivory)] py-12 sm:py-16"
        data-v2j-pilot-showcase
      >
        <div className="v2j-container">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="v2j-eyebrow">01 · Có sẵn lịch trình</p>
              <h2 className="v2j-serif mt-2 text-[clamp(1.9rem,3.6vw,3rem)] leading-[1.06]">
                Từ cảm hứng đến lịch trình từng ngày.
              </h2>
            </div>
            <p className="max-w-md text-sm leading-6 text-[var(--v2j-ink-muted)]">
              {PLANNED_REGIONS.length} vùng có đủ điểm tham quan đã kiểm tra để xếp lịch từng ngày. Mỗi
              vùng ghi rõ số ngày tối đa ADORA xếp được.
            </p>
          </div>

          {loading ? (
            <div className="mt-8 grid gap-6 md:grid-cols-2">
              {[0, 1].map((idx) => (
                <div key={idx} className="h-80 animate-pulse bg-[#e6dfd3]" />
              ))}
            </div>
          ) : (
            <div className="mt-8 grid gap-8">
              {/* Feature Spread: Đà Lạt (Approved Destination Photography) */}
              {primaryCluster ? (
                <article
                  className="v2j-feature-spread v2j-editorial-enter v2j-stagger-1"
                  data-v2j-pilot-card={primaryCluster.slug}
                >
                  <div className="v2j-feature-spread-media">
                    <GovernedMediaFrame
                      src={primaryCluster.card_image || primaryCluster.hero_image}
                      alt={
                        primaryCluster.media_alt_text ||
                        `Rừng thông và cao nguyên ${primaryCluster.name}`
                      }
                      priority
                      sizes="(max-width: 960px) 100vw, 58vw"
                      badge={
                        primaryCluster.media_attribution
                          ? `Ảnh tư liệu ${primaryCluster.name} · ${primaryCluster.media_attribution}`
                          : `Ảnh tư liệu ${primaryCluster.name} · ADORA`
                      }
                      testId={`cluster-${primaryCluster.slug}`}
                      fallback={
                        <EditorialDestinationArt
                          title={primaryCluster.name}
                          regionLabel={primaryCluster.region_label}
                          motif={motifOf(primaryCluster.cluster)}
                          caption="Ảnh minh họa"
                        />
                      }
                    />
                  </div>

                  <div className="v2j-feature-spread-body">
                    <div>
                      <div className="flex flex-wrap items-center gap-2 text-xs text-[#d6ceb9]">
                        <span className="v2j-eyebrow">{primaryCluster.region_label}</span>
                        <span>·</span>
                        <span>{primaryCluster.eligible_activity_count} điểm dừng gợi ý</span>
                      </div>
                      <h3 className="v2j-serif mt-3 text-[clamp(2.2rem,4vw,3.3rem)] leading-[1] text-[#faf6ee]">
                        {primaryCluster.name}
                      </h3>
                      <p className="mt-3 text-base leading-7 text-[#e3dbcb]">
                        {primaryCluster.tagline}
                      </p>
                      <p className="mt-3 text-sm leading-7 text-[#b8b0a1]">{primaryCluster.story}</p>
                      <p className="mt-4 border-l-2 border-[var(--v2j-gold)] pl-3 text-xs leading-6 text-[#d5cdbd]">
                        {primaryCluster.exploration_style}
                      </p>
                    </div>

                    <div>
                      <p className="mb-4 text-xs text-[#bcb4a5]">
                        Chi phí mô phỏng từ{" "}
                        <strong className="text-[#f3eadb]">
                          {primaryCluster.min_fare_vnd
                            ? formatVnd(primaryCluster.min_fare_vnd)
                            : "—"}
                        </strong>{" "}
                        / chiều · nhanh nhất ~
                        {primaryCluster.min_minutes
                          ? formatMinutes(primaryCluster.min_minutes)
                          : "—"}
                      </p>
                      <div className="flex flex-wrap items-center gap-2.5">
                        <Link
                          href={`/journey?destination=${primaryCluster.cluster}`}
                          className="v2j-btn-gold v2j-btn-sm"
                          data-v2j-start-workspace={primaryCluster.cluster}
                        >
                          Mở lịch trình
                          <ArrowUpRight className="size-3.5" aria-hidden="true" />
                        </Link>
                        <Link
                          href={`/destinations/${primaryCluster.slug}`}
                          className="v2j-btn-ghost v2j-btn-sm"
                          data-v2j-view-detail={primaryCluster.slug}
                        >
                          Xem điểm đến
                        </Link>
                        <button
                          type="button"
                          className="v2j-btn-ghost v2j-btn-sm"
                          data-v2j-ask-concierge={primaryCluster.slug}
                          onClick={(e) =>
                            openWithContext(e.currentTarget, {
                              prompt: `Tư vấn chuyến đi ${primaryCluster.name} 3–4 ngày, đi thong thả.`,
                            })
                          }
                        >
                          <Sparkles className="size-3.5" aria-hidden="true" />
                          Hỏi Trợ lý
                        </button>
                      </div>
                    </div>
                  </div>
                </article>
              ) : null}

              {/* Editorial Diptych: Hà Nội & Đà Nẵng – Hội An (Location-Appropriate Art Plates) */}
              <div className="v2j-diptych-grid">
                {secondaryClusters.map((item, idx) => (
                  <article
                    key={item.cluster}
                    className={`v2j-editorial-plate v2j-editorial-enter ${
                      idx === 0 ? "v2j-stagger-2" : "v2j-stagger-3"
                    }`}
                    data-v2j-pilot-card={item.slug}
                  >
                    <div className="relative aspect-[16/9] w-full overflow-hidden">
                      <GovernedMediaFrame
                        src={item.card_image || item.hero_image}
                        alt={item.media_alt_text || item.name}
                        sizes="(max-width: 960px) 100vw, 48vw"
                        badge={
                          item.media_attribution
                            ? `Ảnh tư liệu ${item.name} · ${item.media_attribution}`
                            : null
                        }
                        testId={`cluster-${item.slug}`}
                        fallback={
                          <EditorialDestinationArt
                            title={item.name}
                            regionLabel={item.region_label}
                            motif={motifOf(item.cluster)}
                            caption="Ảnh minh họa"
                          />
                        }
                      />
                    </div>

                    <div className="flex flex-1 flex-col justify-between p-6 sm:p-7">
                      <div>
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--v2j-ink-muted)]">
                          <span className="font-semibold tracking-[0.14em] uppercase text-[#466057]">
                            {item.region_label}
                          </span>
                          <span>{item.eligible_activity_count} điểm dừng gợi ý</span>
                        </div>
                        <h3 className="v2j-serif mt-2.5 text-3xl text-[var(--v2j-ink)]">
                          {item.name}
                        </h3>
                        <p className="mt-2 text-sm leading-6 text-[var(--v2j-ink)]">
                          {item.tagline}
                        </p>
                        <p className="mt-2 text-sm leading-6 text-[var(--v2j-ink-muted)]">
                          {item.story}
                        </p>
                      </div>

                      <div className="mt-6 border-t border-[var(--v2j-hairline)] pt-4">
                        <p className="mb-3.5 text-xs text-[var(--v2j-ink-muted)]">
                          Chi phí mô phỏng từ{" "}
                          <strong className="text-[var(--v2j-ink)]">
                            {item.min_fare_vnd ? formatVnd(item.min_fare_vnd) : "—"}
                          </strong>{" "}
                          / chiều · tổng thời gian ~
                          {item.min_minutes ? formatMinutes(item.min_minutes) : "—"}
                        </p>
                        <div className="flex flex-wrap items-center gap-2">
                          <Link
                            href={`/journey?destination=${item.cluster}`}
                            className="v2j-btn-primary v2j-btn-sm"
                            data-v2j-start-workspace={item.cluster}
                          >
                            Mở lịch trình
                            <ArrowUpRight className="size-3.5" aria-hidden="true" />
                          </Link>
                          <Link
                            href={`/destinations/${item.slug}`}
                            className="v2j-btn-secondary v2j-btn-sm"
                            data-v2j-view-detail={item.slug}
                          >
                            Xem điểm đến
                          </Link>
                          <button
                            type="button"
                            className="inline-flex min-h-9 items-center gap-1 px-2 text-xs font-semibold text-[var(--v2j-forest)] hover:underline"
                            data-v2j-ask-concierge={item.slug}
                            onClick={(e) =>
                              openWithContext(e.currentTarget, {
                                prompt: `Tư vấn chuyến đi ${item.name} 3 ngày, lịch trình cân bằng.`,
                              })
                            }
                          >
                            <Sparkles className="size-3.5" aria-hidden="true" />
                            Hỏi Trợ lý
                          </button>
                        </div>
                      </div>
                    </div>
                  </article>
                ))}
              </div>

              <RegionShelves clusters={otherPlanned} />
            </div>
          )}
        </div>
      </section>

      {readingClusters.length ? (
        <section className="v2j-container pt-12 sm:pt-16" data-v2j-reading-regions>
          <p className="v2j-eyebrow v2j-eyebrow--sage">Để tham khảo</p>
          <h2 className="v2j-serif mt-2 text-[clamp(1.85rem,3.4vw,2.75rem)] leading-[1.08]">
            Vùng chưa có lịch trình theo ngày.
          </h2>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-[var(--v2j-ink-muted)]">
            ADORA đã kiểm tra một số điểm tham quan ở những vùng này, nhưng chưa đủ để xếp trọn từng
            ngày. Bạn xem ảnh và thông tin trước khi quyết định.
          </p>
          <div className="mt-8">
            <RegionShelves clusters={readingClusters} />
          </div>
        </section>
      ) : null}

      {/* Chapter 2: Progressive-Disclosure National Editorial Atlas */}
      <section id="national-atlas" className="v2j-container py-12 sm:py-16">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="v2j-eyebrow v2j-eyebrow--sage">
              02 · Toàn quốc
            </p>
            <h2 className="v2j-serif mt-2 text-[clamp(1.85rem,3.4vw,2.75rem)] leading-[1.08]">
              Điểm đến khắp Việt Nam.
            </h2>
          </div>

          {catalog ? (
            <p
              className="text-xs leading-6 text-[var(--v2j-ink-muted)]"
              data-v2j-coverage-summary
            >
              <strong className="text-[var(--v2j-ink)]">{catalog.total_entries}</strong> điểm đến trên{" "}
              <strong className="text-[var(--v2j-ink)]">{catalog.province_count}</strong> tỉnh/thành
              · {catalog.attraction_reference_count} điểm tham quan ·{" "}
              {catalog.settlement_anchor_count} thành phố &amp; khu vực
            </p>
          ) : null}
        </div>

        {/* Search + Progressive-Disclosure Filter Bar */}
        <div className="mt-7 flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <label className="relative flex-1 min-w-[15rem]">
              <span className="sr-only">Tìm điểm đến hoặc tỉnh thành</span>
              <Search
                className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-[var(--v2j-ink-muted)]"
                aria-hidden="true"
              />
              <input
                type="search"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(1);
                }}
                placeholder="Tìm Hang Sơn Đoòng, Huế, Cao Bằng, Cát Bà…"
                className="min-h-11 w-full border border-[var(--v2j-hairline)] bg-white pr-4 pl-10 text-sm text-[var(--v2j-ink)] placeholder:text-[var(--v2j-ink-muted)] focus:border-[var(--v2j-forest)] focus:outline-none"
                data-v2j-search-input
              />
            </label>

            <button
              type="button"
              className="v2j-btn-secondary v2j-btn-sm"
              aria-expanded={showAdvancedFilters}
              data-v2j-atlas-filters-toggle
              onClick={() => setShowAdvancedFilters((v) => !v)}
            >
              <SlidersHorizontal className="size-3.5" aria-hidden="true" />
              Bộ lọc chi tiết{activeFilterCount > 0 ? ` (${activeFilterCount})` : ""}
            </button>

            <span className="text-xs text-[var(--v2j-ink-muted)]" data-v2j-result-count>
              Hiển thị <strong>{filteredEntries.length}</strong>
              {catalog ? ` / ${catalog.total_entries}` : ""} điểm đến
            </span>
          </div>

          {/* Advanced Filter Controls — always mounted in DOM for clean accessibility & desktop quick access */}
          <div
            className={`grid gap-3 border border-[var(--v2j-hairline)] bg-white p-4 sm:grid-cols-2 lg:grid-cols-4 ${
              showAdvancedFilters ? "" : "hidden md:grid"
            }`}
          >
            <label className="grid gap-1 text-xs font-medium text-[var(--v2j-ink-muted)]">
              Tỉnh / Thành phố
              <select
                value={province}
                onChange={(e) => {
                  setProvince(e.target.value);
                  setPage(1);
                }}
                className="min-h-10 border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] px-2.5 text-sm text-[var(--v2j-ink)]"
                data-v2j-province-filter
              >
                <option value="all">Tất cả tỉnh/thành</option>
                {catalog?.provinces.map((p) => (
                  <option key={p.code} value={p.code}>
                    {p.name} ({p.entry_count})
                  </option>
                ))}
              </select>
            </label>

            <label className="grid gap-1 text-xs font-medium text-[var(--v2j-ink-muted)]">
              Sở thích
              <select
                value={intent}
                onChange={(e) => {
                  setIntent(e.target.value);
                  setPage(1);
                }}
                className="min-h-10 border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] px-2.5 text-sm text-[var(--v2j-ink)]"
                data-v2j-intent-filter
              >
                <option value="all">Mọi cảm hứng</option>
                {Object.entries(INTENT_VI).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>

            <label className="grid gap-1 text-xs font-medium text-[var(--v2j-ink-muted)]">
              Lịch trình
              <select
                value={coverage}
                onChange={(e) => {
                  setCoverage(e.target.value as "all" | "pilot" | "discovery");
                  setPage(1);
                }}
                className="min-h-10 border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] px-2.5 text-sm text-[var(--v2j-ink)]"
                data-v2j-coverage-filter
              >
                <option value="all">Tất cả</option>
                <option value="pilot">Có lịch trình theo ngày</option>
                <option value="discovery">Chỉ gợi ý khám phá</option>
              </select>
            </label>

            <label className="grid gap-1 text-xs font-medium text-[var(--v2j-ink-muted)]">
              Loại điểm đến
              <select
                value={kind}
                onChange={(e) => {
                  setKind(e.target.value as "all" | "attraction" | "settlement");
                  setPage(1);
                }}
                className="min-h-10 border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] px-2.5 text-sm text-[var(--v2j-ink)]"
                data-v2j-kind-filter
              >
                <option value="all">Tất cả</option>
                <option value="attraction">Điểm tham quan</option>
                <option value="settlement">Thành phố & khu vực</option>
              </select>
            </label>
          </div>
        </div>

        {/* Compact Gazetteer Index (6 items/page for breathable mobile & desktop reading) */}
        {visibleEntries.length > 0 ? (
          <div className="v2j-gazetteer-list mt-6" data-v2j-catalog-grid>
            {visibleEntries.map((entry) => (
              <article
                key={entry.id}
                className="v2j-gazetteer-item"
                data-v2j-entry-card={entry.slug}
              >
                {entry.card_image ? (
                  <div className="relative mb-3 aspect-[16/9] w-full overflow-hidden bg-[#131f1a]">
                    <GovernedMediaFrame
                      src={entry.card_image}
                      alt={entry.media_alt_text || entry.display_name}
                      sizes="(max-width: 768px) 100vw, 380px"
                      badge={entry.media_attribution ?? null}
                      testId={`entry-${entry.slug}`}
                      fallback={
                        <EditorialDestinationArt
                          title={entry.display_name}
                          regionLabel={entry.province_name}
                          motif="discovery"
                          hideTitle
                          caption="Ảnh minh họa, không phải ảnh chụp địa điểm"
                        />
                      }
                    />
                  </div>
                ) : null}
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--v2j-ink-muted)]">
                    <span className="inline-flex items-center gap-1 font-medium text-[var(--v2j-forest)]">
                      <MapPin className="size-3.5 text-[var(--v2j-gold)]" aria-hidden="true" />
                      {entry.province_name}
                    </span>
                    <span className="text-[11px]">
                      {entry.planning_eligible
                        ? "Có lịch trình theo ngày"
                        : entry.reference_kind === "settlement"
                          ? "Thành phố & khu vực"
                          : "Gợi ý khám phá"}
                    </span>
                  </div>

                  <h3 className="v2j-serif mt-1.5 text-2xl leading-snug text-[var(--v2j-ink)]">
                    <Link
                      href={`/destinations/${entry.slug}`}
                      className="hover:text-[var(--v2j-forest)] hover:underline"
                    >
                      {entry.display_name}
                    </Link>
                  </h3>

                  <p className="mt-1 text-sm leading-6 text-[var(--v2j-ink-muted)]">
                    {entry.editorial_summary}
                  </p>
                </div>

                <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-[var(--v2j-ink-muted)]">
                    <span className="inline-flex items-center gap-1">
                      <Compass className="size-3 text-[var(--v2j-gold)]" aria-hidden="true" />
                      {entry.type_label_vi}
                    </span>
                    {entry.intent_tags.slice(0, 2).map((tag) => (
                      <span key={tag}>· {INTENT_VI[tag] ?? tag}</span>
                    ))}
                  </div>

                  <Link
                    href={`/destinations/${entry.slug}`}
                    className="inline-flex items-center gap-1 text-xs font-semibold tracking-[0.06em] uppercase text-[var(--v2j-forest)] hover:underline"
                  >
                    Xem chi tiết
                    <ArrowUpRight className="size-3.5" aria-hidden="true" />
                  </Link>
                </div>
              </article>
            ))}
          </div>
        ) : !loading ? (
          <div className="v2j-alert mt-6">
            Không tìm thấy điểm đến phù hợp. Thử bỏ bớt bộ lọc hoặc hỏi Trợ lý ADORA.
          </div>
        ) : null}

        {/* Clean Pagination */}
        {totalPages > 1 ? (
          <div
            className="mt-7 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--v2j-hairline)] pt-5"
            data-v2j-pagination
          >
            <p className="text-xs text-[var(--v2j-ink-muted)]">
              Trang <strong>{safePage}</strong> / {totalPages} · {filteredEntries.length} điểm đến
            </p>
            <div className="flex items-center gap-2">
              <button
                type="button"
                className="v2j-btn-secondary v2j-btn-sm"
                disabled={safePage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Trang trước
              </button>
              <button
                type="button"
                className="v2j-btn-secondary v2j-btn-sm"
                disabled={safePage >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              >
                Trang sau
              </button>
            </div>
          </div>
        ) : null}

        {/* Coverage disclosure */}
        <p className="mt-8 text-xs leading-6 text-[var(--v2j-ink-muted)]">
          Điểm đến nằm ngoài {PLANNED_REGIONS.length} vùng có lịch trình chỉ là gợi ý khám phá, chưa có
          lịch trình theo ngày.
        </p>
      </section>
    </div>
  );
}
