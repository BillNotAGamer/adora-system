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
import { GovernedMediaFrame } from "@/components/journey/governed-media-frame";
import { ORIGIN_VI, formatMinutes, formatVnd } from "@/lib/concierge-v2";

interface RepresentativeActivity {
  id: string;
  name: string;
  source_name: string;
  taxonomy: string;
  topics: string[];
  quality: string;
  latitude: number;
  longitude: number;
  media?: {
    id: string;
    thumbnail_url: string;
    card_url: string;
    alt_text?: string;
    caption?: string;
    attribution_text?: string;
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
  disclosures: string[];
}

const INTENT_VI: Record<string, string> = {
  nature: "Thiên nhiên & tĩnh lặng",
  culture: "Văn hoá & di sản",
  food: "Nhịp sống & ẩm thực",
  relaxation: "Nghỉ dưỡng chậm",
  discovery: "Khám phá vùng đất",
};

const INTENT_APPEAL_VI: Record<string, string> = {
  nature:
    "Phù hợp với những du khách muốn rời xa nhịp gấp gáp để ưu tiên không gian mở, cảnh quan tự nhiên và khoảng thở sâu.",
  culture:
    "Lý tưởng cho hành trình tìm hiểu kiến trúc, bảo tàng, ký ức địa phương và chiều sâu bản sắc từng vùng.",
  relaxation:
    "Dễ sắp xếp lịch trình thưa thoáng, chừa nhiều khoảng nghỉ giữa ngày thay vì chạy theo danh sách điểm đến dày đặc.",
  food: "Thuận tiện kết hợp tản bộ giữa các khu dân cư trung tâm và tự trải nghiệm nhịp sống bản địa theo sở thích riêng.",
  discovery:
    "Mang giá trị mở rộng góc nhìn địa lý tại địa phương, gợi ý điểm neo rõ ràng để bạn tiếp tục tìm hiểu sâu hơn trước khi quyết định.",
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

function inferMotif(detail: DestinationDetailPayload): EditorialMotif {
  if (detail.cluster === "dalat") return "highland";
  if (detail.cluster === "hanoi") return "heritage";
  if (detail.cluster === "danang-hoian") return "coastal";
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
    <div aria-busy="true" aria-label="Đang tải hồ sơ điểm đến">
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
        if (active) setNotFound(true);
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

  if (notFound || !detail) {
    return (
      <div className="v2j-container py-16">
        <div className="v2j-journal-cover">
          <p className="v2j-eyebrow v2j-eyebrow--sage">Không tìm thấy hồ sơ điểm đến</p>
          <h1 className="v2j-serif mt-3 text-4xl">Điểm đến này chưa có trong danh mục ADORA.</h1>
          <p className="mt-3 max-w-xl text-sm leading-7 text-[var(--v2j-ink-muted)]">
            Hãy quay lại bộ sưu tập 170 tham chiếu trên 34 tỉnh/thành hoặc trao đổi trực tiếp với AI
            Concierge để tìm điểm đến gần gu trải nghiệm của bạn.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href="/destinations" className="v2j-btn-primary v2j-btn-sm">
              <ArrowLeft className="size-3.5" aria-hidden="true" />
              Về danh mục Điểm đến
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const motif = inferMotif(detail);
  const transportForOrigin = detail.transport_previews?.find((g) => g.origin === selectedOrigin);

  // Only plot SchematicRouteMap when we have >= 2 verified reference stops (never an oversized 1-point box!)
  const schematicPoints: SchematicPoint[] =
    detail.representative_activities && detail.representative_activities.length >= 2
      ? detail.representative_activities.map((a, idx) => ({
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
                  caption="Minh hoạ biên tập · Không phải ảnh chụp địa điểm"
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
              aria-label="Breadcrumb"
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
                  ? `Hỗ trợ ghép lịch trình (${detail.eligible_activity_count ?? 0} điểm nguồn)`
                  : detail.reference_kind === "settlement"
                    ? "Vùng khám phá địa lý"
                    : "Tham chiếu khám phá"}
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
                Mở Không gian Hành trình
                <ArrowUpRight className="size-4" aria-hidden="true" />
              </Link>
            ) : (
              <span
                className="inline-flex items-center gap-2 border border-white/20 bg-black/35 px-3.5 py-2 text-xs text-[#e5ddce]"
                data-v2j-discovery-only-notice
              >
                <Info className="size-3.5 text-[var(--v2j-gold)]" aria-hidden="true" />
                Phạm vi khám phá · Chưa ghép lịch trình theo ngày
              </span>
            )}

            <button
              type="button"
              className="v2j-btn-ghost"
              data-v2j-detail-ask-concierge
              onClick={(e) =>
                openWithContext(e.currentTarget, {
                  prompt: detail.planning_eligible
                    ? `Gợi ý giúp mình hành trình ${detail.name} 3–4 ngày theo phong cách nhẹ nhàng.`
                    : `Cho mình biết thêm về ${detail.name} (${detail.province_name}) và gợi ý cụm điểm đến lân cận đang hỗ trợ ghép lịch trình chi tiết.`,
                })
              }
            >
              <Sparkles className="size-4" aria-hidden="true" />
              Trò chuyện cùng AI Concierge
            </button>
          </div>
        </div>
      </section>

      {/* Main Editorial Narrative Body */}
      <section className="v2j-container v2j-ws-body">
        <div className="grid gap-10">
          {/* 1. Destination Story & Travel-Intent Alignment */}
          <article className="v2j-journal-cover v2j-editorial-enter">
            <p className="v2j-eyebrow v2j-eyebrow--sage">Bản sắc & câu chuyện điểm đến</p>
            <h2 className="v2j-serif mt-2.5 text-[clamp(1.85rem,3vw,2.6rem)] leading-[1.08]">
              Cảm nhận {detail.name} theo nhịp riêng.
            </h2>
            <p className="mt-4 text-base leading-8 text-[var(--v2j-ink)]">{detail.story}</p>
            <p className="mt-4 border-l-2 border-[var(--v2j-gold)] pl-4 text-sm leading-7 text-[var(--v2j-ink-muted)]">
              <strong className="text-[var(--v2j-ink)]">Gợi ý phong cách khám phá: </strong>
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
                            caption="Ảnh đã thu hồi hoặc đang cập nhật"
                          />
                        }
                      />
                    </div>
                    <figcaption className="px-2.5 py-2 text-[11px] text-[#d6cebe]">
                      {photo.caption || detail.name}
                      {photo.attribution_text ? ` · ${photo.attribution_text}` : ""}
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
                Vì sao {detail.name} gợi mở cảm hứng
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

          {/* 2. Representative Grounded Stops (Pilot Clusters) */}
          {detail.representative_activities?.length ? (
            <section className="v2j-editorial-enter v2j-stagger-1">
              <div className="flex flex-wrap items-end justify-between gap-2">
                <div>
                  <p className="v2j-eyebrow v2j-eyebrow--sage">
                    Những điểm dừng tiêu biểu có nguồn
                  </p>
                  <h2 className="v2j-serif mt-1.5 text-3xl">
                    Dấu ấn không gian tại {detail.name}
                  </h2>
                </div>
                <span className="text-xs text-[var(--v2j-ink-muted)]">
                  Trích từ {detail.eligible_activity_count} điểm tham chiếu đủ điều kiện
                </span>
              </div>

              <div className="mt-5 grid gap-0 border-t border-[var(--v2j-hairline)] sm:grid-cols-2">
                {detail.representative_activities.map((act, idx) => (
                  <div
                    key={act.id}
                    className="flex gap-3.5 border-b border-[var(--v2j-hairline)] py-4 pr-4"
                  >
                    {act.media?.thumbnail_url ? (
                      <div className="relative h-16 w-24 shrink-0 overflow-hidden bg-[#131f1a]">
                        <GovernedMediaFrame
                          src={act.media.thumbnail_url}
                          alt={act.media.alt_text || act.name}
                          sizes="96px"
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
                        {act.taxonomy} · Giờ mở cửa &amp; giá vé cần xác nhận trực tiếp
                      </p>
                      {act.media?.attribution_text ? (
                        <p className="mt-0.5 text-[11px] text-[var(--v2j-ink-muted)]">
                          {act.media.attribution_text}
                        </p>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          ) : null}

          {/* 3. Accommodation Area Guidance (Pilot Clusters) */}
          {detail.accommodation_area_note ? (
            <section className="v2j-editorial-enter v2j-stagger-2 border-t border-[var(--v2j-hairline)] pt-7">
              <p className="v2j-eyebrow v2j-eyebrow--sage">Định hướng khu vực nghỉ chân</p>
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
                        {photo.caption || "Ảnh minh hoạ khu vực lưu trú"}
                        {photo.attribution_text ? ` · ${photo.attribution_text}` : ""}
                      </figcaption>
                    </figure>
                  ))}
                </div>
              ) : null}
              <p className="mt-4 text-xs text-[var(--v2j-ink-muted)]">
                Chỉ mang tính định hướng vị trí địa lý biên tập — ADORA không bịa tên khách sạn,
                hạng sao hay giá phòng.
              </p>
            </section>
          ) : null}

          {/* 4. Modeled Transport Preview (Pilot Clusters — honest city hubs for coach!) */}
          {detail.transport_previews?.length ? (
            <section className="v2j-editorial-enter v2j-stagger-2 border-t border-[var(--v2j-hairline)] pt-7">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <p className="v2j-eyebrow v2j-eyebrow--sage">Kết nối mô phỏng</p>
                  <h2 className="v2j-serif mt-1.5 text-3xl flex items-center gap-2.5">
                    <Plane className="size-5 text-[var(--v2j-gold)]" aria-hidden="true" />
                    Ước tính di chuyển tới {detail.name}
                  </h2>
                </div>
                <div className="flex flex-wrap gap-1.5">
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
                            alt={opt.illustrative_media.alt_text || `Ảnh minh hoạ ${opt.carrier}`}
                            sizes="96px"
                            testId={`transport-${opt.id}`}
                            fallback={
                              <div className="flex h-full w-full items-center justify-center text-[10px] text-[#cfc6b6]">
                                Minh hoạ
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
                          Tổng thời gian cửa-tới-cửa ước tính:{" "}
                          {formatMinutes(opt.estimated_door_to_door_minutes)}
                        </p>
                        {opt.illustrative_media ? (
                          <p className="mt-0.5 text-[11px] text-[var(--v2j-ink-muted)]">
                            {opt.illustrative_media.illustrative_notice ??
                              "Ảnh minh hoạ cho dịch vụ di chuyển mô phỏng"}
                          </p>
                        ) : null}
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="text-base font-bold text-[var(--v2j-ink)]">
                        {formatVnd(opt.illustrative_fare_vnd)}
                      </p>
                      <p className="text-[11px] text-[var(--v2j-ink-muted)]">
                        / khách / chiều · Mô phỏng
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
                        `Ảnh minh hoạ di chuyển nội vùng tại ${detail.name}`
                      }
                      sizes="96px"
                      testId="transport-local"
                      fallback={
                        <div className="flex h-full w-full items-center justify-center text-[10px] text-[#cfc6b6]">
                          Minh hoạ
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
                        "Ảnh minh hoạ cho dịch vụ di chuyển nội vùng mô phỏng"}
                    </p>
                  </div>
                </div>
              ) : null}
            </section>
          ) : null}

          {/* 5. Related Verified References in Same Province (Discovery Entries) */}
          {detail.sibling_references?.length ? (
            <section className="v2j-editorial-enter v2j-stagger-2 border-t border-[var(--v2j-hairline)] pt-7">
              <p className="v2j-eyebrow v2j-eyebrow--sage">
                Cùng địa bàn {detail.province_name}
              </p>
              <h2 className="v2j-serif mt-1.5 text-3xl">Các điểm tham chiếu lân cận có nguồn</h2>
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
              <p className="v2j-eyebrow">Hồ sơ địa lý &amp; phạm vi hỗ trợ</p>
              <h3 className="v2j-serif mt-2.5 text-2xl text-[#f8f3ea]">{detail.name}</h3>
              <dl className="mt-4 grid gap-3 border-t border-white/15 pt-4 text-xs text-[#d6cec0]">
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-[#a89f90]">Đơn vị hành chính</dt>
                  <dd className="font-medium text-white">
                    {detail.province_name} ({detail.province_code})
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-[#a89f90]">Phân loại</dt>
                  <dd className="font-medium text-white">{detail.tagline}</dd>
                </div>
                {typeof detail.latitude === "number" && typeof detail.longitude === "number" ? (
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-[#a89f90]">Toạ độ tham chiếu</dt>
                    <dd className="font-mono text-[#e9decb]">
                      {detail.latitude.toFixed(4)}°N, {detail.longitude.toFixed(4)}°E
                    </dd>
                  </div>
                ) : null}
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-[#a89f90]">Ghép lịch trình ngày</dt>
                  <dd className="font-medium text-[var(--v2j-gold-bright)]">
                    Chưa hỗ trợ (Khám phá)
                  </dd>
                </div>
              </dl>

              <p className="mt-4 text-xs leading-6 text-[#c4bcad]">
                ADORA chỉ ghép lịch trình theo ngày khi có đủ điểm dừng đã đối chiếu nguồn. Bạn có
                thể trao đổi cùng AI Concierge để tìm cụm thay thế có lịch trình chi tiết ngay hôm
                nay.
              </p>

              <div className="mt-5 grid gap-2">
                <button
                  type="button"
                  className="v2j-btn-gold v2j-btn-sm w-full"
                  onClick={(e) =>
                    openWithContext(e.currentTarget, {
                      prompt: `Mình thích phong cách của ${detail.name} (${detail.province_name}). Gợi ý cho mình một cụm đã hỗ trợ lịch trình chi tiết phù hợp nhất nhé.`,
                    })
                  }
                >
                  <Sparkles className="size-3.5" aria-hidden="true" />
                  Gợi ý cụm thay thế cùng AI
                </button>
                <Link href="/destinations" className="v2j-btn-ghost v2j-btn-sm w-full">
                  <Compass className="size-3.5" aria-hidden="true" />
                  Khám phá thêm điểm đến
                </Link>
              </div>
            </div>
          )}

          {/* Contextual Concierge & Disclosures */}
          <div className="v2j-dossier-card">
            <p className="v2j-eyebrow v2j-eyebrow--sage">Minh bạch nguồn dữ liệu</p>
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
                Tên hiển thị biên tập: <strong>{detail.name}</strong> (nguồn gốc:{" "}
                <code>{detail.source_name}</code>).
              </p>
            ) : null}
          </div>
        </aside>
      </section>
    </div>
  );
}
