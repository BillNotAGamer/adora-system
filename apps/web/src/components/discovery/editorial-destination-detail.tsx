"use client";

import { ArrowUpRight, Compass, MapPin, Sparkles, TrainFront } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useState } from "react";

import "@/components/journey/v2-journey.css";
import { useConcierge } from "@/components/concierge/concierge-provider";
import {
  EditorialDestinationArt,
  SchematicRouteMap,
} from "@/components/journey/editorial-destination-art";
import { INTEREST_VI, ORIGIN_VI, formatMinutes, formatVnd } from "@/lib/concierge-v2";

interface RepresentativeActivity {
  id: string;
  name: string;
  source_name: string;
  taxonomy: string;
  topics: string[];
  quality: string;
  latitude: number;
  longitude: number;
  licenses: string[];
}

interface TransportPreviewGroup {
  origin: "SGN" | "HAN" | "DAD";
  options: Array<{
    id: string;
    mode: string;
    carrier: string;
    estimated_minutes: number;
    estimated_door_to_door_minutes: number;
    illustrative_fare_vnd: number;
  }>;
}

interface DestinationDetailData {
  kind: "pilot_cluster" | "discovery_entry";
  slug: string;
  id?: string;
  cluster: string;
  cluster_slug?: string;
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
  eligible_activity_count?: number;
  representative_activities?: RepresentativeActivity[];
  accommodation_area_note?: string;
  accommodation_alternatives?: string[];
  transport_previews?: TransportPreviewGroup[];
  latitude?: number;
  longitude?: number;
  quality?: string;
  licenses?: string[];
  sibling_references?: Array<{
    slug: string;
    display_name: string;
    reference_kind: string;
    type_label_vi: string;
  }>;
  disclosures: string[];
  overlay_version: string;
}

export function EditorialDestinationDetail({ slug }: Readonly<{ slug: string }>) {
  const { openWithContext } = useConcierge();
  const [detail, setDetail] = useState<DestinationDetailData | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFoundErr, setNotFoundErr] = useState(false);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const resp = await fetch(
          `/api/customer/concierge?action=destination-detail&slug=${encodeURIComponent(slug)}`,
          { cache: "no-store" },
        );
        if (resp.status === 404) {
          if (active) setNotFoundErr(true);
          return;
        }
        if (!resp.ok) throw new Error("unavailable");
        const data = (await resp.json()) as DestinationDetailData;
        if (active) setDetail(data);
      } catch {
        if (active) setNotFoundErr(true);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [slug]);

  if (loading) {
    return (
      <div className="v2j-container py-20">
        <div className="v2j-dossier-card v2j-dossier-card--ivory">
          <p className="v2j-eyebrow">Đang tải hồ sơ điểm đến</p>
          <p className="mt-2 text-sm text-[var(--v2j-ink-muted)]">
            Đang đối chiếu dữ liệu địa lý và độ phủ lập kế hoạch…
          </p>
        </div>
      </div>
    );
  }

  if (notFoundErr || !detail) {
    return (
      <div className="v2j-container py-20">
        <div className="v2j-dossier-card">
          <p className="v2j-eyebrow">Không tìm thấy điểm đến</p>
          <h1 className="v2j-serif mt-3 text-4xl">Hồ sơ này chưa có trong danh mục ADORA.</h1>
          <p className="mt-3 text-sm text-[var(--v2j-ink-muted)]">
            Bạn có thể quay lại danh mục 170 điểm tham chiếu trên 34 tỉnh/thành hoặc hỏi trực tiếp AI Concierge.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href="/destinations" className="v2j-btn-primary">
              ← Quay lại Điểm đến
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const motif =
    detail.cluster === "hanoi"
      ? "heritage"
      : detail.cluster === "danang-hoian"
        ? "coastal"
        : detail.cluster === "dalat"
          ? "highland"
          : "discovery";

  const mapPoints =
    detail.representative_activities?.map((act, idx) => ({
      id: act.id,
      label: act.name,
      day: 1,
      order: idx + 1,
      latitude: act.latitude,
      longitude: act.longitude,
    })) ??
    (typeof detail.latitude === "number" && typeof detail.longitude === "number"
      ? [
          {
            id: detail.id ?? detail.slug,
            label: detail.name,
            day: 1,
            order: 1,
            latitude: detail.latitude,
            longitude: detail.longitude,
          },
        ]
      : []);

  return (
    <div data-v2j-destination-detail={detail.slug}>
      {/* Editorial Hero */}
      <section className="v2j-ws-hero">
        {detail.hero_image ? (
          <>
            <Image
              src={detail.hero_image}
              alt={detail.name}
              fill
              priority
              sizes="100vw"
              className="object-cover opacity-45"
            />
            <div
              className="absolute inset-0"
              style={{
                background:
                  "linear-gradient(180deg, rgba(13,22,19,0.55) 0%, rgba(13,22,19,0.9) 100%)",
              }}
            />
          </>
        ) : (
          <div className="absolute inset-0 opacity-65">
            <EditorialDestinationArt
              title={detail.name}
              regionLabel={detail.region_label}
              motif={motif}
              latitude={detail.latitude}
              longitude={detail.longitude}
            />
          </div>
        )}

        <div className="v2j-container v2j-ws-hero-inner">
          <div>
            <nav aria-label="Breadcrumb" className="mb-5 flex items-center gap-2 text-xs text-[#cfc8ba]">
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

            <div className="flex flex-wrap items-center gap-2">
              <span className="v2j-eyebrow">{detail.region_label}</span>
              <span className="v2j-pill v2j-pill--dark">
                {detail.planning_eligible
                  ? "Hỗ trợ ghép lịch trình đầy đủ"
                  : detail.reference_kind === "settlement"
                    ? "Vùng khám phá · Chỉ tham chiếu"
                    : "Điểm tham quan · Chỉ khám phá"}
              </span>
            </div>

            <h1 className="v2j-serif mt-4 text-[clamp(2.8rem,7vw,5.4rem)] leading-[0.94] text-[#f9f6f0]">
              {detail.name}
            </h1>
            <p className="mt-4 max-w-2xl text-base leading-7 text-[#dfd7c8]">{detail.story}</p>

            {detail.intents.length ? (
              <div className="mt-5 flex flex-wrap gap-2">
                {detail.intents.map((tag) => (
                  <span key={tag} className="v2j-pill v2j-pill--dark">
                    {INTEREST_VI[tag] ?? tag}
                  </span>
                ))}
              </div>
            ) : null}
          </div>

          <div className="flex flex-col gap-3 sm:items-end">
            {detail.planning_eligible ? (
              <Link
                href={`/journey?destination=${detail.cluster}`}
                className="v2j-btn-gold w-full sm:w-auto"
                data-v2j-detail-start-workspace
              >
                Bắt đầu hành trình trong Workspace
                <ArrowUpRight className="size-4" aria-hidden="true" />
              </Link>
            ) : (
              <div
                className="v2j-dossier-card v2j-dossier-card--obsidian w-full text-xs text-[#dfd7c8]"
                data-v2j-discovery-only-notice
              >
                <strong className="text-[var(--v2j-gold-bright)]">Phạm vi khám phá địa lý:</strong>{" "}
                ADORA chưa mở ghép lịch trình chi tiết theo ngày cho {detail.name} — không tự tạo lịch trình giả.
              </div>
            )}
            <button
              type="button"
              className="v2j-btn-ghost w-full sm:w-auto"
              data-v2j-detail-ask-concierge
              onClick={(e) =>
                openWithContext(e.currentTarget, {
                  prompt: detail.planning_eligible
                    ? `Mình muốn lập lịch trình 3 ngày đến ${detail.name} từ TP.HCM.`
                    : `Mình đang xem ${detail.name} (${detail.province_name}). ADORA có hỗ trợ lập lịch trình tại đây hay gợi ý cụm tương đương không?`,
                })
              }
            >
              <Sparkles className="size-4" aria-hidden="true" />
              Thảo luận cùng AI Concierge
            </button>
          </div>
        </div>
      </section>

      {/* Main Editorial Content */}
      <div className="v2j-container py-14 sm:py-20">
        <div className="grid gap-10 lg:grid-cols-[minmax(0,1.45fr)_minmax(19rem,0.75fr)]">
          <div className="grid gap-10">
            {/* Exploration Style & Accommodation Context */}
            <section className="v2j-dossier-card">
              <p className="v2j-eyebrow v2j-eyebrow--sage">Nhịp khám phá gợi ý</p>
              <h2 className="v2j-serif mt-2 text-3xl">Cách cảm nhận {detail.name}</h2>
              <p className="mt-3 text-sm leading-7 text-[var(--v2j-ink-muted)]">
                {detail.exploration_style}
              </p>
              {detail.accommodation_area_note ? (
                <div className="mt-5 border-t border-[var(--v2j-hairline)] pt-5">
                  <p className="text-xs font-bold tracking-[0.14em] uppercase text-[#466057]">
                    Gợi ý khu vực lưu trú biên tập (chưa gồm khách sạn hay giá phòng)
                  </p>
                  <p className="mt-2 text-sm font-semibold">{detail.accommodation_area_note}</p>
                  {detail.accommodation_alternatives?.length ? (
                    <ul className="mt-3 grid gap-2 text-xs leading-6 text-[var(--v2j-ink-muted)]">
                      {detail.accommodation_alternatives.map((alt) => (
                        <li key={alt}>• {alt}</li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              ) : null}
            </section>

            {/* Representative Grounded Activities (Pilot Clusters) */}
            {detail.representative_activities?.length ? (
              <section className="v2j-dossier-card">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div>
                    <p className="v2j-eyebrow v2j-eyebrow--sage">
                      {detail.eligible_activity_count} điểm tham chiếu đủ điều kiện
                    </p>
                    <h2 className="v2j-serif mt-2 text-3xl">Điểm dừng tiêu biểu có nguồn</h2>
                  </div>
                </div>
                <div className="mt-6 grid gap-4 sm:grid-cols-2">
                  {detail.representative_activities.map((act) => (
                    <div
                      key={act.id}
                      className="border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] p-4"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[0.68rem] font-bold tracking-[0.12em] uppercase text-[#466057]">
                          {act.taxonomy}
                        </span>
                        <span className="v2j-pill">{act.quality}</span>
                      </div>
                      <h3 className="mt-2 font-semibold text-[var(--v2j-ink)]">{act.name}</h3>
                      <p className="mt-1 text-xs text-[var(--v2j-ink-muted)]">
                        Toạ độ tham chiếu: {act.latitude.toFixed(4)}, {act.longitude.toFixed(4)}
                      </p>
                    </div>
                  ))}
                </div>
              </section>
            ) : null}

            {/* Modeled Transport Preview (Pilot Clusters) */}
            {detail.transport_previews?.length ? (
              <section className="v2j-dossier-card">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="v2j-eyebrow v2j-eyebrow--sage">Mạng lưới di chuyển mô phỏng</p>
                    <h2 className="v2j-serif mt-2 text-3xl">Phương án tiếp cận {detail.name}</h2>
                  </div>
                  <span className="v2j-pill v2j-pill--discovery">DEMO — NOT VALID FOR TRAVEL</span>
                </div>
                <div className="mt-6 grid gap-5">
                  {detail.transport_previews.map((grp) => (
                    <div key={grp.origin} className="border-t border-[var(--v2j-hairline)] pt-4">
                      <p className="mb-3 flex items-center gap-2 text-xs font-bold tracking-[0.12em] uppercase text-[#466057]">
                        <TrainFront className="size-3.5" aria-hidden="true" />
                        Xuất phát từ {ORIGIN_VI[grp.origin] ?? grp.origin}
                      </p>
                      <div className="grid gap-3 sm:grid-cols-2">
                        {grp.options.map((opt) => (
                          <div
                            key={opt.id}
                            className="flex items-center justify-between gap-3 border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] p-3.5"
                          >
                            <div>
                              <p className="text-sm font-semibold">{opt.carrier}</p>
                              <p className="text-xs text-[var(--v2j-ink-muted)]">
                                {opt.mode === "flight"
                                  ? "Máy bay (mô phỏng)"
                                  : opt.mode === "coach"
                                    ? "Xe khách (mô phỏng)"
                                    : "Nội vùng"}{" "}
                                · Tổng {formatMinutes(opt.estimated_door_to_door_minutes)}
                              </p>
                            </div>
                            <span className="text-sm font-bold text-[var(--v2j-forest)]">
                              {formatVnd(opt.illustrative_fare_vnd)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            ) : null}

            {/* Sibling province references for Discovery-only entries */}
            {detail.sibling_references?.length ? (
              <section className="v2j-dossier-card">
                <p className="v2j-eyebrow v2j-eyebrow--sage">
                  Cùng tỉnh/thành · {detail.province_name}
                </p>
                <h2 className="v2j-serif mt-2 text-2xl">Các tham chiếu lân cận</h2>
                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  {detail.sibling_references.map((sib) => (
                    <Link
                      key={sib.slug}
                      href={`/destinations/${sib.slug}`}
                      className="flex items-center justify-between border border-[var(--v2j-hairline)] p-3.5 hover:border-[var(--v2j-ink)]"
                    >
                      <div>
                        <p className="text-sm font-semibold">{sib.display_name}</p>
                        <p className="text-xs text-[var(--v2j-ink-muted)]">{sib.type_label_vi}</p>
                      </div>
                      <Compass className="size-4 text-[var(--v2j-gold)]" aria-hidden="true" />
                    </Link>
                  ))}
                </div>
              </section>
            ) : null}
          </div>

          {/* Right Column: Geographic Context & Source Disclosures */}
          <aside className="grid content-start gap-6">
            {mapPoints.length ? (
              <SchematicRouteMap points={mapPoints} areaLabel={detail.province_name} />
            ) : null}

            <section className="v2j-dossier-card v2j-dossier-card--ivory">
              <p className="v2j-eyebrow v2j-eyebrow--sage">Minh bạch nguồn & Giới hạn</p>
              <ul className="mt-3 grid gap-2.5 text-xs leading-6 text-[var(--v2j-ink-muted)]">
                {detail.disclosures.map((note) => (
                  <li key={note} className="flex gap-2">
                    <MapPin className="mt-1 size-3.5 shrink-0 text-[var(--v2j-gold)]" aria-hidden="true" />
                    <span>{note}</span>
                  </li>
                ))}
              </ul>

              <details className="mt-4 border-t border-[var(--v2j-hairline)] pt-3 text-xs text-[var(--v2j-ink-muted)]">
                <summary className="cursor-pointer font-semibold">
                  Thông tin định danh & giấy phép nguồn
                </summary>
                <dl className="mt-2 grid gap-1">
                  <div>
                    <dt className="inline font-semibold">Tên nguồn gốc: </dt>
                    <dd className="inline">{detail.source_name}</dd>
                  </div>
                  {detail.id ? (
                    <div>
                      <dt className="inline font-semibold">Mã nguồn: </dt>
                      <dd className="inline">
                        <code>{detail.id}</code>
                      </dd>
                    </div>
                  ) : null}
                  {detail.licenses?.length ? (
                    <div>
                      <dt className="inline font-semibold">Giấy phép: </dt>
                      <dd className="inline">{detail.licenses.join(", ")}</dd>
                    </div>
                  ) : null}
                  <div>
                    <dt className="inline font-semibold">Lớp biên tập: </dt>
                    <dd className="inline">{detail.overlay_version}</dd>
                  </div>
                </dl>
              </details>
            </section>
          </aside>
        </div>
      </div>
    </div>
  );
}
