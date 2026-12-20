"use client";

import {
  ArrowLeft,
  ArrowUpRight,
  BedDouble,
  Compass,
  Info,
  MapPin,
  Plane,
  Sparkles,
} from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";

import "@/components/journey/v2-journey.css";
import { useConcierge } from "@/components/concierge/concierge-provider";
import {
  EditorialDestinationArt,
  SchematicRouteMap,
  type EditorialMotif,
  type SchematicPoint,
} from "@/components/journey/editorial-destination-art";
import { PhotoCredit } from "@/components/media/photo-credit";
import { GovernedMediaFrame } from "@/components/journey/governed-media-frame";
import { regionOf } from "@/lib/regions";
import { VisitingFacts } from "@/components/journey/visiting-info";
import { ORIGIN_VI, formatMinutes, formatVnd } from "@/lib/concierge-v2";
import type { VisitingInfo } from "@/lib/visiting-info";

interface RepresentativeActivity {
  id: string;
  name: string;
  source_name: string;
  taxonomy: string;
  category_label?: string;
  summary?: string | null;
  suggested_visit_minutes?: number | null;
  source_url?: string;
  topics: string[];
  quality: string;
  latitude: number;
  longitude: number;
  visiting?: VisitingInfo | null;
  media?: {
    id: string;
    thumbnail_url: string;
    card_url: string;
    alt_text?: string;
    caption?: string;
    attribution_text?: string;
    source_url?: string | null;
    license_url?: string | null;
  } | null;
}

interface TransportPreviewGroup {
  origin: "SGN" | "HAN" | "DAD";
  options: Array<{
    id: string;
    mode: string;
    carrier: string;
    estimated_door_to_door_minutes: number;
    illustrative_fare_vnd: number;
    illustrative_media?: {
      id: string;
      thumbnail_url: string;
      card_url: string;
      alt_text?: string;
      caption?: string;
      attribution_text?: string;
      illustrative_notice?: string;
    } | null;
  }>;
}

interface SiblingReference {
  slug: string;
  display_name: string;
  reference_kind: "attraction" | "settlement";
  type_label_vi: string;
}

interface DestinationDetailPayload {
  kind: "pilot_cluster" | "discovery_entry";
  slug: string;
  id?: string;
  cluster: string | null;
  cluster_slug?: string | null;
  name: string;
  source_name: string;
  label_refined?: boolean;
  province_code: string;
  province_name: string;
  region_label: string;
  tagline: string;
  story: string;
  exploration_style: string;
  planning_eligible: boolean;
  reference_kind: string;
  intents: string[];
  hero_image: string | null;
  governed_media?: Array<{
    id: string;
    url: string;
    hero_url?: string;
    card_url?: string;
    thumbnail_url?: string;
    alt_text?: string;
    caption?: string;
    attribution_text?: string;
    license_code?: string;
    source_url?: string | null;
    license_url?: string | null;
    storage_provider?: string;
  }>;
  latitude?: number;
  longitude?: number;
  quality?: string;
  eligible_activity_count?: number;
  representative_activities?: RepresentativeActivity[];
  accommodation_area_note?: string;
  accommodation_alternatives?: string[];
  accommodation_media?: Array<{
    id: string;
    card_url?: string;
    thumbnail_url?: string;
    alt_text?: string;
    caption?: string;
    attribution_text?: string;
  }>;
  local_transfer_media?: {
    id: string;
    thumbnail_url: string;
    card_url: string;
    alt_text?: string;
    caption?: string;
    attribution_text?: string;
    illustrative_notice?: string;
  } | null;
  transport_previews?: TransportPreviewGroup[];
  sibling_references?: SiblingReference[];
  visiting?: VisitingInfo | null;
  disclosures: string[];
}

const INTENT_VI: Record<string, string> = {
  nature: "Thiên nhiên & yên tĩnh",
  culture: "Văn hóa & di sản",
  food: "Nhịp sống & ẩm thực",
  relaxation: "Nghỉ dưỡng chậm",
  family: "Đi cùng gia đình",
  romantic: "Chuyến đi hai người",
  adventure: "Trải nghiệm ngoài trời",
  entertainment: "Vui chơi & giải trí",
  wellness: "Chăm sóc sức khỏe",
  discovery: "Khám phá vùng đất mới",
};

const INTENT_APPEAL_VI: Record<string, string> = {
  nature: "Hợp khi bạn muốn không gian mở, cảnh quan tự nhiên và thời gian nghỉ ngơi.",
  culture: "Hợp để tìm hiểu kiến trúc, bảo tàng và đời sống địa phương.",
  relaxation: "Dễ xếp lịch thưa, có nhiều thời gian nghỉ giữa ngày.",
  food: "Thuận tiện đi bộ quanh khu trung tâm và thử ẩm thực địa phương.",
  family: "Có điểm dừng hợp cho cả người lớn và trẻ em trong cùng một ngày.",
  romantic: "Nhiều góc ngắm cảnh và lối dạo bộ cho hai người.",
  adventure: "Hợp khi bạn thích leo núi, hang động hoặc đi bộ đường dài.",
  entertainment: "Có khu vui chơi để xen giữa các điểm tham quan.",
  wellness: "Có suối khoáng hoặc nơi nghỉ ngơi để giữ nhịp nhẹ nhàng.",
  discovery: "Một gợi ý mới để bạn tìm hiểu thêm trước khi quyết định.",
};

const COACH_ORIGIN_CITY_VI: Record<string, string> = {
  SGN: "Nội đô TP. Hồ Chí Minh (mô phỏng)",
  HAN: "Nội đô Hà Nội (mô phỏng)",
  DAD: "Nội đô Đà Nẵng (mô phỏng)",
};

const DALAT_VERIFIED_GALLERY: Array<{ src: string; caption: string }> = [
  {
    src: "/images/home/dalat-pine-trail.webp",
    caption: "Ảnh tư liệu Đà Lạt · Rừng thông cao nguyên",
  },
  {
    src: "/images/home/highland-coffee-ritual.webp",
    caption: "Ảnh tư liệu Đà Lạt · Khoảng nghỉ buổi sớm",
  },
  {
    src: "/images/discover/dalat-lake-dusk.webp",
    caption: "Ảnh tư liệu Đà Lạt · Mặt hồ lúc hoàng hôn",
  },
];

const STOPS_PREVIEW = 12;

function inferMotif(detail: DestinationDetailPayload): EditorialMotif {
  const region = detail.kind === "pilot_cluster" ? regionOf(detail.cluster) : null;
  if (region) return region.mood;
  const tag = detail.tagline.toLowerCase();
  if (tag.includes("hang động") || tag.includes("núi")) return "karst";
  if (tag.includes("biển") || tag.includes("đảo") || tag.includes("hồ")) return "coastal";
  if (tag.includes("bảo tàng") || tag.includes("di tích") || tag.includes("chùa") || tag.includes("đền")) {
    return "heritage";
  }
  return "discovery";
}

export function DestinationDetailSkeleton() {
  return (
    <div aria-busy="true" aria-label="Đang tải điểm đến">
      <section className="v2j-ws-hero">
        <div className="v2j-container v2j-ws-hero-inner">
          <div className="grid gap-3">
            <div className="h-4 w-44 animate-pulse bg-white/10" />
            <div className="h-4 w-64 animate-pulse bg-white/10" />
            <div className="h-14 w-72 animate-pulse bg-white/15 sm:h-16 sm:w-96" />
            <div className="h-5 w-full max-w-xl animate-pulse bg-white/10" />
          </div>
          <div className="flex flex-wrap gap-2.5 sm:flex-col sm:items-end">
            <div className="h-11 w-56 animate-pulse bg-[var(--v2j-gold)]/30" />
            <div className="h-11 w-56 animate-pulse bg-white/10" />
          </div>
        </div>
      </section>
      <section className="v2j-container py-12 sm:py-16">
        <div className="grid min-h-[36rem] gap-10 lg:grid-cols-[minmax(0,1.4fr)_minmax(19rem,0.75fr)]">
          <div className="grid content-start gap-6">
            <div className="h-64 animate-pulse bg-[#e6dfd3]" />
            <div className="h-56 animate-pulse bg-[#ece6db]" />
          </div>
          <div className="grid content-start gap-6">
            <div className="h-80 animate-pulse bg-[#182620]/90" />
            <div className="h-48 animate-pulse bg-[#ece6db]" />
          </div>
        </div>
      </section>
    </div>
  );
}

export function EditorialDestinationDetail({ slug }: Readonly<{ slug: string }>) {
  const { openWithContext } = useConcierge();
  const [detail, setDetail] = useState<DestinationDetailPayload | null>(null);
  const [selectedOrigin, setSelectedOrigin] = useState<"SGN" | "HAN" | "DAD">("SGN");
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const [showAllStops, setShowAllStops] = useState(false);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const resp = await fetch(
          `/api/customer/concierge?action=destination-detail&slug=${encodeURIComponent(slug)}`,
          { cache: "no-store" },
        );
        if (resp.status === 404) {
          if (active) setNotFound(true);
          return;
        }
        if (!resp.ok) throw new Error("fetch_failed");
        const data = (await resp.json()) as DestinationDetailPayload;
        if (active) setDetail(data);
      } catch {
        if (active) setLoadFailed(true);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [slug]);

  if (loading) {
    return <DestinationDetailSkeleton />;
  }

  if (loadFailed) {
    return (
      <div className="v2j-container py-16">
        <div className="v2j-journal-cover" role="alert">
          <p className="v2j-eyebrow v2j-eyebrow--sage">Chưa tải được điểm đến</p>
          <h1 className="v2j-serif mt-3 text-4xl">Kết nối đang gián đoạn.</h1>
          <p className="mt-3 max-w-xl text-sm leading-7 text-[var(--v2j-ink-muted)]">
            Vui lòng thử tải lại trang sau ít phút.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <button
              type="button"
              className="v2j-btn-primary v2j-btn-sm"
              onClick={() => window.location.reload()}
            >
              Tải lại trang
            </button>
            <Link href="/destinations" className="v2j-btn-secondary v2j-btn-sm">
              Về trang Điểm đến
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (notFound || !detail) {
    return (
      <div className="v2j-container py-16">
        <div className="v2j-journal-cover">
          <p className="v2j-eyebrow v2j-eyebrow--sage">Không tìm thấy điểm đến</p>
          <h1 className="v2j-serif mt-3 text-4xl">Điểm đến này chưa có trên ADORA.</h1>
          <p className="mt-3 max-w-xl text-sm leading-7 text-[var(--v2j-ink-muted)]">
            Xem các điểm đến khác hoặc hỏi Trợ lý ADORA để tìm nơi hợp với bạn.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href="/destinations" className="v2j-btn-primary v2j-btn-sm">
              <ArrowLeft className="size-3.5" aria-hidden="true" />
              Về trang Điểm đến
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const motif = inferMotif(detail);
  const transportForOrigin = detail.transport_previews?.find((g) => g.origin === selectedOrigin);
  const hasModeledRoute = Boolean(detail.transport_previews?.some((g) => g.options.length));

  // Only plot SchematicRouteMap when we have >= 2 verified reference stops (never an oversized 1-point box!)
  const stops = detail.representative_activities ?? [];
  const visibleStops = showAllStops ? stops : stops.slice(0, STOPS_PREVIEW);
  const schematicPoints: SchematicPoint[] =
    stops.length >= 2
      ? stops.slice(0, 8).map((a, idx) => ({
          id: a.id,
          label: a.name,
          day: 1,
          order: idx + 1,
          latitude: a.latitude,
          longitude: a.longitude,
        }))
      : [];

  const intentInsights = (detail.intents.length ? detail.intents : ["discovery"])
    .slice(0, 3)
    .map((key) => ({
      key,
      label: INTENT_VI[key] ?? key,
      note: INTENT_APPEAL_VI[key] ?? INTENT_APPEAL_VI.discovery,
    }));

  return (
    <div data-v2j-destination-detail={detail.slug}>
      {/* Editorial Masthead */}
      <section className="v2j-ws-hero">
        <div className="absolute inset-0">
          <GovernedMediaFrame
            src={detail.hero_image}
            alt={detail.governed_media?.[0]?.alt_text || detail.name}
            priority
            sizes="100vw"
            imgClassName="object-cover opacity-50"
            testId={`detail-hero-${detail.slug}`}
            badge={
              detail.hero_image
                ? detail.governed_media?.[0]?.attribution_text
                  ? `Ảnh tư liệu ${detail.name} · ${detail.governed_media[0].attribution_text}`
                  : `Ảnh tư liệu ${detail.name} · ADORA`
                : null
            }
            fallback={
              <div className="h-full w-full opacity-85">
                <EditorialDestinationArt
                  title={detail.name}
                  regionLabel={detail.region_label}
                  motif={motif}
                  latitude={detail.latitude}
                  longitude={detail.longitude}
                  hideTitle
                  caption="Ảnh minh họa, không phải ảnh chụp địa điểm"
                />
              </div>
            }
          />
          {detail.hero_image ? (
            <div
              className="pointer-events-none absolute inset-0"
              style={{
                background:
                  "linear-gradient(180deg, rgba(11,20,17,0.45) 0%, rgba(11,20,17,0.92) 100%)",
              }}
            />
          ) : null}
        </div>

        <div className="v2j-container v2j-ws-hero-inner v2j-editorial-enter">
          <div>
            <nav
              aria-label="Đường dẫn"
              className="mb-5 flex items-center gap-2 text-xs text-[#cfc8ba]"
            >
              <Link href="/" className="hover:text-white">
                Trang chủ
              </Link>
              <span>/</span>
              <Link href="/destinations" className="hover:text-white">
                Điểm đến
              </Link>
              <span>/</span>
              <span className="text-white">{detail.name}</span>
            </nav>

            <div className="flex flex-wrap items-center gap-2.5">
              <span className="v2j-eyebrow">{detail.region_label}</span>
              <span className="text-xs text-[#cfc8ba]">·</span>
              <span className="text-xs font-medium text-[#e7decb]">
                {detail.planning_eligible
                  ? detail.kind === "pilot_cluster"
                    ? "Có sẵn lịch trình theo ngày"
                    : "Điểm tham quan có trong lịch trình"
                  : detail.reference_kind === "settlement"
                    ? "Thành phố & khu vực"
                    : "Gợi ý khám phá"}
              </span>
            </div>

            <h1 className="v2j-serif mt-3 text-[clamp(2.6rem,6vw,4.8rem)] leading-[0.98] text-[#fbf8f2]">
              {detail.name}
            </h1>
            <p className="mt-3 max-w-2xl text-base leading-7 text-[#e0d8c8] sm:text-lg">
              {detail.tagline}
            </p>
          </div>

          <div className="flex flex-wrap gap-2.5 sm:flex-col sm:items-end">
            {detail.planning_eligible && detail.cluster ? (
              <Link
                href={`/journey?destination=${detail.cluster}`}
                className="v2j-btn-gold"
                data-v2j-detail-start-workspace
              >
                Mở lịch trình
                <ArrowUpRight className="size-4" aria-hidden="true" />
              </Link>
            ) : (
              <span
                className="inline-flex items-center gap-2 border border-white/20 bg-black/35 px-3.5 py-2 text-xs text-[#e5ddce]"
                data-v2j-discovery-only-notice
              >
                <Info className="size-3.5 text-[var(--v2j-gold)]" aria-hidden="true" />
                Chưa có lịch trình theo ngày
              </span>
            )}

            <button
              type="button"
              className="v2j-btn-ghost"
              data-v2j-detail-ask-concierge
              onClick={(e) =>
                openWithContext(e.currentTarget, {
                  prompt: detail.planning_eligible
                    ? `Gợi ý lịch trình ${detail.name} 3–4 ngày nhẹ nhàng.`
                    : `Giới thiệu về ${detail.name} (${detail.province_name}) và gợi ý điểm đến gần đó đã có lịch trình theo ngày.`,
                })
              }
            >
              <Sparkles className="size-4" aria-hidden="true" />
              Hỏi Trợ lý ADORA
            </button>
          </div>
        </div>
      </section>

      {/* Main Editorial Narrative Body */}
      <section className="v2j-container v2j-ws-body">
        <div className="grid gap-10">
          {/* 1. Destination Story & Travel-Intent Alignment */}
          <article className="v2j-journal-cover v2j-editorial-enter">
            <p className="v2j-eyebrow v2j-eyebrow--sage">Giới thiệu</p>
            <h2 className="v2j-serif mt-2.5 text-[clamp(1.85rem,3vw,2.6rem)] leading-[1.08]">
              Khám phá {detail.name}.
            </h2>
            <p className="mt-4 text-base leading-8 text-[var(--v2j-ink)]">{detail.story}</p>
            <p className="mt-4 border-l-2 border-[var(--v2j-gold)] pl-4 text-sm leading-7 text-[var(--v2j-ink-muted)]">
              <strong className="text-[var(--v2j-ink)]">Cách khám phá: </strong>
              {detail.exploration_style}
            </p>

            {/* Governed Cloud/CMS Gallery (published card variants for this destination) */}
            {detail.governed_media && detail.governed_media.length > 0 ? (
              <div className="mt-7 grid gap-3 sm:grid-cols-3" data-v2j-governed-gallery>
                {detail.governed_media.slice(0, 6).map((photo) => (
                  <figure key={photo.id} className="overflow-hidden bg-[#101c18]">
                    <div className="relative aspect-[4/3] w-full">
                      <GovernedMediaFrame
                        src={photo.card_url || photo.url}
                        alt={photo.alt_text || photo.caption || detail.name}
                        sizes="(max-width: 640px) 100vw, 280px"
                        testId={`gallery-${photo.id}`}
                        fallback={
                          <EditorialDestinationArt
                            title={detail.name}
                            regionLabel={detail.region_label}
                            motif={motif}
                            hideTitle
                            caption="Ảnh đang cập nhật"
                          />
                        }
                      />
                    </div>
                    <figcaption className="px-2.5 py-2 text-[11px] text-[#d6cebe]">
                      {photo.caption || detail.name}
                      <PhotoCredit
                        text={photo.attribution_text}
                        sourceUrl={photo.source_url}
                        licenseUrl={photo.license_url}
                        className="mt-0.5"
                      />
                    </figcaption>
                  </figure>
                ))}
              </div>
            ) : detail.cluster === "dalat" ? (
              <div className="mt-7 grid gap-3 sm:grid-cols-3">
                {DALAT_VERIFIED_GALLERY.map((photo) => (
                  <figure key={photo.src} className="overflow-hidden bg-[#101c18]">
                    <div className="relative aspect-[4/3] w-full">
                      <Image
                        src={photo.src}
                        alt={photo.caption}
                        fill
                        sizes="(max-width: 640px) 100vw, 240px"
                        className="object-cover"
                      />
                    </div>
                    <figcaption className="px-2.5 py-2 text-[11px] text-[#d6cebe]">
                      {photo.caption}
                    </figcaption>
                  </figure>
                ))}
              </div>
            ) : null}

            {/* Why this destination appeals to travel intents */}
            <div className="mt-8 border-t border-[var(--v2j-hairline)] pt-6">
              <p className="text-xs font-semibold tracking-[0.14em] uppercase text-[#466057]">
                {detail.name} hợp với chuyến đi nào
              </p>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                {intentInsights.map((item) => (
                  <div
                    key={item.key}
                    className="border-l border-[var(--v2j-hairline)] pl-4"
                  >
                    <p className="text-sm font-semibold text-[var(--v2j-ink)]">{item.label}</p>
                    <p className="mt-1 text-xs leading-6 text-[var(--v2j-ink-muted)]">
                      {item.note}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </article>

          {detail.visiting ? (
            <section
              className="v2j-editorial-enter v2j-stagger-1 border-t border-[var(--v2j-hairline)] pt-7"
              data-v2j-detail-visiting
            >
              <p className="v2j-eyebrow v2j-eyebrow--sage">Trước khi đi</p>
              <h2 className="v2j-serif mt-1.5 text-3xl">Giá vé &amp; giờ mở cửa</h2>
              <VisitingFacts info={detail.visiting} detailed />
            </section>
          ) : null}

          {/* 2. Representative stops (Pilot Clusters) */}
          {detail.representative_activities?.length ? (
            <section className="v2j-editorial-enter v2j-stagger-1">
              <div className="flex flex-wrap items-end justify-between gap-2">
                <div>
                  <p className="v2j-eyebrow v2j-eyebrow--sage">
                    Điểm dừng gợi ý
                  </p>
                  <h2 className="v2j-serif mt-1.5 text-3xl">
                    Nên ghé ở {detail.name}
                  </h2>
                  <p className="mt-1 text-xs text-[var(--v2j-ink-muted)]">
                    Giá vé và giờ mở cửa có thể thay đổi. Hãy hỏi lại trước khi đi.
                  </p>
                </div>
                <span className="text-xs text-[var(--v2j-ink-muted)]">
                  {detail.eligible_activity_count} điểm tham quan
                </span>
              </div>

              <div className="mt-5 grid gap-0 border-t border-[var(--v2j-hairline)] sm:grid-cols-2">
                {visibleStops.map((act, idx) => (
                  <div
                    key={act.id}
                    className="flex gap-3.5 border-b border-[var(--v2j-hairline)] py-4 pr-4"
                  >
                    {act.media?.thumbnail_url ? (
                      <div className="relative h-24 w-32 shrink-0 overflow-hidden bg-[#131f1a] sm:h-28 sm:w-40">
                        <GovernedMediaFrame
                          src={act.media.thumbnail_url}
                          alt={act.media.alt_text || act.name}
                          sizes="160px"
                          testId={`activity-${act.id}`}
                          fallback={
                            <div className="flex h-full w-full items-center justify-center text-xs text-[#cfc6b6]">
                              {String(idx + 1).padStart(2, "0")}
                            </div>
                          }
                        />
                      </div>
                    ) : (
                      <span className="v2j-serif text-xl text-[var(--v2j-gold)]">
                        {String(idx + 1).padStart(2, "0")}
                      </span>
                    )}
                    <div>
                      <p className="text-sm font-semibold text-[var(--v2j-ink)]">{act.name}</p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        {[act.category_label, act.suggested_visit_minutes ? `khoảng ${act.suggested_visit_minutes} phút` : null]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                      {act.summary ? (
                        <p className="mt-1 text-xs leading-5 text-[var(--v2j-ink)]">{act.summary}</p>
                      ) : null}
                      <VisitingFacts info={act.visiting} />
                      <PhotoCredit
                        text={act.media?.attribution_text}
                        sourceUrl={act.media?.source_url}
                        licenseUrl={act.media?.license_url}
                      />
                    </div>
                  </div>
                ))}
              </div>
              {stops.length > STOPS_PREVIEW ? (
                <button
                  type="button"
                  className="v2j-btn-secondary v2j-btn-sm mt-5"
                  aria-expanded={showAllStops}
                  onClick={() => setShowAllStops((v) => !v)}
                >
                  {showAllStops ? "Thu gọn" : `Xem tất cả ${stops.length} điểm`}
                </button>
              ) : null}
            </section>
          ) : null}

          {/* 3. Accommodation Area Guidance (Pilot Clusters) */}
          {detail.accommodation_area_note ? (
            <section className="v2j-editorial-enter v2j-stagger-2 border-t border-[var(--v2j-hairline)] pt-7">
              <p className="v2j-eyebrow v2j-eyebrow--sage">Gợi ý khu vực lưu trú</p>
              <h2 className="v2j-serif mt-2 text-3xl flex items-center gap-2.5">
                <BedDouble className="size-5 text-[var(--v2j-gold)]" aria-hidden="true" />
                {detail.accommodation_area_note}
              </h2>
              {detail.accommodation_alternatives?.length ? (
                <ul className="mt-4 grid gap-3">
                  {detail.accommodation_alternatives.map((alt) => (
                    <li
                      key={alt}
                      className="border-l-2 border-[var(--v2j-hairline)] pl-4 text-sm leading-7 text-[var(--v2j-ink-muted)]"
                    >
                      {alt}
                    </li>
                  ))}
                </ul>
              ) : null}
              {detail.accommodation_media && detail.accommodation_media.length > 0 ? (
                <div className="mt-4 grid gap-3 sm:grid-cols-2" data-v2j-accommodation-media>
                  {detail.accommodation_media.slice(0, 2).map((photo) => (
                    <figure key={photo.id} className="overflow-hidden bg-[#101c18]">
                      <div className="relative aspect-[16/9] w-full">
                        <GovernedMediaFrame
                          src={photo.card_url || photo.thumbnail_url}
                          alt={photo.alt_text || detail.accommodation_area_note || detail.name}
                          sizes="(max-width: 640px) 100vw, 380px"
                          testId={`accom-${photo.id}`}
                          fallback={
                            <EditorialDestinationArt
                              title={detail.name}
                              regionLabel="Khu vực lưu trú gợi ý"
                              motif={motif}
                              hideTitle
                            />
                          }
                        />
                      </div>
                      <figcaption className="px-2.5 py-2 text-[11px] text-[#d6cebe]">
                        {photo.caption || "Ảnh minh họa khu vực lưu trú"}
                        {photo.attribution_text ? ` · ${photo.attribution_text}` : ""}
                      </figcaption>
                    </figure>
                  ))}
                </div>
              ) : null}
              <p className="mt-4 text-xs text-[var(--v2j-ink-muted)]">
                Chỉ gợi ý khu vực lưu trú, chưa gồm khách sạn hay giá phòng.
              </p>
            </section>
          ) : null}

          {/* 4. Modeled Transport Preview (Pilot Clusters — city hubs for coach) */}
          {detail.transport_previews?.length ? (
            <section className="v2j-editorial-enter v2j-stagger-2 border-t border-[var(--v2j-hairline)] pt-7">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <p className="v2j-eyebrow v2j-eyebrow--sage">Di chuyển mô phỏng</p>
                  <h2 className="v2j-serif mt-1.5 text-3xl flex items-center gap-2.5">
                    <Plane className="size-5 text-[var(--v2j-gold)]" aria-hidden="true" />
                    Ước tính di chuyển tới {detail.name}
                  </h2>
                </div>
                <div className="flex flex-wrap gap-1.5" hidden={!hasModeledRoute}>
                  {(["SGN", "HAN", "DAD"] as const).map((code) => (
                    <button
                      key={code}
                      type="button"
                      className={
                        selectedOrigin === code
                          ? "v2j-btn-primary v2j-btn-sm"
                          : "v2j-btn-secondary v2j-btn-sm"
                      }
                      onClick={() => setSelectedOrigin(code)}
                    >
                      Từ {ORIGIN_VI[code]}
                    </button>
                  ))}
                </div>
              </div>

              {hasModeledRoute ? null : (
                <p className="mt-5 border border-[var(--v2j-hairline)] bg-white p-4 text-sm text-[var(--v2j-ink-muted)]">
                  ADORA chưa có tuyến di chuyển mô phỏng tới {detail.name}. Lịch trình chỉ tính các
                  điểm tham quan tại đây; bạn tự sắp xếp chặng đi và về.
                </p>
              )}
              <div className="mt-5 grid gap-3">
                {transportForOrigin?.options.map((opt) => (
                  <div
                    key={opt.id}
                    className="flex flex-wrap items-center justify-between gap-4 border border-[var(--v2j-hairline)] bg-white p-4"
                  >
                    <div className="flex items-center gap-3.5">
                      {opt.illustrative_media?.thumbnail_url ? (
                        <div className="relative h-14 w-24 shrink-0 overflow-hidden bg-[#131f1a]">
                          <GovernedMediaFrame
                            src={opt.illustrative_media.thumbnail_url}
                            alt={opt.illustrative_media.alt_text || `Ảnh minh họa ${opt.carrier}`}
                            sizes="96px"
                            testId={`transport-${opt.id}`}
                            fallback={
                              <div className="flex h-full w-full items-center justify-center text-[10px] text-[#cfc6b6]">
                                Minh họa
                              </div>
                            }
                          />
                        </div>
                      ) : null}
                      <div>
                        <p className="text-sm font-semibold text-[var(--v2j-ink)]">
                          {opt.mode === "flight"
                            ? "Máy bay mô phỏng"
                            : opt.mode === "coach"
                              ? "Xe khách mô phỏng"
                              : "Di chuyển nội vùng"}{" "}
                          · {opt.carrier}
                        </p>
                        <p className="mt-1 text-xs text-[var(--v2j-ink-muted)]">
                          {opt.mode === "coach"
                            ? `Điểm đón: ${COACH_ORIGIN_CITY_VI[selectedOrigin]} · `
                            : ""}
                          Tổng thời gian ước tính:{" "}
                          {formatMinutes(opt.estimated_door_to_door_minutes)}
                        </p>
                        {opt.illustrative_media ? (
                          <p className="mt-0.5 text-[11px] text-[var(--v2j-ink-muted)]">
                            {opt.illustrative_media.illustrative_notice ??
                              "Ảnh minh họa cho dịch vụ di chuyển mô phỏng"}
                          </p>
                        ) : null}
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="text-base font-bold text-[var(--v2j-ink)]">
                        {formatVnd(opt.illustrative_fare_vnd)}
                      </p>
                      <p className="text-[11px] text-[var(--v2j-ink-muted)]">
                        / người / chiều · Mô phỏng
                      </p>
                    </div>
                  </div>
                ))}
              </div>
              {detail.local_transfer_media?.thumbnail_url ? (
                <div
                  className="mt-3 flex flex-wrap items-center gap-3.5 border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] p-4"
                  data-v2j-detail-local-transfer
                >
                  <div className="relative h-14 w-24 shrink-0 overflow-hidden bg-[#131f1a]">
                    <GovernedMediaFrame
                      src={detail.local_transfer_media.thumbnail_url}
                      alt={
                        detail.local_transfer_media.alt_text ||
                        `Ảnh minh họa di chuyển nội vùng tại ${detail.name}`
                      }
                      sizes="96px"
                      testId="transport-local"
                      fallback={
                        <div className="flex h-full w-full items-center justify-center text-[10px] text-[#cfc6b6]">
                          Minh họa
                        </div>
                      }
                    />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-[var(--v2j-ink)]">
                      Di chuyển nội vùng mô phỏng tại {detail.name}
                    </p>
                    <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                      {detail.local_transfer_media.illustrative_notice ??
                        "Ảnh minh họa cho dịch vụ di chuyển nội vùng mô phỏng"}
                    </p>
                  </div>
                </div>
              ) : null}
            </section>
          ) : null}

          {/* 5. Related references in the same province (Discovery Entries) */}
          {detail.sibling_references?.length ? (
            <section className="v2j-editorial-enter v2j-stagger-2 border-t border-[var(--v2j-hairline)] pt-7">
              <p className="v2j-eyebrow v2j-eyebrow--sage">
                Cùng ở {detail.province_name}
              </p>
              <h2 className="v2j-serif mt-1.5 text-3xl">Điểm đến gần đó</h2>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {detail.sibling_references.map((sib) => (
                  <Link
                    key={sib.slug}
                    href={`/destinations/${sib.slug}`}
                    className="flex items-center justify-between gap-3 border border-[var(--v2j-hairline)] bg-white p-4 transition-colors hover:border-[var(--v2j-forest)]"
                  >
                    <div>
                      <p className="text-sm font-semibold text-[var(--v2j-ink)]">
                        {sib.display_name}
                      </p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        {sib.type_label_vi}
                      </p>
                    </div>
                    <ArrowUpRight className="size-4 shrink-0 text-[var(--v2j-gold)]" aria-hidden="true" />
                  </Link>
                ))}
              </div>
            </section>
          ) : null}
        </div>

        {/* Right Editorial Sidebar */}
        <aside className="grid gap-6">
          {/* Multi-point SchematicRouteMap ONLY when >= 2 verified points exist */}
          {schematicPoints.length >= 2 ? (
            <SchematicRouteMap points={schematicPoints} areaLabel={detail.name} />
          ) : (
            <div className="v2j-dossier-card v2j-dossier-card--obsidian">
              <p className="v2j-eyebrow">Thông tin nhanh</p>
              <h3 className="v2j-serif mt-2.5 text-2xl text-[#f8f3ea]">{detail.name}</h3>
              <dl className="mt-4 grid gap-3 border-t border-white/15 pt-4 text-xs text-[#d6cec0]">
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-[#a89f90]">Tỉnh/thành</dt>
                  <dd className="font-medium text-white">
                    {detail.province_name}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-[#a89f90]">Phân loại</dt>
                  <dd className="font-medium text-white">{detail.tagline}</dd>
                </div>
                {typeof detail.latitude === "number" && typeof detail.longitude === "number" ? (
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-[#a89f90]">Tọa độ</dt>
                    <dd className="font-mono text-[#e9decb]">
                      {detail.latitude.toFixed(4)}°N, {detail.longitude.toFixed(4)}°E
                    </dd>
                  </div>
                ) : null}
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-[#a89f90]">Lịch trình theo ngày</dt>
                  <dd className="font-medium text-[var(--v2j-gold-bright)]">
                    {detail.planning_eligible ? "Có thể thêm vào" : "Chưa có"}
                  </dd>
                </div>
              </dl>

              <p className="mt-4 text-xs leading-6 text-[#c4bcad]">
                {detail.planning_eligible
                  ? "ADORA có thể xếp điểm này vào lịch trình theo ngày của bạn."
                  : "Điểm này chưa có lịch trình theo ngày. Trợ lý ADORA có thể gợi ý nơi tương tự đã có lịch trình."}
              </p>

              <div className="mt-5 grid gap-2">
                <button
                  type="button"
                  className="v2j-btn-gold v2j-btn-sm w-full"
                  onClick={(e) =>
                    openWithContext(e.currentTarget, {
                      prompt: `Gợi ý điểm đến giống ${detail.name} (${detail.province_name}) và đã có lịch trình theo ngày.`,
                    })
                  }
                >
                  <Sparkles className="size-3.5" aria-hidden="true" />
                  Gợi ý nơi tương tự
                </button>
                <Link href="/destinations" className="v2j-btn-ghost v2j-btn-sm w-full">
                  <Compass className="size-3.5" aria-hidden="true" />
                  Khám phá thêm điểm đến
                </Link>
              </div>
            </div>
          )}

          {/* Assistant and disclosures */}
          <div className="v2j-dossier-card">
            <p className="v2j-eyebrow v2j-eyebrow--sage">Thông tin cần biết</p>
            <ul className="mt-3 grid gap-2.5 text-xs leading-6 text-[var(--v2j-ink-muted)]">
              {detail.disclosures.map((line) => (
                <li key={line} className="flex gap-2">
                  <MapPin className="mt-1 size-3.5 shrink-0 text-[var(--v2j-gold)]" aria-hidden="true" />
                  <span>{line}</span>
                </li>
              ))}
            </ul>
            {detail.label_refined ? (
              <p className="mt-3 border-t border-[var(--v2j-hairline)] pt-3 text-[11px] text-[var(--v2j-ink-muted)]">
                Tên gốc của <strong>{detail.name}</strong>: <code>{detail.source_name}</code>
              </p>
            ) : null}
          </div>
        </aside>
      </section>
    </div>
  );
}
