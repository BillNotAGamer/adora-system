"use client";

import { ArrowUpRight, Compass, Sparkles } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import "@/components/journey/v2-journey.css";
import { useConcierge } from "@/components/concierge/concierge-provider";
import { EditorialDestinationArt } from "@/components/journey/editorial-destination-art";
import { INTEREST_VI, formatMinutes, formatVnd } from "@/lib/concierge-v2";

interface ProvinceItem {
  code: string;
  name: string;
  entry_count: number;
  shortfall: number;
}

interface FeaturedCluster {
  cluster: "dalat" | "hanoi" | "danang-hoian";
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
  planning_eligible: boolean;
  eligible_activity_count: number;
  accommodation_area_note: string;
  min_fare_vnd: number | null;
  min_minutes: number | null;
  transport_modes: string[];
}

interface CatalogEntry {
  id: string;
  slug: string;
  cluster_slug: string;
  display_name: string;
  source_name: string;
  label_refined: boolean;
  province_code: string;
  province_name: string;
  cluster: string;
  reference_kind: "attraction" | "settlement";
  entity_type: string;
  type_label_vi: string;
  planning_eligible: boolean;
  intent_tags: string[];
  editorial_summary: string;
  latitude: number;
  longitude: number;
  quality: string;
  licenses: string[];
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
  editorial_labels_refined_count: number;
  provinces: ProvinceItem[];
  featured_clusters: FeaturedCluster[];
  entries: CatalogEntry[];
}

const PAGE_SIZE = 12;

function normalizeText(value: string): string {
  return value
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .replace(/đ/g, "d")
    .trim();
}

export function NationalDestinationDiscovery() {
  const { openWithContext } = useConcierge();
  const [catalog, setCatalog] = useState<EditorialCatalogResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [query, setQuery] = useState("");
  const [province, setProvince] = useState("all");
  const [intent, setIntent] = useState("all");
  const [coverage, setCoverage] = useState<"all" | "pilot" | "discovery">("all");
  const [refKind, setRefKind] = useState<"all" | "attraction" | "settlement">("all");
  const [page, setPage] = useState(1);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const resp = await fetch("/api/customer/concierge?action=destinations", {
          cache: "no-store",
        });
        if (!resp.ok) throw new Error("Chưa tải được danh mục điểm đến quốc gia.");
        const data = (await resp.json()) as EditorialCatalogResponse;
        if (active) setCatalog(data);
      } catch (err) {
        if (active) {
          setError(
            err instanceof Error ? err.message : "Không thể tải danh mục điểm đến hiện tại.",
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

  const filtered = useMemo(() => {
    if (!catalog) return [];
    const normQ = normalizeText(query);
    return catalog.entries.filter((entry) => {
      if (province !== "all" && entry.province_code !== province) return false;
      if (intent !== "all" && !entry.intent_tags.includes(intent)) return false;
      if (coverage === "pilot" && !entry.planning_eligible) return false;
      if (coverage === "discovery" && entry.planning_eligible) return false;
      if (refKind !== "all" && entry.reference_kind !== refKind) return false;
      if (normQ) {
        const hay = normalizeText(
          `${entry.display_name} ${entry.source_name} ${entry.province_name} ${entry.type_label_vi} ${entry.editorial_summary}`,
        );
        if (!hay.includes(normQ)) return false;
      }
      return true;
    });
  }, [catalog, coverage, intent, province, query, refKind]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageItems = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  if (loading) {
    return (
      <section className="py-16">
        <div className="v2j-container">
          <div className="v2j-dossier-card v2j-dossier-card--ivory">
            <p className="v2j-eyebrow">Đang đối chiếu danh mục</p>
            <p className="mt-2 text-sm text-[var(--v2j-ink-muted)]">
              Đang tải 170 tham chiếu địa lý trên 34 tỉnh/thành từ kho tri thức ADORA…
            </p>
          </div>
        </div>
      </section>
    );
  }

  if (error || !catalog) {
    return (
      <section className="py-16">
        <div className="v2j-container">
          <div className="v2j-alert v2j-alert--error" role="alert">
            {error || "Danh mục điểm đến chưa khả dụng."}
          </div>
        </div>
      </section>
    );
  }

  return (
    <div data-v2j-discovery-root>
      {/* Featured 3 Planning-Supported Pilot Destinations */}
      <section
        aria-labelledby="pilot-clusters-heading"
        className="bg-[var(--v2j-ivory)] py-14 sm:py-20"
      >
        <div className="v2j-container">
          <div className="mb-10 flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="v2j-eyebrow">03 Cụm hỗ trợ ghép lịch trình chi tiết</p>
              <h2
                id="pilot-clusters-heading"
                className="v2j-serif mt-3 text-[clamp(2rem,4vw,3.4rem)] leading-[1.02]"
              >
                Bắt đầu hành trình có nguồn xác thực.
              </h2>
            </div>
            <p className="max-w-md text-xs leading-5 text-[var(--v2j-ink-muted)]">
              Ba cụm điểm đến dưới đây đã hoàn thiện kho hoạt động đủ điều kiện, phương tiện mô phỏng và gợi ý khu vực lưu trú biên tập để mở trực tiếp trong Không gian Hành trình.
            </p>
          </div>

          <div className="v2j-pilot-showcase" data-v2j-pilot-showcase>
            {catalog.featured_clusters.map((item) => {
              const motif =
                item.cluster === "hanoi"
                  ? "heritage"
                  : item.cluster === "danang-hoian"
                    ? "coastal"
                    : "highland";
              return (
                <article
                  key={item.cluster}
                  className="v2j-pilot-card"
                  data-v2j-pilot-card={item.cluster}
                >
                  <div className="v2j-pilot-media">
                    {item.hero_image ? (
                      <Image
                        src={item.hero_image}
                        alt={item.name}
                        fill
                        sizes="(max-width: 1023px) 100vw, 33vw"
                        className="object-cover"
                      />
                    ) : (
                      <EditorialDestinationArt
                        title={item.name}
                        regionLabel={item.region_label}
                        motif={motif}
                      />
                    )}
                  </div>
                  <div className="v2j-pilot-body">
                    <div>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="v2j-eyebrow">{item.province_name}</span>
                        <span className="v2j-pill v2j-pill--dark">
                          {item.eligible_activity_count} điểm có nguồn
                        </span>
                      </div>
                      <h3 className="v2j-serif mt-3 text-3xl text-[#f7f3eb]">{item.name}</h3>
                      <p className="mt-2 text-sm leading-6 text-[#cfc8ba]">{item.story}</p>
                      {item.min_fare_vnd !== null ? (
                        <p className="mt-4 text-xs text-[#dfd7c8]">
                          Di chuyển mô phỏng từ TP.HCM:{" "}
                          <strong className="text-[var(--v2j-gold-bright)]">
                            {formatVnd(item.min_fare_vnd)}
                          </strong>{" "}
                          · {formatMinutes(item.min_minutes)} (DEMO)
                        </p>
                      ) : null}
                    </div>

                    <div className="flex flex-wrap gap-2 pt-2">
                      <Link
                        href={`/journey?destination=${item.cluster}`}
                        className="v2j-btn-gold v2j-btn-sm flex-1"
                        data-v2j-start-workspace={item.cluster}
                      >
                        Mở Workspace
                        <ArrowUpRight className="size-3.5" aria-hidden="true" />
                      </Link>
                      <Link
                        href={`/destinations/${item.slug}`}
                        className="v2j-btn-ghost v2j-btn-sm"
                        data-v2j-view-detail={item.slug}
                      >
                        Hồ sơ
                      </Link>
                      <button
                        type="button"
                        className="v2j-btn-ghost v2j-btn-sm w-full"
                        data-v2j-ask-concierge={item.cluster}
                        onClick={(e) =>
                          openWithContext(e.currentTarget, {
                            prompt: `Tôi muốn tìm hiểu và lên hành trình 3 ngày đến ${item.name} từ TP.HCM.`,
                          })
                        }
                      >
                        <Sparkles className="size-3.5" aria-hidden="true" />
                        Thảo luận cùng AI Concierge
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        </div>
      </section>

      {/* National 170-Entry / 34-Province Curated Index */}
      <section aria-labelledby="national-index-heading" className="py-16 sm:py-24">
        <div className="v2j-container">
          <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="v2j-eyebrow v2j-eyebrow--sage">
                Danh mục tham chiếu quốc gia · {catalog.province_count} tỉnh/thành
              </p>
              <h2
                id="national-index-heading"
                className="v2j-serif mt-3 text-[clamp(2rem,4vw,3.3rem)] leading-[1.02]"
              >
                Khám phá Việt Nam có đối chiếu nguồn.
              </h2>
            </div>
            <div className="flex flex-wrap gap-2" data-v2j-coverage-summary>
              <span className="v2j-pill v2j-pill--pilot">
                {catalog.total_entries} tham chiếu / {catalog.province_count} đơn vị
              </span>
              <span className="v2j-pill">
                {catalog.attraction_reference_count} điểm tham quan
              </span>
              <span className="v2j-pill v2j-pill--settlement">
                {catalog.settlement_anchor_count} vùng khám phá
              </span>
            </div>
          </div>

          {/* Search & Faceted Filters */}
          <div className="v2j-filter-bar" role="search" aria-label="Bộ lọc điểm đến quốc gia">
            <div className="v2j-field">
              <label htmlFor="v2j-dest-search">Tìm điểm đến hoặc tỉnh/thành</label>
              <input
                id="v2j-dest-search"
                type="search"
                placeholder="Ví dụ: Sơn Đoòng, Cao Bằng, Hạ Long, Đà Lạt…"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(1);
                }}
                data-v2j-search-input
              />
            </div>

            <div className="v2j-field">
              <label htmlFor="v2j-dest-province">Tỉnh / Thành phố (34)</label>
              <select
                id="v2j-dest-province"
                value={province}
                onChange={(e) => {
                  setProvince(e.target.value);
                  setPage(1);
                }}
                data-v2j-province-filter
              >
                <option value="all">Tất cả 34 đơn vị ({catalog.total_entries})</option>
                {catalog.provinces.map((p) => (
                  <option key={p.code} value={p.code}>
                    {p.name} ({p.entry_count})
                  </option>
                ))}
              </select>
            </div>

            <div className="v2j-field">
              <label htmlFor="v2j-dest-intent">Gu trải nghiệm</label>
              <select
                id="v2j-dest-intent"
                value={intent}
                onChange={(e) => {
                  setIntent(e.target.value);
                  setPage(1);
                }}
                data-v2j-intent-filter
              >
                <option value="all">Mọi sở thích</option>
                {Object.entries(INTEREST_VI).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
            </div>

            <div className="v2j-field">
              <label htmlFor="v2j-dest-coverage">Độ phủ lập kế hoạch</label>
              <select
                id="v2j-dest-coverage"
                value={coverage}
                onChange={(e) => {
                  setCoverage(e.target.value as "all" | "pilot" | "discovery");
                  setPage(1);
                }}
                data-v2j-coverage-filter
              >
                <option value="all">Tất cả ({catalog.total_entries})</option>
                <option value="pilot">
                  Hỗ trợ ghép lịch trình ({catalog.planning_eligible_entries})
                </option>
                <option value="discovery">
                  Chỉ khám phá địa lý ({catalog.discovery_only_entries})
                </option>
              </select>
            </div>

            <div className="v2j-field">
              <label htmlFor="v2j-dest-kind">Loại tham chiếu</label>
              <select
                id="v2j-dest-kind"
                value={refKind}
                onChange={(e) => {
                  setRefKind(e.target.value as "all" | "attraction" | "settlement");
                  setPage(1);
                }}
                data-v2j-kind-filter
              >
                <option value="all">Tất cả loại</option>
                <option value="attraction">
                  Điểm tham quan ({catalog.attraction_reference_count})
                </option>
                <option value="settlement">
                  Vùng khám phá ({catalog.settlement_anchor_count})
                </option>
              </select>
            </div>
          </div>

          <div className="mt-5 flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--v2j-ink-muted)]">
            <p data-v2j-result-count>
              Hiển thị <strong>{pageItems.length}</strong> / <strong>{filtered.length}</strong> kết quả phù hợp (trang {safePage}/{totalPages}).
            </p>
            {(query || province !== "all" || intent !== "all" || coverage !== "all" || refKind !== "all") ? (
              <button
                type="button"
                className="underline underline-offset-4"
                onClick={() => {
                  setQuery("");
                  setProvince("all");
                  setIntent("all");
                  setCoverage("all");
                  setRefKind("all");
                  setPage(1);
                }}
              >
                Xoá bộ lọc
              </button>
            ) : null}
          </div>

          {pageItems.length === 0 ? (
            <div className="v2j-dossier-card v2j-dossier-card--ivory mt-6 text-center">
              <p className="font-semibold">Không tìm thấy tham chiếu khớp bộ lọc hiện tại.</p>
              <p className="mt-1 text-sm text-[var(--v2j-ink-muted)]">
                Thử mở rộng tỉnh/thành hoặc hỏi trực tiếp ADORA Travel Concierge.
              </p>
            </div>
          ) : (
            <div className="v2j-catalog-grid mt-6" data-v2j-catalog-grid>
              {pageItems.map((entry) => (
                <article
                  key={entry.id}
                  className="v2j-catalog-row"
                  data-v2j-entry-card={entry.slug}
                  data-reference-kind={entry.reference_kind}
                  data-planning-eligible={entry.planning_eligible}
                >
                  <div>
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span
                        className={`v2j-pill ${
                          entry.planning_eligible ? "v2j-pill--pilot" : "v2j-pill--discovery"
                        }`}
                      >
                        {entry.planning_eligible ? "Hỗ trợ ghép lịch trình" : "Chỉ khám phá"}
                      </span>
                      <span
                        className={`v2j-pill ${
                          entry.reference_kind === "settlement" ? "v2j-pill--settlement" : ""
                        }`}
                      >
                        {entry.reference_kind === "settlement" ? "Vùng khám phá" : "Điểm tham quan"}
                      </span>
                    </div>

                    <h3 className="v2j-serif mt-3 text-2xl leading-tight text-[var(--v2j-ink)]">
                      {entry.display_name}
                    </h3>
                    <p className="mt-1 text-xs font-semibold tracking-[0.08em] text-[#466057] uppercase">
                      {entry.province_name} · {entry.type_label_vi}
                    </p>
                    <p className="mt-2.5 text-sm leading-6 text-[var(--v2j-ink-muted)]">
                      {entry.editorial_summary}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 border-t border-[var(--v2j-hairline)] pt-3">
                    <Link
                      href={`/destinations/${entry.slug}`}
                      className="v2j-btn-secondary v2j-btn-sm flex-1"
                    >
                      <Compass className="size-3.5" aria-hidden="true" />
                      Chi tiết
                    </Link>
                    <button
                      type="button"
                      className="v2j-btn-primary v2j-btn-sm flex-1"
                      onClick={(e) =>
                        openWithContext(e.currentTarget, {
                          prompt: `Cho mình biết thêm về ${entry.display_name} (${entry.province_name}) và gợi ý lịch trình phù hợp.`,
                        })
                      }
                    >
                      Hỏi Concierge
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}

          {/* Pagination */}
          {totalPages > 1 ? (
            <nav
              aria-label="Phân trang danh mục điểm đến"
              className="mt-8 flex items-center justify-center gap-3"
              data-v2j-pagination
            >
              <button
                type="button"
                className="v2j-btn-secondary v2j-btn-sm"
                disabled={safePage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                ← Trang trước
              </button>
              <span className="text-xs font-semibold tracking-[0.12em] uppercase text-[var(--v2j-ink-muted)]">
                Trang {safePage} / {totalPages}
              </span>
              <button
                type="button"
                className="v2j-btn-secondary v2j-btn-sm"
                disabled={safePage >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              >
                Trang sau →
              </button>
            </nav>
          ) : null}
        </div>
      </section>
    </div>
  );
}
