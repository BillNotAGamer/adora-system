"use client";

import {
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  ArrowUp,
  BedDouble,
  Calendar,
  Car,
  Check,
  Clock,
  Coffee,
  Compass,
  MapPin,
  Moon,
  Plane,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Users,
  Wallet,
} from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import "@/components/journey/v2-journey.css";
import { useConcierge } from "@/components/concierge/concierge-provider";
import { AuthHandoffCard } from "@/components/journey/auth-handoff-card";
import {
  EditorialDestinationArt,
  SchematicRouteMap,
  type EditorialMotif,
  type SchematicPoint,
} from "@/components/journey/editorial-destination-art";
import { GovernedMediaFrame } from "@/components/journey/governed-media-frame";
import {
  createGovernedMediaLoader,
  resolveDestinationSlug,
  selectGovernedMediaForSlug,
  type WorkspaceGovernedMediaEntry,
} from "@/components/journey/workspace-governed-media";
import { TicketCosts, TicketStopNote } from "@/components/journey/ticket-costs";
import { PhotoCredit } from "@/components/media/photo-credit";
import {
  INTEREST_VI,
  ORIGIN_VI,
  PACE_VI,
  formatMinutes,
  formatVnd,
  isCatalogueChange,
  type ConciergeConversation,
} from "@/lib/concierge-v2";
import type { Customer } from "@/lib/customer-contract";
import { customerFetch, readCustomerSession, responseMessage } from "@/lib/customer-session";
import { clock } from "@/lib/smart-travel";
import { placeLabel, regionOf } from "@/lib/regions";
import { travelLegTime } from "@/lib/travel-presentation";
import { missingTickets, ticketHeadline } from "@/lib/visiting-info";

type WorkspaceTab = "overview" | "itinerary" | "transport" | "accommodation" | "budget";

interface EligibleAlternative {
  id: string;
  display_name: string;
  source_name: string;
  area: string;
  taxonomy: string;
  topics: string[];
  quality: string;
  estimated_visit_minutes: number;
  latitude: number;
  longitude: number;
  editorial_note: string | null;
  price_vi?: string;
  hours_vi?: string;
}

const TAB_ITEMS: Array<{ id: WorkspaceTab; label: string }> = [
  { id: "overview", label: "Tổng quan" },
  { id: "itinerary", label: "Lịch trình" },
  { id: "transport", label: "Di chuyển" },
  { id: "accommodation", label: "Lưu trú" },
  { id: "budget", label: "Ngân sách" },
];

const MODE_VI: Record<string, string> = {
  flight: "Máy bay mô phỏng",
  coach: "Xe khách mô phỏng",
  local: "Di chuyển nội vùng",
};

const COACH_CITY_HUB_VI: Record<string, string> = {
  "hub:sgn": "Điểm đón/trả nội đô TP. Hồ Chí Minh (mô phỏng)",
  "hub:han": "Điểm đón/trả nội đô Hà Nội (mô phỏng)",
  "hub:dad": "Điểm đón/trả nội đô Đà Nẵng (mô phỏng)",
  "hub:dli": "Điểm đón/trả trung tâm Đà Lạt (mô phỏng)",
};

// Approved Da Lat photography ONLY — never reused for other destinations
const DALAT_CHAPTER_IMAGES: Array<{ src: string; caption: string }> = [
  { src: "/images/home/dalat-pine-trail.webp", caption: "Ảnh tư liệu Đà Lạt · Rừng thông cao nguyên" },
  { src: "/images/home/highland-coffee-ritual.webp", caption: "Ảnh tư liệu Đà Lạt · Cà phê buổi sớm" },
  { src: "/images/discover/dalat-lake-dusk.webp", caption: "Ảnh tư liệu Đà Lạt · Hồ lúc chiều" },
  { src: "/images/discover/dalat-flower-greenhouse.webp", caption: "Ảnh tư liệu Đà Lạt · Vườn hoa" },
];

const WEEKDAYS_VI = ["Chủ Nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy"];

function formatUnambiguousViDate(isoDate?: string | null): string {
  if (!isoDate || !/^\d{4}-\d{2}-\d{2}$/.test(isoDate)) return "Chưa chọn ngày";
  const parts = isoDate.split("-").map(Number);
  const y = parts[0] ?? 2026;
  const m = parts[1] ?? 1;
  const d = parts[2] ?? 1;
  const dt = new Date(Date.UTC(y, m - 1, d, 12, 0, 0));
  const weekday = WEEKDAYS_VI[dt.getUTCDay()] ?? "";
  return `${weekday}, ${String(d).padStart(2, "0")}/${String(m).padStart(2, "0")}/${y}`;
}

function customerAreaLabel(area: string, dayNum: number, hasVisits: boolean): string {
  const known = placeLabel(area);
  if (known) return known;
  if (area === "unresolved" || !hasVisits) {
    return dayNum === 1 ? "Ngày đến" : "Ngày tự do";
  }
  return area;
}

function chapterSummaryVi(dayNum: number, area: string, visitCount: number): string {
  if (visitCount === 0) {
    return dayNum === 1
      ? "Bạn đến nơi khá muộn, nên ngày này để trống."
      : "Ngày tự do. Bạn có thể nhờ Trợ lý ADORA gợi ý thêm hoặc nghỉ ngơi.";
  }
  if (dayNum === 1) {
    return `Khởi đầu nhẹ nhàng tại ${customerAreaLabel(area, dayNum, true)} với ${visitCount} điểm và thời gian nghỉ giữa ngày.`;
  }
  return `${visitCount} điểm tại ${customerAreaLabel(area, dayNum, true)}, đã chừa thời gian di chuyển và nghỉ trưa.`;
}

function formatHubForMode(
  hubId: string,
  mode: string,
  hubLookup: Map<string, string>,
): string {
  if (mode === "coach") {
    return COACH_CITY_HUB_VI[hubId.toLowerCase()] ?? "Điểm đón/trả nội đô (mô phỏng)";
  }
  return hubLookup.get(hubId) ?? hubId;
}

export function JourneyWorkspaceSkeleton({ label }: Readonly<{ label?: string }>) {
  return (
    <div aria-busy="true" aria-label={label || "Đang mở Không gian hành trình"}>
      <section className="v2j-ws-hero">
        <div className="v2j-container v2j-ws-hero-inner">
          <div className="grid gap-3">
            <div className="h-4 w-56 animate-pulse bg-white/10" />
            <div className="h-14 w-64 animate-pulse bg-white/15 sm:h-16 sm:w-80" />
            <div className="h-5 w-full max-w-xl animate-pulse bg-white/10" />
            <div className="h-4 w-72 animate-pulse bg-white/10" />
          </div>
          <div className="flex flex-wrap gap-2.5 sm:flex-col sm:items-end">
            <div className="h-11 w-48 animate-pulse bg-[var(--v2j-gold)]/30" />
            <div className="h-11 w-48 animate-pulse bg-white/10" />
          </div>
        </div>
      </section>
      <div className="v2j-ws-tabs-bar border-b border-[var(--v2j-hairline)]">
        <div className="v2j-container flex h-14 items-center gap-6">
          <div className="h-4 w-24 animate-pulse bg-[#dfd8cb]" />
          <div className="h-4 w-28 animate-pulse bg-[#e6dfd3]" />
          <div className="h-4 w-24 animate-pulse bg-[#e6dfd3]" />
          <div className="h-4 w-24 animate-pulse bg-[#e6dfd3]" />
        </div>
      </div>
      <section className="v2j-container py-10">
        <div className="grid min-h-[38rem] gap-8 lg:grid-cols-[minmax(0,1.45fr)_minmax(19rem,0.75fr)]">
          <div className="grid content-start gap-6">
            <div className="h-64 animate-pulse bg-[#e6dfd3]" />
            <div className="h-56 animate-pulse bg-[#ece6db]" />
          </div>
          <div className="grid content-start gap-6">
            <div className="h-72 animate-pulse bg-[#182620]/90" />
            <div className="h-48 animate-pulse bg-[#ece6db]" />
          </div>
        </div>
      </section>
    </div>
  );
}

export function PersonalJourneyWorkspace({
  conversationId,
}: Readonly<{ conversationId: string }>) {
  const { openWithContext, syncVersion, notifyConversationUpdated } = useConcierge();

  const [conversation, setConversation] = useState<ConciergeConversation | null>(null);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [alternatives, setAlternatives] = useState<EligibleAlternative[]>([]);
  const [governedMediaEntry, setGovernedMediaEntry] =
    useState<WorkspaceGovernedMediaEntry | null>(null);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("overview");
  const [activeDayChapter, setActiveDayChapter] = useState<number>(1);
  const [showFrameControls, setShowFrameControls] = useState(false);
  const [editingStopId, setEditingStopId] = useState<string | null>(null);
  const [replacingStopId, setReplacingStopId] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [mutating, setMutating] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [staleConflict, setStaleConflict] = useState(false);
  const [toastMsg, setToastMsg] = useState("");

  const loadWorkspace = useCallback(async () => {
    try {
      // Settle who is signed in first, so the requests below already carry a fresh session.
      const session = await readCustomerSession();
      if (session.state !== "unavailable") {
        setCustomer(session.state === "member" ? session.user : null);
      }
      const [convResp, altResp] = await Promise.all([
        customerFetch(`/api/customer/concierge?action=get&id=${conversationId}`, { cache: "no-store" }),
        customerFetch(`/api/customer/concierge?action=alternatives&id=${conversationId}`, {
          cache: "no-store",
        }),
      ]);
      if (!convResp.ok) {
        setErrorMsg(
          convResp.status === 404
            ? "Không tìm thấy hành trình này. Bản nháp có thể đã hết hạn hoặc thuộc tài khoản khác."
            : "Chưa tải được Không gian hành trình. Vui lòng thử lại.",
        );
        setConversation(null);
        return;
      }
      const conv = (await convResp.json()) as ConciergeConversation;
      setConversation(conv);
      setStaleConflict(false);
      setErrorMsg("");
      try {
        window.sessionStorage.setItem("adora.v2.activeConversationId", conv.id);
      } catch {
        // ignore storage restrictions
      }
      if (altResp.ok) {
        const altData = (await altResp.json()) as { alternatives?: EligibleAlternative[] };
        setAlternatives(altData.alternatives ?? []);
      }
    } catch {
      setErrorMsg("Mất kết nối. Vui lòng kiểm tra mạng rồi thử lại.");
    } finally {
      setLoading(false);
    }
  }, [conversationId]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadWorkspace();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadWorkspace, syncVersion]);

  const mutateWorkspace = async (payload: Record<string, unknown>, successToast: string) => {
    if (!conversation || mutating) return;
    setMutating(true);
    setErrorMsg("");
    setStaleConflict(false);
    setToastMsg("");
    try {
      const resp = await customerFetch(`/api/customer/concierge?action=workspace&id=${conversation.id}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          expected_revision: conversation.revision,
          ...payload,
        }),
      }, customer?.id);
      if (resp.status === 409) {
        setStaleConflict(true);
        setErrorMsg(
          "Hành trình vừa được cập nhật ở nơi khác. Hãy tải bản mới nhất rồi chỉnh tiếp.",
        );
        return;
      }
      if (!resp.ok) {
        const errBody = (await resp.json().catch(() => ({}))) as { message?: string };
        setErrorMsg(errBody.message ?? "Chưa áp dụng được thay đổi này.");
        return;
      }
      const updated = (await resp.json()) as ConciergeConversation;
      setConversation(updated);
      setReplacingStopId(null);
      setEditingStopId(null);
      setToastMsg(successToast);
      notifyConversationUpdated();

      const altResp = await customerFetch(`/api/customer/concierge?action=alternatives&id=${updated.id}`, {
        cache: "no-store",
      });
      if (altResp.ok) {
        const altData = (await altResp.json()) as { alternatives?: EligibleAlternative[] };
        setAlternatives(altData.alternatives ?? []);
      }
    } catch {
      setErrorMsg("Mất kết nối khi lưu chỉnh sửa. Vui lòng thử lại.");
    } finally {
      setMutating(false);
    }
  };

  const updateToCurrentCatalogue = () =>
    mutateWorkspace({}, "Đã cập nhật lịch trình theo danh mục hiện tại. Bạn có thể lưu lại.");

  const schematicPoints: SchematicPoint[] = useMemo(() => {
    const days = conversation?.canvas.composition?.days ?? [];
    const pts: SchematicPoint[] = [];
    let order = 1;
    for (const d of days) {
      for (const v of d.visits) {
        pts.push({
          id: v.place.id,
          label: v.place.name,
          day: d.day,
          order: order++,
          latitude: v.place.latitude,
          longitude: v.place.longitude,
        });
      }
    }
    return pts;
  }, [conversation]);

  const hubLookup = useMemo(() => {
    const map = new Map<string, string>();
    for (const hub of conversation?.canvas.composition?.composition?.hubs ?? []) {
      map.set(hub.id, `${hub.name} (${hub.code})`);
    }
    return map;
  }, [conversation]);

  const activeClusterKey = conversation?.canvas.preferences.destination_cluster ?? null;
  const activeDestinationSlug = resolveDestinationSlug(activeClusterKey);
  const governedMedia = useMemo(
    () => selectGovernedMediaForSlug(governedMediaEntry, activeDestinationSlug),
    [governedMediaEntry, activeDestinationSlug],
  );

  useEffect(() => {
    if (!activeDestinationSlug) {
      return;
    }
    const loader = createGovernedMediaLoader((input, init) => fetch(input, init));
    return loader.loadForSlug(activeDestinationSlug, setGovernedMediaEntry);
  }, [activeDestinationSlug, syncVersion]);

  if (loading) {
    return <JourneyWorkspaceSkeleton />;
  }

  if (!conversation) {
    return (
      <div className="v2j-container py-16">
        <div className="v2j-journal-cover">
          <p className="v2j-eyebrow v2j-eyebrow--sage">Không gian hành trình</p>
          <h1 className="v2j-serif mt-3 text-4xl">Chưa mở được hành trình này.</h1>
          <p className="mt-3 text-sm leading-7 text-[var(--v2j-ink-muted)]">
            {errorMsg || "Hành trình có thể đã hết hạn hoặc thuộc tài khoản khác."}
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href="/journey" className="v2j-btn-primary v2j-btn-sm">
              Mở Không gian hành trình
            </Link>
            <Link href="/destinations" className="v2j-btn-secondary v2j-btn-sm">
              Khám phá điểm đến
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const { canvas } = conversation;
  const prefs = canvas.preferences;
  const comp = canvas.composition;
  const smartComp = comp?.composition ?? null;
  const tripSpan = canvas.trip_span ?? null;
  const cluster = prefs.destination_cluster;
  const destName = canvas.selected_destination?.name ?? prefs.destination_name ?? "Chưa chọn điểm đến";
  const heroPhoto =
    governedMedia?.heroImage || (cluster === "dalat" ? "/images/home/dalat-pine-trail.webp" : null);
  const heroBadge = governedMedia?.heroAttribution
    ? `Ảnh tư liệu ${destName} · ${governedMedia.heroAttribution}`
    : cluster === "dalat"
      ? "Ảnh tư liệu Đà Lạt · ADORA"
      : null;
  const region = regionOf(cluster);
  // Regions without a modeled route have sightseeing days only; nothing to compare or select.
  const sightseeingOnly = Boolean(smartComp) && canvas.transport_options.length === 0;
  const fullDay = { slow: 2, balanced: 3, active: 4 }[prefs.pace ?? "balanced"] ?? 3;
  const hasLightDay = Boolean(smartComp?.days.some((day) => day.visits.length < fullDay));
  const dayChoices = [1, 2, 3, 4, 5, 6, 7].filter(
    (d) => d === prefs.days || (d > 1 && d <= (region?.maxDays || 7)),
  );
  const motif: EditorialMotif = region?.mood ?? "highland";

  const stopCount = comp ? comp.days.reduce((acc, d) => acc + d.visits.length, 0) : 0;
  const travelers = prefs.travelers ?? 2;
  const childAges = prefs.child_ages ?? [];
  const tickets = smartComp?.tickets ?? null;
  const startIso = smartComp?.request.start_date ?? prefs.start_date ?? null;
  const startDateVi = tripSpan?.departure_date_vi ?? formatUnambiguousViDate(startIso);
  const transportPerPersonOneWay = canvas.selected_transport?.illustrative_fare_vnd ?? null;
  const transportRoundTripGroup =
    transportPerPersonOneWay !== null ? transportPerPersonOneWay * 2 * travelers : null;
  const localMobilityTotal = smartComp
    ? smartComp.local_legs.reduce((sum, leg) => sum + leg.illustrative_cost_vnd, 0)
    : null;
  const transportSubtotal = canvas.budget_estimate?.estimated_transport_subtotal_vnd ?? null;

  return (
    <div data-v2j-workspace-root data-v2j-revision={conversation.revision}>
      {/* Luxury Editorial Travel Journal Hero */}
      <section className="v2j-ws-hero">
        <div className="absolute inset-0">
          <GovernedMediaFrame
            src={heroPhoto}
            alt={destName}
            priority
            sizes="100vw"
            imgClassName="object-cover opacity-50"
            badge={heroPhoto ? heroBadge : null}
            testId="workspace-hero"
            fallback={
              <div className="h-full w-full opacity-85">
                <EditorialDestinationArt
                  title={destName}
                  regionLabel={region?.regionLabel ?? "Việt Nam"}
                  motif={motif}
                  hideTitle
                  caption="Ảnh minh họa, không phải ảnh chụp địa điểm"
                />
              </div>
            }
          />
          {heroPhoto ? (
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
            <p className="v2j-eyebrow">Không gian hành trình · ADORA</p>
            <h1
              className="v2j-serif mt-3 text-[clamp(2.5rem,5.8vw,4.6rem)] leading-[0.98] text-[#fbf8f2]"
              data-v2j-workspace-title
            >
              {destName}
            </h1>
            <p className="mt-3 max-w-2xl text-sm leading-7 text-[#e0d8c8] sm:text-base">
              {cluster
                ? region?.journeyLine
                : "Chọn điểm đến hoặc trò chuyện cùng Trợ lý ADORA để bắt đầu lịch trình."}
            </p>
            <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-[#cfc6b6]">
              <span className="inline-flex items-center gap-1.5" data-v2j-duration-label>
                <Calendar className="size-3.5 text-[var(--v2j-gold)]" aria-hidden="true" />
                {tripSpan?.duration_kind === "half_day" ||
                prefs.duration_kind === "half_day" ||
                conversation.canvas.commercial_selection?.duration_kind === "half_day"
                  ? "Nửa ngày (tối đa 4 giờ)"
                  : `${prefs.days ?? 3} ngày tại điểm đến`}{" "}
                · Khởi hành {startDateVi}
              </span>
              {tripSpan?.has_overnight_return && tripSpan.actual_return_date_vi ? (
                <span className="inline-flex items-center gap-1.5 text-[var(--v2j-gold-bright)]">
                  <Moon className="size-3.5" aria-hidden="true" />
                  Về lúc {tripSpan.actual_return_time_vi} ngày {tripSpan.actual_return_date_vi} (tổng{" "}
                  {tripSpan.total_calendar_days} ngày)
                </span>
              ) : null}
            </p>
          </div>

          <div className="flex flex-wrap gap-2.5 sm:flex-col sm:items-end">
            <button
              type="button"
              className="v2j-btn-gold"
              data-v2j-refine-with-ai
              onClick={(e) =>
                openWithContext(e.currentTarget, {
                  conversationId: conversation.id,
                })
              }
            >
              <Sparkles className="size-4" aria-hidden="true" />
              Chỉnh cùng Trợ lý ADORA
            </button>
            <button
              type="button"
              className="v2j-btn-ghost v2j-btn-sm"
              onClick={() => setActiveTab("itinerary")}
            >
              Xem lịch từng ngày
              <ArrowRight className="size-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      </section>

      {/* Calm Sticky Chapter Navigation */}
      <nav className="v2j-ws-tabs-bar" aria-label="Các phần của Không gian hành trình">
        <div className="v2j-container v2j-ws-tabs-inner">
          <div className="v2j-ws-tabs" role="tablist">
            {TAB_ITEMS.map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={activeTab === tab.id}
                className="v2j-ws-tab"
                data-v2j-tab={tab.id}
                onClick={() => setActiveTab(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>
          <span className="hidden text-xs text-[var(--v2j-ink-muted)] md:inline">
            {stopCount} điểm dừng · Từ {ORIGIN_VI[prefs.origin ?? "SGN"] ?? prefs.origin}
          </span>
        </div>
      </nav>

      {/* Main Content + Calm Action Sidebar */}
      <div className="v2j-container v2j-ws-body">
        <div className="grid gap-7">
          {toastMsg ? (
            <div className="v2j-alert v2j-alert--success" role="status" data-v2j-toast>
              {toastMsg}
            </div>
          ) : null}

          {errorMsg ? (
            <div className="v2j-alert v2j-alert--error" role="alert" data-v2j-error>
              <p className="m-0">{errorMsg}</p>
              {staleConflict ? (
                <button
                  type="button"
                  className="v2j-btn-secondary v2j-btn-sm mt-3"
                  data-v2j-reload-latest
                  onClick={() => void loadWorkspace()}
                >
                  <RefreshCw className="size-3.5" aria-hidden="true" />
                  Tải phiên bản mới nhất
                </button>
              ) : null}
              {isCatalogueChange(errorMsg) ? (
                <button
                  type="button"
                  className="v2j-btn-secondary v2j-btn-sm mt-3"
                  disabled={mutating}
                  data-v2j-update-catalogue
                  onClick={() => void updateToCurrentCatalogue()}
                >
                  <RefreshCw className="size-3.5" aria-hidden="true" />
                  Cập nhật lịch trình theo danh mục mới
                </button>
              ) : null}
            </div>
          ) : null}

          {canvas.planning_coverage_note ? (
            <div className="v2j-alert" role="note" data-v2j-coverage-note>
              {canvas.planning_coverage_note}
            </div>
          ) : null}

          {/* Explicit Overnight Return Semantics Banner (5B) */}
          {tripSpan?.has_overnight_return && tripSpan.return_semantics_note_vi ? (
            <div
              className={`v2j-alert ${tripSpan.strict_duration_conflict ? "v2j-alert--error" : ""}`}
              data-v2j-overnight-banner
            >
              <div className="flex items-start gap-2.5">
                <Moon className="mt-0.5 size-4 shrink-0 text-[var(--v2j-gold)]" aria-hidden="true" />
                <div>
                  <p className="m-0 font-semibold text-[var(--v2j-ink)]">
                    Lưu ý chặng về xuyên đêm · {tripSpan.planned_destination_days} ngày tại{" "}
                    {destName} / tổng {tripSpan.total_calendar_days} ngày theo lịch
                  </p>
                  <p className="mt-1 m-0 text-xs leading-6 text-[var(--v2j-ink-muted)]">
                    {tripSpan.return_semantics_note_vi}
                  </p>
                  <button
                    type="button"
                    className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-[var(--v2j-forest)] hover:underline"
                    onClick={() => setActiveTab("transport")}
                  >
                    Xem chuyến bay mô phỏng về trong ngày
                    <ArrowRight className="size-3" aria-hidden="true" />
                  </button>
                </div>
              </div>
            </div>
          ) : null}

          {/* TAB 1: EDITORIAL JOURNEY OVERVIEW */}
          {activeTab === "overview" ? (
            <div className="v2j-panel-enter grid gap-7" data-v2j-panel="overview">
              <article className="v2j-journal-cover">
                <p className="v2j-eyebrow v2j-eyebrow--sage">Tổng quan</p>
                <h2 className="v2j-serif mt-2 text-[clamp(1.85rem,3vw,2.6rem)] leading-[1.08]">
                  Chuyến đi {destName} của bạn
                </h2>

                {/* Concise Editorial Signature Strip (replaces 6-box SaaS metric grid!) */}
                <div className="v2j-signature-strip mt-5">
                  <span className="inline-flex items-center gap-1.5 font-medium">
                    <Calendar className="size-4 text-[var(--v2j-gold)]" aria-hidden="true" />
                    {tripSpan?.duration_kind === "half_day" ||
                    prefs.duration_kind === "half_day" ||
                    conversation.canvas.commercial_selection?.duration_kind === "half_day"
                      ? "Nửa ngày (tối đa 4 giờ)"
                      : `${prefs.days ?? 3} ngày tại điểm đến`}{" "}
                    · {startDateVi}
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <Users className="size-4 text-[var(--v2j-gold)]" aria-hidden="true" />
                    {travelers} người
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <Compass className="size-4 text-[var(--v2j-gold)]" aria-hidden="true" />
                    {PACE_VI[prefs.pace ?? "balanced"] ?? "Cân bằng"}
                  </span>
                  <span
                    className="inline-flex items-center gap-1.5"
                    data-v2j-overview-transport
                  >
                    <Plane className="size-4 text-[var(--v2j-gold)]" aria-hidden="true" />
                    {canvas.selected_transport
                      ? `${MODE_VI[canvas.selected_transport.mode] ?? canvas.selected_transport.mode}`
                      : sightseeingOnly
                        ? "Tự sắp xếp chặng đi và về"
                        : "Chưa chọn phương tiện"}
                  </span>
                </div>

                {/* Key Decisions Prose */}
                <div className="mt-6 grid gap-5 sm:grid-cols-2">
                  <div>
                    <p className="text-xs font-semibold tracking-[0.12em] uppercase text-[#466057]">
                      Điểm nhấn
                    </p>
                    <p className="mt-2 text-sm leading-7 text-[var(--v2j-ink-muted)]">
                      Hành trình có <strong className="text-[var(--v2j-ink)]">{stopCount} điểm dừng</strong>,{" "}
                      khởi hành từ{" "}
                      <strong className="text-[var(--v2j-ink)]">
                        {ORIGIN_VI[prefs.origin ?? "SGN"] ?? prefs.origin}
                      </strong>
                      {prefs.interests.length
                        ? `, tập trung vào ${prefs.interests
                            .map((i) => (INTEREST_VI[i] ?? i).toLowerCase())
                            .join(", ")}.`
                        : "."}
                    </p>
                  </div>

                  <div>
                    <p className="text-xs font-semibold tracking-[0.12em] uppercase text-[#466057]">
                      Chi phí dự tính
                    </p>
                    <p className="mt-2 text-sm leading-7 text-[var(--v2j-ink-muted)]">
                      {transportSubtotal !== null ? (
                        <>
                          Di chuyển mô phỏng khoảng{" "}
                          <strong className="text-[var(--v2j-ink)]">
                            {formatVnd(transportSubtotal)}
                          </strong>{" "}
                          cho {travelers} người. Lưu trú và ăn uống:{" "}
                          <strong className="text-[var(--v2j-ink)]">Chưa biết</strong>.
                        </>
                      ) : (
                        "Chọn phương tiện mô phỏng để xem chi phí di chuyển."
                      )}
                    </p>
                    <p
                      className="mt-1 text-sm leading-7 text-[var(--v2j-ink-muted)]"
                      data-v2j-overview-tickets
                    >
                      Vé tham quan:{" "}
                      <strong className="text-[var(--v2j-ink)]">
                        {tickets ? ticketHeadline(tickets) : "Chưa biết"}
                      </strong>
                      .{tickets && missingTickets(tickets) ? " Còn điểm chưa rõ giá vé." : ""}
                    </p>
                  </div>
                </div>

                {/* Day-by-Day Glimpse Strip */}
                {comp?.days.length ? (
                  <div className="mt-6 border-t border-[var(--v2j-hairline)] pt-5">
                    <p className="text-xs font-semibold tracking-[0.12em] uppercase text-[#466057]">
                      Nhịp từng ngày
                    </p>
                    <div className="mt-3 grid gap-2.5">
                      {comp.days.map((d) => {
                        const sched = smartComp?.days[d.day - 1];
                        const dateStr = sched?.date
                          ? formatUnambiguousViDate(sched.date)
                          : `Ngày ${d.day}`;
                        return (
                          <button
                            key={d.day}
                            type="button"
                            onClick={() => {
                              setActiveDayChapter(d.day);
                              setActiveTab("itinerary");
                            }}
                            className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[var(--v2j-hairline)] py-2.5 text-left transition-colors hover:bg-[var(--v2j-paper)]"
                          >
                            <span className="text-sm font-medium text-[var(--v2j-ink)]">
                              <strong className="v2j-serif mr-2 text-base text-[var(--v2j-gold)]">
                                0{d.day}
                              </strong>
                              {dateStr}
                            </span>
                            <span className="text-xs text-[var(--v2j-ink-muted)]">
                              {d.visits.length > 0
                                ? d.visits.map((v) => v.place.name).join(" · ")
                                : d.day === 1
                                  ? "Ngày đến"
                                  : "Ngày tự do"}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ) : null}

                <div className="mt-7 flex flex-wrap gap-3">
                  <button
                    type="button"
                    className="v2j-btn-primary"
                    onClick={() => setActiveTab("itinerary")}
                  >
                    Xem &amp; chỉnh lịch trình
                    <ArrowRight className="size-4" aria-hidden="true" />
                  </button>
                  {sightseeingOnly ? null : (
                    <button
                      type="button"
                      className="v2j-btn-secondary"
                      onClick={() => setActiveTab("transport")}
                    >
                      So sánh phương tiện
                    </button>
                  )}
                </div>
              </article>

              {/* Multi-stop Schematic Route Map (only when >= 2 verified stops) */}
              {schematicPoints.length >= 2 ? (
                <SchematicRouteMap
                  points={schematicPoints}
                  areaLabel={canvas.accommodation_area?.label ?? destName}
                />
              ) : null}

              {/* Quiet Unresolved Planning Notes */}
              {canvas.unresolved_decisions.length ? (
                <div className="v2j-alert">
                  <p className="m-0 text-xs font-semibold tracking-[0.1em] uppercase text-[#6e5222]">
                    Điểm cần bạn cân nhắc thêm
                  </p>
                  <ul className="mt-2 grid gap-1 text-xs leading-6 text-[var(--v2j-ink-muted)]">
                    {canvas.unresolved_decisions.map((item) => (
                      <li key={item}>• {item}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}

          {/* TAB 2: INTERACTIVE DAY-BY-DAY TRAVEL JOURNAL */}
          {activeTab === "itinerary" ? (
            <div className="v2j-panel-enter grid gap-6" data-v2j-panel="itinerary">
              {/* Chapter Navigation + Collapsible Trip-Frame Atelier Drawer */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="v2j-chapter-nav" role="navigation" aria-label="Chọn ngày">
                  {(comp?.days ?? []).map((d) => (
                    <button
                      key={d.day}
                      type="button"
                      className="v2j-chapter-chip"
                      data-active={activeDayChapter === d.day}
                      onClick={() => {
                        setActiveDayChapter(d.day);
                        document
                          .getElementById(`v2j-day-chapter-${d.day}`)
                          ?.scrollIntoView({ behavior: "smooth", block: "start" });
                      }}
                    >
                      Ngày {String(d.day).padStart(2, "0")}
                    </button>
                  ))}
                </div>

                <button
                  type="button"
                  className="v2j-btn-secondary v2j-btn-sm"
                  aria-expanded={showFrameControls}
                  data-v2j-frame-toggle
                  onClick={() => setShowFrameControls((v) => !v)}
                >
                  <SlidersHorizontal className="size-3.5" aria-hidden="true" />
                  Chỉnh ngày & số người
                </button>
              </div>

              {/* Progressive-Disclosure Trip Frame Bar (Unambiguous Vietnamese Date Picker!) */}
              <section
                className={`border border-[var(--v2j-hairline)] bg-[var(--v2j-ivory)] p-5 ${
                  showFrameControls ? "block" : "hidden"
                }`}
                data-v2j-frame-controls
              >
                <p className="text-xs font-semibold tracking-[0.12em] uppercase text-[#466057]">
                  Chỉnh chuyến đi
                </p>
                <div className="mt-3.5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  <label className="grid min-w-0 content-start gap-1 text-xs font-medium text-[var(--v2j-ink-muted)]">
                    Số ngày tại điểm đến
                    <select
                      value={prefs.days ?? 3}
                      disabled={mutating}
                      onChange={(e) =>
                        void mutateWorkspace(
                          { days: Number(e.target.value) },
                          `Đã cập nhật hành trình sang ${e.target.value} ngày tại điểm đến.`,
                        )
                      }
                      className="min-h-10 w-full min-w-0 border border-[var(--v2j-hairline)] bg-white px-2.5 text-sm text-[var(--v2j-ink)]"
                      data-v2j-days-select
                    >
                      {dayChoices.map((d) => (
                        <option key={d} value={d}>
                          {d} ngày
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="grid min-w-0 content-start gap-1 text-xs font-medium text-[var(--v2j-ink-muted)]">
                    Nhịp tham quan
                    <select
                      value={prefs.pace ?? "balanced"}
                      disabled={mutating}
                      onChange={(e) =>
                        void mutateWorkspace(
                          { pace: e.target.value },
                          "Đã điều chỉnh nhịp tham quan và tính lại khung giờ.",
                        )
                      }
                      className="min-h-10 w-full min-w-0 border border-[var(--v2j-hairline)] bg-white px-2.5 text-sm text-[var(--v2j-ink)]"
                      data-v2j-pace-select
                    >
                      <option value="slow">Chậm · tối đa 2 điểm/ngày</option>
                      <option value="balanced">Cân bằng · tối đa 3 điểm/ngày</option>
                      <option value="active">Năng động · nhiều điểm hơn</option>
                    </select>
                  </label>

                  <label className="grid min-w-0 content-start gap-1 text-xs font-medium text-[var(--v2j-ink-muted)]">
                    Số người
                    <select
                      value={travelers}
                      disabled={mutating}
                      onChange={(e) =>
                        void mutateWorkspace(
                          { travelers: Number(e.target.value) },
                          `Đã cập nhật nhóm ${e.target.value} người và tính lại di chuyển.`,
                        )
                      }
                      className="min-h-10 w-full min-w-0 border border-[var(--v2j-hairline)] bg-white px-2.5 text-sm text-[var(--v2j-ink)]"
                      data-v2j-travelers-select
                    >
                      {Array.from({ length: 12 }, (_, i) => i + 1).map((n) => (
                        <option key={n} value={n}>
                          {n} người
                        </option>
                      ))}
                    </select>
                  </label>

                  <div
                    className="grid min-w-0 content-start gap-1 text-xs font-medium text-[var(--v2j-ink-muted)]"
                    data-v2j-children
                  >
                    <label htmlFor="v2j-add-child">Trẻ em trong nhóm (để tính giá vé)</label>
                    <select
                      id="v2j-add-child"
                      value=""
                      disabled={mutating || childAges.length >= travelers - 1}
                      onChange={(e) => {
                        const age = Number(e.target.value);
                        void mutateWorkspace(
                          { child_ages: [...childAges, age].sort((a, b) => a - b) },
                          `Đã thêm trẻ ${age ? `${age} tuổi` : "dưới 1 tuổi"} và tính lại giá vé.`,
                        );
                      }}
                      className="min-h-10 w-full min-w-0 border border-[var(--v2j-hairline)] bg-white px-2.5 text-sm text-[var(--v2j-ink)]"
                      data-v2j-child-add
                    >
                      <option value="" disabled>
                        {childAges.length >= travelers - 1
                          ? "Nhóm cần ít nhất 1 người lớn"
                          : "Thêm trẻ, chọn tuổi"}
                      </option>
                      {Array.from({ length: 18 }, (_, age) => (
                        <option key={age} value={age}>
                          {age ? `${age} tuổi` : "Dưới 1 tuổi"}
                        </option>
                      ))}
                    </select>
                    {childAges.length ? (
                      <div className="flex flex-wrap gap-1.5">
                        {childAges.map((age, index) => (
                          <button
                            key={`${age}-${index}`}
                            type="button"
                            disabled={mutating}
                            className="min-h-8 border border-[var(--v2j-hairline)] bg-white px-2 text-xs text-[var(--v2j-ink)]"
                            aria-label={`Bỏ trẻ ${age} tuổi khỏi nhóm`}
                            data-v2j-child-remove={age}
                            onClick={() =>
                              void mutateWorkspace(
                                { child_ages: childAges.filter((_, i) => i !== index) },
                                "Đã cập nhật nhóm và tính lại giá vé.",
                              )
                            }
                          >
                            {age ? `${age} tuổi` : "Dưới 1 tuổi"} ×
                          </button>
                        ))}
                      </div>
                    ) : null}
                  </div>

                  {/* Unambiguous Vietnamese Date Selector (5A) */}
                  <div className="grid min-w-0 content-start gap-1 text-xs font-medium text-[var(--v2j-ink-muted)]">
                    <span>Ngày khởi hành (Ngày/Tháng/Năm)</span>
                    <label className="v2j-vi-date-control" data-v2j-vi-date-display>
                      <span className="truncate font-medium text-[var(--v2j-ink)]">
                        {formatUnambiguousViDate(startIso)}
                      </span>
                      <Calendar className="size-4 shrink-0 text-[var(--v2j-gold)]" aria-hidden="true" />
                      <input
                        type="date"
                        value={startIso ?? ""}
                        disabled={mutating}
                        aria-label="Chọn ngày khởi hành"
                        onChange={(e) => {
                          if (e.target.value) {
                            void mutateWorkspace(
                              { start_date: e.target.value },
                              `Đã đổi ngày khởi hành sang ${formatUnambiguousViDate(e.target.value)}.`,
                            );
                          }
                        }}
                        className="v2j-vi-date-native"
                        data-v2j-date-input
                      />
                    </label>
                  </div>
                </div>
              </section>

              {/* Distinctive Day Chapters */}
              {comp && comp.days.length > 0 ? (
                <div className="v2j-timeline" data-v2j-timeline>
                  {comp.days.map((day, dIdx) => {
                    const schedDay = smartComp?.days[dIdx];
                    const dayLegs = (smartComp?.local_legs ?? []).filter(
                      (l) => l.day === day.day,
                    );
                    const dayAreaLabel = customerAreaLabel(
                      day.area,
                      day.day,
                      day.visits.length > 0,
                    );
                    const chapterPhoto =
                      cluster === "dalat"
                        ? DALAT_CHAPTER_IMAGES[dIdx % DALAT_CHAPTER_IMAGES.length]
                        : null;

                    return (
                      <section
                        key={day.day}
                        id={`v2j-day-chapter-${day.day}`}
                        className="v2j-journal-chapter"
                        data-v2j-day={day.day}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-4">
                          <div className="max-w-2xl">
                            <p className="v2j-eyebrow v2j-eyebrow--sage">
                              Ngày {String(day.day).padStart(2, "0")}
                              {schedDay?.date ? ` · ${formatUnambiguousViDate(schedDay.date)}` : ""}
                            </p>
                            <h3 className="v2j-serif mt-1.5 text-[clamp(1.6rem,2.6vw,2.2rem)] leading-snug text-[var(--v2j-ink)]">
                              {dayAreaLabel}
                            </h3>
                            <p className="mt-1.5 text-sm leading-6 text-[var(--v2j-ink-muted)]">
                              {chapterSummaryVi(day.day, day.area, day.visits.length)}
                            </p>
                          </div>

                          {schedDay ? (
                            <span className="inline-flex items-center gap-1.5 text-xs text-[var(--v2j-ink-muted)]">
                              <Clock className="size-3.5 text-[var(--v2j-gold)]" aria-hidden="true" />
                              Khung tham quan {clock(schedDay.free_from_minute)} –{" "}
                              {clock(schedDay.free_until_minute)}
                            </span>
                          ) : null}
                        </div>

                        {/* Verified Da Lat Atmospheric Chapter Plate (ONLY for Da Lat!) */}
                        {chapterPhoto && day.visits.length > 0 ? (
                          <figure className="relative mt-4 h-36 w-full overflow-hidden bg-[#101d18] sm:h-44">
                            <Image
                              src={chapterPhoto.src}
                              alt={chapterPhoto.caption}
                              fill
                              sizes="(max-width: 768px) 100vw, 720px"
                              className="object-cover opacity-85"
                            />
                            <figcaption
                              className="pointer-events-none absolute right-2.5 bottom-2.5 px-2 py-0.5 text-[10px] tracking-[0.1em] uppercase"
                              style={{
                                background: "rgba(9, 17, 14, 0.72)",
                                color: "#e6decb",
                              }}
                            >
                              {chapterPhoto.caption}
                            </figcaption>
                          </figure>
                        ) : null}

                        {day.visits.length > 0 ? (
                          <div className="v2j-stops-rail mt-5">
                            {day.visits.map((visit, vIdx) => {
                              const timed = schedDay?.visits[vIdx];
                              const stopId = visit.place.id;
                              const isEditing = editingStopId === stopId;
                              const isReplacing = replacingStopId === stopId;
                              const transferLeg = dayLegs[vIdx];
                              const ticket = tickets?.stops.find((s) => s.reference_id === stopId);

                              return (
                                <div key={`${day.day}-${stopId}`} className="grid gap-2.5">
                                  {vIdx === 1 && schedDay && schedDay.rest_minutes > 0 ? (
                                    <div className="v2j-interlude-band">
                                      <Coffee
                                        className="size-4 shrink-0 text-[var(--v2j-gold)]"
                                        aria-hidden="true"
                                      />
                                      <span>
                                        Có khoảng {schedDay.rest_minutes} phút nghỉ giữa các điểm · ăn uống tự túc.
                                      </span>
                                    </div>
                                  ) : null}

                                  <article className="v2j-moment-card" data-v2j-stop={stopId}>
                                    <div className="flex items-start justify-between gap-3">
                                      <div className="min-w-0 flex-1">
                                        <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--v2j-ink-muted)]">
                                          <span className="font-semibold text-[#87652c]">
                                            {timed
                                              ? `${clock(timed.start_minute)} – ${clock(timed.end_minute)}`
                                              : `Điểm ${vIdx + 1}`}
                                          </span>
                                          <span>·</span>
                                          <span>~{visit.estimated_visit_minutes} phút</span>
                                        </div>

                                        <h4 className="v2j-serif mt-1 text-2xl text-[var(--v2j-ink)]">
                                          {visit.place.name}
                                        </h4>
                                        {ticket ? (
                                          <TicketStopNote stop={ticket} />
                                        ) : (
                                          <p className="mt-1 text-xs leading-5 text-[var(--v2j-ink-muted)]">
                                            Hãy kiểm tra giờ mở cửa, giá vé và lối vào trước khi đi.
                                          </p>
                                        )}
                                        {governedMedia?.activityMediaById[stopId] ? (
                                          <>
                                          <div className="relative mt-2.5 h-20 w-32 overflow-hidden bg-[#131f1a]">
                                            <GovernedMediaFrame
                                              src={
                                                governedMedia.activityMediaById[stopId]!
                                                  .thumbnail_url
                                              }
                                              alt={
                                                governedMedia.activityMediaById[stopId]!.alt_text ||
                                                visit.place.name
                                              }
                                              sizes="128px"
                                              testId={`workspace-stop-${stopId}`}
                                              fallback={<div className="h-full w-full bg-[#1a2822]" />}
                                            />
                                          </div>
                                          <PhotoCredit
                                            text={governedMedia.activityMediaById[stopId]!.attribution_text}
                                            sourceUrl={governedMedia.activityMediaById[stopId]!.source_url}
                                            licenseUrl={governedMedia.activityMediaById[stopId]!.license_url}
                                          />
                                          </>
                                        ) : null}
                                      </div>

                                      {/* Contextual Edit Trigger (reveals reorder / replace / remove cleanly on demand) */}
                                      <button
                                        type="button"
                                        className="inline-flex shrink-0 min-h-8 items-center gap-1.5 border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] px-3 text-xs font-semibold text-[var(--v2j-forest)] hover:border-[var(--v2j-forest)]"
                                        aria-expanded={isEditing || isReplacing}
                                        data-v2j-edit-stop-toggle={stopId}
                                        onClick={() => {
                                          if (isEditing || isReplacing) {
                                            setEditingStopId(null);
                                            setReplacingStopId(null);
                                          } else {
                                            setEditingStopId(stopId);
                                            setReplacingStopId(null);
                                          }
                                        }}
                                      >
                                        <SlidersHorizontal className="size-3" aria-hidden="true" />
                                        {isEditing || isReplacing ? "Đóng" : "Tùy chỉnh"}
                                      </button>
                                    </div>

                                    {/* Contextual Controls Strip */}
                                    {isEditing || isReplacing ? (
                                      <div
                                        className="mt-3.5 flex flex-wrap items-center gap-2 border-t border-[var(--v2j-hairline)] pt-3"
                                        data-v2j-stop-actions={stopId}
                                      >
                                        {day.visits.length >= 2 && vIdx > 0 ? (
                                          <button
                                            type="button"
                                            className="v2j-btn-secondary v2j-btn-sm"
                                            disabled={mutating}
                                            data-v2j-move-up={stopId}
                                            onClick={() => {
                                              const ids = day.visits.map((v) => v.place.id);
                                              const prev = ids[vIdx - 1];
                                              const curr = ids[vIdx];
                                              if (!prev || !curr) return;
                                              ids[vIdx - 1] = curr;
                                              ids[vIdx] = prev;
                                              void mutateWorkspace(
                                                {
                                                  reorder_day: {
                                                    day: day.day,
                                                    ordered_place_ids: ids,
                                                  },
                                                },
                                                `Đã sắp xếp lại thứ tự điểm trong Ngày ${day.day}.`,
                                              );
                                            }}
                                          >
                                            <ArrowUp className="size-3.5" aria-hidden="true" />
                                            Lên trước
                                          </button>
                                        ) : null}

                                        {day.visits.length >= 2 &&
                                        vIdx < day.visits.length - 1 ? (
                                          <button
                                            type="button"
                                            className="v2j-btn-secondary v2j-btn-sm"
                                            disabled={mutating}
                                            data-v2j-move-down={stopId}
                                            onClick={() => {
                                              const ids = day.visits.map((v) => v.place.id);
                                              const curr = ids[vIdx];
                                              const next = ids[vIdx + 1];
                                              if (!curr || !next) return;
                                              ids[vIdx] = next;
                                              ids[vIdx + 1] = curr;
                                              void mutateWorkspace(
                                                {
                                                  reorder_day: {
                                                    day: day.day,
                                                    ordered_place_ids: ids,
                                                  },
                                                },
                                                `Đã sắp xếp lại thứ tự điểm trong Ngày ${day.day}.`,
                                              );
                                            }}
                                          >
                                            <ArrowDown className="size-3.5" aria-hidden="true" />
                                            Xuống sau
                                          </button>
                                        ) : null}

                                        <button
                                          type="button"
                                          className="v2j-btn-secondary v2j-btn-sm"
                                          disabled={mutating || alternatives.length === 0}
                                          data-v2j-replace-toggle={stopId}
                                          onClick={() =>
                                            setReplacingStopId(isReplacing ? null : stopId)
                                          }
                                        >
                                          <RefreshCw className="size-3.5" aria-hidden="true" />
                                          Đổi điểm khác
                                        </button>

                                        <button
                                          type="button"
                                          className="v2j-btn-secondary v2j-btn-sm"
                                          disabled={mutating}
                                          data-v2j-remove-stop={stopId}
                                          onClick={() =>
                                            void mutateWorkspace(
                                              { remove_activity_id: stopId },
                                              `Đã bỏ "${visit.place.name}" và xếp lại khung giờ.`,
                                            )
                                          }
                                        >
                                          <Trash2 className="size-3.5" aria-hidden="true" />
                                          Bỏ điểm này
                                        </button>
                                      </div>
                                    ) : null}

                                    {/* Grounded Replacement Picker */}
                                    {isReplacing ? (
                                      <div
                                        className="mt-3.5 border border-[var(--v2j-gold)] bg-[#fdfaf3] p-4"
                                        data-v2j-replace-picker={stopId}
                                      >
                                        <p className="text-xs font-semibold text-[#755723]">
                                          Chọn điểm thay thế trong cùng khu vực:
                                        </p>
                                        <div className="mt-2.5 grid gap-2 sm:grid-cols-2">
                                          {alternatives.slice(0, 6).map((alt) => (
                                            <button
                                              key={alt.id}
                                              type="button"
                                              disabled={mutating}
                                              className="flex items-center justify-between gap-2 border border-[var(--v2j-hairline)] bg-white px-3 py-2 text-left text-xs hover:border-[var(--v2j-forest)]"
                                              data-v2j-replace-choice={alt.id}
                                              onClick={() =>
                                                void mutateWorkspace(
                                                  {
                                                    replace_activity: {
                                                      old_id: stopId,
                                                      new_id: alt.id,
                                                    },
                                                  },
                                                  `Đã thay "${visit.place.name}" bằng "${alt.display_name}".`,
                                                )
                                              }
                                            >
                                              <span>
                                                <strong className="block text-[var(--v2j-ink)]">
                                                  {alt.display_name}
                                                </strong>
                                                <span className="text-[var(--v2j-ink-muted)]">
                                                  ~{alt.estimated_visit_minutes} phút
                                                  {alt.price_vi ? ` · Vé: ${alt.price_vi}` : ""}
                                                  {alt.hours_vi ? ` · Giờ: ${alt.hours_vi}` : ""}
                                                </span>
                                              </span>
                                              <Check
                                                className="size-3.5 shrink-0 text-[var(--v2j-gold)]"
                                                aria-hidden="true"
                                              />
                                            </button>
                                          ))}
                                        </div>
                                      </div>
                                    ) : null}
                                  </article>

                                  {transferLeg ? (
                                    <div>
                                      <span className="v2j-transfer-pill">
                                        <Car className="size-3.5" aria-hidden="true" />
                                        Di chuyển ~{transferLeg.estimated_minutes} phút ·{" "}
                                        {formatVnd(transferLeg.illustrative_cost_vnd)} (ước tính)
                                      </span>
                                    </div>
                                  ) : null}
                                </div>
                              );
                            })}
                          </div>
                        ) : (
                          <div className="v2j-interlude-band mt-4">
                            <Clock className="size-4 shrink-0 text-[var(--v2j-gold)]" aria-hidden="true" />
                            <span>
                              {day.day === 1
                                ? "Ngày đến — bạn còn di chuyển nên chưa xếp điểm tham quan."
                                : "Ngày này còn trống. Bấm “Chỉnh cùng Trợ lý ADORA” để thêm điểm."}
                            </span>
                          </div>
                        )}
                      </section>
                    );
                  })}
                </div>
              ) : (
                <div className="v2j-alert">
                  Chưa có lịch trình. Hãy bấm <strong>Chỉnh cùng Trợ lý ADORA</strong> để bắt đầu.
                </div>
              )}
            </div>
          ) : null}

          {/* TAB 3: TRANSPORTATION EXPERIENCE (Modeled City Hubs for Coach + Overnight Clarity!) */}
          {activeTab === "transport" ? (
            <div className="v2j-panel-enter grid gap-6" data-v2j-panel="transport">
              <section className="v2j-journal-cover">
                <p className="v2j-eyebrow v2j-eyebrow--sage">
                  Di chuyển · Mô phỏng
                </p>
                <h2 className="v2j-serif mt-2 text-3xl">Chọn cách đi phù hợp</h2>
                <p className="mt-2 text-sm leading-7 text-[var(--v2j-ink-muted)]">
                  Đổi phương tiện sẽ tính lại giờ đến, khung giờ mỗi ngày và chặng về, kể cả khi
                  phải đi qua đêm.
                </p>

                <div className="mt-5 grid gap-3 sm:grid-cols-2">
                  <label className="grid gap-1 text-xs font-medium text-[var(--v2j-ink-muted)]">
                    Thành phố khởi hành
                    <select
                      value={prefs.origin ?? "SGN"}
                      disabled={mutating}
                      onChange={(e) =>
                        void mutateWorkspace(
                          { origin: e.target.value },
                          `Đã đổi điểm xuất phát sang ${ORIGIN_VI[e.target.value] ?? e.target.value}.`,
                        )
                      }
                      className="min-h-10 border border-[var(--v2j-hairline)] bg-white px-2.5 text-sm"
                      data-v2j-origin-select
                    >
                      <option value="SGN">TP. Hồ Chí Minh</option>
                      <option value="HAN">Hà Nội</option>
                      <option value="DAD">Đà Nẵng</option>
                    </select>
                  </label>

                  <label className="grid gap-1 text-xs font-medium text-[var(--v2j-ink-muted)]">
                    Di chuyển tại điểm đến
                    <select
                      value={prefs.mobility}
                      disabled={mutating}
                      onChange={(e) =>
                        void mutateWorkspace(
                          { mobility: e.target.value },
                          "Đã cập nhật phương tiện nội vùng và ước tính di chuyển.",
                        )
                      }
                      className="min-h-10 border border-[var(--v2j-hairline)] bg-white px-2.5 text-sm"
                      data-v2j-mobility-select
                    >
                      <option value="car">Xe 4 chỗ riêng (mô phỏng)</option>
                      <option value="minibus">Xe 8 chỗ (mô phỏng)</option>
                    </select>
                  </label>
                </div>

                {/* Selected Leg Detail with Modeled City Hubs for Coach (5C) */}
                {smartComp?.inbound && smartComp?.outbound ? (
                  <div
                    className="mt-5 grid gap-3 border-y border-[var(--v2j-hairline)] py-4 sm:grid-cols-2"
                    data-v2j-selected-legs
                  >
                    <div>
                      <p className="text-xs font-semibold tracking-[0.1em] uppercase text-[#466057]">
                        Lượt đi ({MODE_VI[smartComp.inbound.mode] ?? smartComp.inbound.mode})
                      </p>
                      <p className="mt-1 text-sm font-medium text-[var(--v2j-ink)]">
                        {tripSpan?.inbound_origin_label ??
                          formatHubForMode(
                            smartComp.inbound.origin_hub,
                            smartComp.inbound.mode,
                            hubLookup,
                          )}{" "}
                        →{" "}
                        {tripSpan?.inbound_destination_label ??
                          formatHubForMode(
                            smartComp.inbound.destination_hub,
                            smartComp.inbound.mode,
                            hubLookup,
                          )}
                      </p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        {travelLegTime(smartComp.inbound.departure)} →{" "}
                        {travelLegTime(smartComp.inbound.arrival)}
                      </p>
                    </div>
                    <div>
                      <p className="text-xs font-semibold tracking-[0.1em] uppercase text-[#466057]">
                        Lượt về ({MODE_VI[smartComp.outbound.mode] ?? smartComp.outbound.mode})
                      </p>
                      <p className="mt-1 text-sm font-medium text-[var(--v2j-ink)]">
                        {tripSpan?.outbound_origin_label ??
                          formatHubForMode(
                            smartComp.outbound.origin_hub,
                            smartComp.outbound.mode,
                            hubLookup,
                          )}{" "}
                        →{" "}
                        {tripSpan?.outbound_destination_label ??
                          formatHubForMode(
                            smartComp.outbound.destination_hub,
                            smartComp.outbound.mode,
                            hubLookup,
                          )}
                      </p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        {travelLegTime(smartComp.outbound.departure)} →{" "}
                        {travelLegTime(smartComp.outbound.arrival)}
                      </p>
                    </div>
                  </div>
                ) : null}

                {/* Comparison Options */}
                <div className="v2j-transport-grid mt-5">
                  {canvas.transport_options.map((opt) => {
                    const isSelected = canvas.selected_transport?.id === opt.id;
                    const originText = formatHubForMode(opt.origin_hub, opt.mode, hubLookup);
                    const destText = formatHubForMode(opt.destination_hub, opt.mode, hubLookup);

                    return (
                      <div
                        key={opt.id}
                        className="v2j-transport-option"
                        data-selected={isSelected}
                        data-v2j-transport-option={opt.mode}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-4">
                          <div className="flex items-start gap-3.5">
                            {governedMedia?.transportMediaByMode[opt.mode] ? (
                              <div className="relative h-14 w-24 shrink-0 overflow-hidden bg-[#131f1a]">
                                <GovernedMediaFrame
                                  src={
                                    governedMedia.transportMediaByMode[opt.mode]!.thumbnail_url
                                  }
                                  alt={
                                    governedMedia.transportMediaByMode[opt.mode]!.alt_text ||
                                    `Ảnh minh họa ${opt.carrier}`
                                  }
                                  sizes="96px"
                                  testId={`workspace-transport-${opt.mode}`}
                                  fallback={
                                    <div className="flex h-full w-full items-center justify-center text-[10px] text-[#cfc6b6]">
                                      Minh họa
                                    </div>
                                  }
                                />
                              </div>
                            ) : null}
                            <div>
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-base font-semibold text-[var(--v2j-ink)]">
                                  {MODE_VI[opt.mode] ?? opt.mode} · {opt.carrier}
                                </span>
                                {isSelected ? (
                                  <span className="v2j-pill v2j-pill--pilot">Đang áp dụng</span>
                                ) : null}
                              </div>
                              <p className="mt-1 text-xs text-[var(--v2j-ink-muted)]">
                                {originText} → {destText}
                              </p>
                              <p className="mt-1 text-xs text-[var(--v2j-ink-muted)]">
                                Tổng thời gian ước tính:{" "}
                                <strong>{formatMinutes(opt.estimated_door_to_door_minutes)}</strong> ·
                                Chặng chính: {formatMinutes(opt.estimated_minutes)}
                              </p>
                              {governedMedia?.transportMediaByMode[opt.mode] ? (
                                <p className="mt-0.5 text-[11px] text-[var(--v2j-ink-muted)]">
                                  Ảnh minh họa phương tiện mô phỏng
                                </p>
                              ) : null}
                            </div>
                          </div>

                          <div className="text-right">
                            <p className="text-lg font-bold text-[var(--v2j-ink)]">
                              {formatVnd(opt.illustrative_fare_vnd)}
                            </p>
                            <p className="text-[11px] text-[var(--v2j-ink-muted)]">
                              / người / chiều (mô phỏng)
                            </p>
                            {!isSelected ? (
                              <button
                                type="button"
                                className="v2j-btn-primary v2j-btn-sm mt-2.5"
                                disabled={mutating}
                                data-v2j-select-transport={opt.mode}
                                onClick={() =>
                                  void mutateWorkspace(
                                    {
                                      transport_id: opt.id,
                                      preferred_transport_mode: opt.mode,
                                      avoid_flight: opt.mode === "coach",
                                    },
                                    `Đã chuyển phương tiện sang ${MODE_VI[opt.mode] ?? opt.mode} và cập nhật khung giờ.`,
                                  )
                                }
                              >
                                Chọn phương án này
                              </button>
                            ) : null}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>

                {/* Local Transfer Illustrative Media (mode:local) */}
                {governedMedia?.transportMediaByMode.local ? (
                  <div
                    className="mt-5 flex flex-wrap items-center gap-3.5 border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] p-3.5"
                    data-v2j-local-transfer-media
                  >
                    <div className="relative h-14 w-24 shrink-0 overflow-hidden bg-[#131f1a]">
                      <GovernedMediaFrame
                        src={governedMedia.transportMediaByMode.local.thumbnail_url}
                        alt={
                          governedMedia.transportMediaByMode.local.alt_text ||
                          "Ảnh minh họa di chuyển nội vùng"
                        }
                        sizes="96px"
                        testId="workspace-transport-local"
                        fallback={
                          <div className="flex h-full w-full items-center justify-center text-[10px] text-[#cfc6b6]">
                            Minh họa
                          </div>
                        }
                      />
                    </div>
                    <div>
                      <p className="text-sm font-semibold text-[var(--v2j-ink)]">
                        Di chuyển nội vùng mô phỏng ·{" "}
                        {prefs.mobility === "minibus" ? "Xe 8 chỗ" : "Xe 4 chỗ riêng"}
                      </p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        {governedMedia.transportMediaByMode.local.illustrative_notice ??
                          "Ảnh minh họa di chuyển nội vùng mô phỏng"}
                      </p>
                    </div>
                  </div>
                ) : null}

                <p className="mt-5 text-xs leading-6 text-[var(--v2j-ink-muted)]">
                  Điểm đón, giờ chạy và giá đều là mô phỏng, không phải vé hay xác nhận của hãng.
                </p>
              </section>
            </div>
          ) : null}

          {/* TAB 4: ACCOMMODATION GUIDANCE */}
          {activeTab === "accommodation" ? (
            <div className="v2j-panel-enter grid gap-6" data-v2j-panel="accommodation">
              <section className="v2j-journal-cover">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="v2j-eyebrow v2j-eyebrow--sage">Khu vực lưu trú</p>
                    <h2 className="v2j-serif mt-2 text-3xl">Nên ở khu vực nào?</h2>
                  </div>
                  <span className="v2j-pill v2j-pill--discovery">
                    Theo khu vực · Chưa gồm khách sạn
                  </span>
                </div>

                {canvas.accommodation_area ? (
                  <div className="mt-5 border-l-2 border-[var(--v2j-gold)] bg-[var(--v2j-paper)] p-5">
                    <div className="flex items-center gap-2 text-xs font-semibold tracking-[0.1em] uppercase text-[#775924]">
                      <BedDouble className="size-4" aria-hidden="true" />
                      Gợi ý cho lịch trình này
                    </div>
                    <p className="v2j-serif mt-2 text-2xl text-[var(--v2j-ink)]">
                      {canvas.accommodation_area.label}
                    </p>
                    <p className="mt-2 text-sm leading-6 text-[var(--v2j-ink-muted)]">
                      Khu vực này gần các điểm tham quan trong{" "}
                      <strong>{prefs.days ?? 3} ngày</strong> của bạn, thuận tiện khi đi bằng{" "}
                      <strong>
                        {prefs.mobility === "minibus" ? "Xe 8 chỗ" : "Xe 4 chỗ riêng"}
                      </strong>
                      .
                    </p>
                  </div>
                ) : null}

                {region?.stay.length ? (
                  <div className="mt-6">
                    <p className="text-xs font-semibold tracking-[0.12em] uppercase text-[#466057]">
                      Các khu vực để cân nhắc
                    </p>
                    <ul className="mt-3 grid gap-3">
                      {region.stay.map((note) => (
                        <li
                          key={note}
                          className="flex gap-3 border-b border-[var(--v2j-hairline)] pb-3 text-sm leading-6 text-[var(--v2j-ink-muted)]"
                        >
                          <MapPin
                            className="mt-1 size-4 shrink-0 text-[var(--v2j-gold)]"
                            aria-hidden="true"
                          />
                          <span>{note}</span>
                        </li>
                      ))}
                    </ul>
                    {governedMedia?.accommodationMedia?.length ? (
                      <div className="mt-4 grid gap-3 sm:grid-cols-2">
                        {governedMedia.accommodationMedia.slice(0, 2).map((photo) => (
                          <figure key={photo.id} className="overflow-hidden bg-[#101c18]">
                            <div className="relative aspect-[16/9] w-full">
                              <GovernedMediaFrame
                                src={photo.card_url}
                                alt={photo.alt_text || "Ảnh minh họa khu vực lưu trú"}
                                sizes="(max-width: 640px) 100vw, 340px"
                                testId={`workspace-accom-${photo.id}`}
                                fallback={
                                  <EditorialDestinationArt
                                    title={destName}
                                    regionLabel="Khu vực lưu trú gợi ý"
                                    motif={motif}
                                    hideTitle
                                  />
                                }
                              />
                            </div>
                            <figcaption className="px-2.5 py-2 text-[11px] text-[#d6cebe]">
                              {photo.caption || "Ảnh minh họa khu vực lưu trú"}
                            </figcaption>
                          </figure>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ) : null}

                <div className="v2j-alert mt-6">
                  <strong>Lưu ý:</strong> ADORA chỉ gợi ý khu vực lưu trú, chưa gồm khách sạn, giá
                  phòng hay tình trạng còn phòng.
                </div>
              </section>
            </div>
          ) : null}

          {/* TAB 5: TRANSPARENT BUDGET LEDGER */}
          {activeTab === "budget" ? (
            <div className="v2j-panel-enter grid gap-6" data-v2j-panel="budget">
              <section className="v2j-journal-cover" data-v2j-budget-breakdown>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="v2j-eyebrow v2j-eyebrow--sage">Ngân sách</p>
                    <h2 className="v2j-serif mt-2 text-3xl">Chi phí chuyến đi</h2>
                  </div>
                  <span className="v2j-pill v2j-pill--discovery">Tổng chuyến đi: Chưa biết</span>
                </div>

                <div className="mt-5">
                  <div className="v2j-budget-row">
                    <div>
                      <p className="font-semibold">1. Di chuyển liên tỉnh (khứ hồi)</p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        {transportPerPersonOneWay !== null
                          ? `${formatVnd(transportPerPersonOneWay)}/người/chiều × 2 chiều × ${travelers} người · Giá mô phỏng`
                          : "Chưa chọn phương tiện liên tỉnh"}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-bold">
                        {transportRoundTripGroup !== null
                          ? formatVnd(transportRoundTripGroup)
                          : "Chưa tính"}
                      </p>
                      <span className="v2j-pill v2j-pill--discovery mt-1">Mô phỏng</span>
                    </div>
                  </div>

                  <div className="v2j-budget-row">
                    <div>
                      <p className="font-semibold">2. Di chuyển nội vùng (Ước tính)</p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        {prefs.mobility === "minibus" ? "Xe 8 chỗ" : "Xe 4 chỗ riêng"}, tính theo
                        khoảng cách giữa các điểm.
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-bold">
                        {localMobilityTotal !== null ? formatVnd(localMobilityTotal) : "Chưa tính"}
                      </p>
                      <span className="v2j-pill mt-1">Ước tính</span>
                    </div>
                  </div>

                  <div className="v2j-budget-row">
                    <div>
                      <p className="font-semibold">3. Chi phí lưu trú</p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        Chưa có giá phòng khách sạn.
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-semibold text-[var(--v2j-ink-muted)]">Chưa biết</p>
                    </div>
                  </div>

                  <div className="v2j-budget-row" data-v2j-budget-tickets>
                    <div>
                      <p className="font-semibold">4. Vé tham quan</p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        {tickets
                          ? "Theo giá đã công bố. Xem từng điểm ở dưới."
                          : "Hãy kiểm tra giá vé và giờ mở cửa tại điểm đến."}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className={tickets ? "font-bold" : "font-semibold text-[var(--v2j-ink-muted)]"}>
                        {tickets ? ticketHeadline(tickets) : "Chưa biết"}
                      </p>
                      {tickets && !tickets.complete ? (
                        <span className="v2j-pill v2j-pill--discovery mt-1">Chưa đủ</span>
                      ) : null}
                    </div>
                  </div>
                  {tickets ? (
                    <details className="border-b border-[var(--v2j-hairline)] py-3" open>
                      <summary className="cursor-pointer text-xs font-semibold text-[var(--v2j-forest)]">
                        Vé từng điểm tham quan
                      </summary>
                      <TicketCosts tickets={tickets} />
                    </details>
                  ) : null}

                  <div className="v2j-budget-row">
                    <div>
                      <p className="font-semibold">5. Ăn uống &amp; chi tiêu cá nhân</p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        Tùy lựa chọn của bạn.
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-semibold text-[var(--v2j-ink-muted)]">Chưa biết</p>
                    </div>
                  </div>

                  <div className="v2j-budget-row bg-[#faf6ee] px-3">
                    <div>
                      <p className="font-semibold text-[var(--v2j-forest)]">
                        6. Phí lập kế hoạch ADORA
                      </p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        Phí dịch vụ ADORA, trả qua VietQR sau khi bạn xác nhận báo giá. Không gồm vé hay phòng.
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-bold text-[var(--v2j-forest)]">
                        {formatVnd(
                          conversation.canvas.commercial_selection?.totals
                            ?.chargeable_service_total_vnd ?? 100_000,
                        )}
                      </p>
                      <span className="v2j-pill v2j-pill--pilot mt-1">Phí riêng ADORA</span>
                    </div>
                  </div>
                </div>

                <div className="mt-6 flex flex-wrap items-center justify-between gap-4 border-t-2 border-[var(--v2j-obsidian)] pt-4">
                  <div className="flex items-center gap-2">
                    <Wallet className="size-4 text-[var(--v2j-gold)]" aria-hidden="true" />
                    <span className="text-sm font-semibold">Tạm tính phần di chuyển mô phỏng</span>
                  </div>
                  <span className="v2j-serif text-3xl text-[var(--v2j-ink)]">
                    {transportSubtotal !== null ? formatVnd(transportSubtotal) : "Chưa tính"}
                  </span>
                </div>
                <p className="mt-2 text-xs leading-6 text-[var(--v2j-ink-muted)]">
                  Di chuyển, vé tham quan và phí ADORA là ba khoản riêng, không cộng chung.
                </p>

                {conversation.canvas.commercial_selection?.contract_version ? (
                  <div className="v2j-alert mt-4" data-v2j-commercial-contract>
                    <strong>Lưu ý chi phí:</strong>{" "}
                    {conversation.canvas.commercial_selection.totals?.disclaimer_vi ??
                      "Chi phí di chuyển là ước tính, tách riêng với phí lập hồ sơ ADORA."}
                  </div>
                ) : null}
              </section>
            </div>
          ) : null}
        </div>

        {/* Right Calm Sidebar: Pending Proposals + Save & Checkout Handoff */}
        <aside className="grid gap-5">
          {(conversation.canvas.pending_proposals ?? []).filter((p) => p.status === "pending")
            .length > 0 ? (
            <section
              className="border border-[var(--v2j-gold)] bg-[#faf6ee] p-4"
              aria-label="Thay đổi Trợ lý ADORA đề xuất, chờ bạn duyệt"
              data-v2j-pending-proposals
            >
              <p className="text-xs font-bold tracking-[0.1em] uppercase text-[var(--v2j-forest)]">
                Trợ lý ADORA đề xuất · Chờ bạn duyệt
              </p>
              {(conversation.canvas.pending_proposals ?? [])
                .filter((p) => p.status === "pending")
                .map((prop) => {
                  const diff = prop.before_after_diff;
                  return (
                    <div
                      key={prop.id}
                      className="mt-3 border-t border-[var(--v2j-hairline)] pt-3"
                      data-proposal-id={prop.id}
                    >
                      <p className="text-xs font-semibold text-[var(--v2j-ink)]">
                        {prop.summary_vi}
                      </p>

                      {diff ? (
                        <div
                          className="mt-2 space-y-1.5 border border-[var(--v2j-hairline)] bg-white p-2.5 text-[0.75rem]"
                          data-proposal-diff={prop.id}
                        >
                          {diff.duration_label_before_vi &&
                          diff.duration_label_after_vi &&
                          diff.duration_label_before_vi !== diff.duration_label_after_vi ? (
                            <div>
                              <span className="font-semibold text-[var(--v2j-ink)]">Thời lượng: </span>
                              <span>
                                {diff.duration_label_before_vi} →{" "}
                                <strong>{diff.duration_label_after_vi}</strong>
                              </span>
                            </div>
                          ) : null}
                          <div>
                            <span className="font-semibold text-[var(--v2j-ink)]">
                              Hoạt động giữ nguyên:{" "}
                            </span>
                            <span>{diff.retained_activities.length} điểm đã chọn</span>
                          </div>
                          {diff.added_activities.length > 0 ? (
                            <div className="text-[#1b5e20]">
                              <strong>+ Thêm mới:</strong>{" "}
                              {diff.added_activities.map((a) => a.display_name).join(", ")}
                            </div>
                          ) : null}
                          {diff.removed_activities.length > 0 ? (
                            <div className="text-[#8b2635]">
                              <strong>− Bỏ bớt:</strong>{" "}
                              {diff.removed_activities.map((a) => a.display_name).join(", ")}
                            </div>
                          ) : null}
                          {diff.transport_change_vi ? (
                            <div>
                              <span className="font-semibold text-[var(--v2j-ink)]">
                                Di chuyển:{" "}
                              </span>
                              <span>{diff.transport_change_vi}</span>
                            </div>
                          ) : null}
                          {diff.budget_implications_vi?.length ? (
                            <div className="text-[var(--v2j-ink-muted)]">
                              {diff.budget_implications_vi[0]}
                            </div>
                          ) : null}
                          {diff.unresolved_constraints_vi?.length ? (
                            <div className="text-[0.7rem] text-[#7a5a18]">
                              {diff.unresolved_constraints_vi[0]}
                            </div>
                          ) : null}
                        </div>
                      ) : (
                        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-[var(--v2j-ink-muted)]">
                          {prop.proposed_changes_vi.map((ch) => (
                            <li key={ch}>{ch}</li>
                          ))}
                        </ul>
                      )}

                      <div className="mt-3 flex flex-wrap gap-2">
                        <button
                          type="button"
                          className="v2j-btn-primary v2j-btn-sm"
                          data-confirm-proposal-btn={prop.id}
                          onClick={async () => {
                            const res = await customerFetch(
                              `/api/customer/concierge?action=confirm-proposal&id=${encodeURIComponent(conversation.id)}&proposal_id=${encodeURIComponent(prop.id)}`,
                              { method: "POST" },
                              customer?.id,
                            );
                            if (res.ok) {
                              const updated = (await res.json()) as ConciergeConversation;
                              setConversation(updated);
                              notifyConversationUpdated();
                            } else {
                              setErrorMsg(
                                await responseMessage(
                                  res,
                                  "Chưa áp dụng được đề xuất này. Lịch trình của bạn giữ nguyên.",
                                ),
                              );
                            }
                          }}
                        >
                          Áp dụng thay đổi
                        </button>
                        <button
                          type="button"
                          className="v2j-btn-secondary v2j-btn-sm"
                          data-dismiss-proposal-btn={prop.id}
                          onClick={async () => {
                            const res = await customerFetch(
                              `/api/customer/concierge?action=dismiss-proposal&id=${encodeURIComponent(conversation.id)}&proposal_id=${encodeURIComponent(prop.id)}`,
                              { method: "POST" },
                              customer?.id,
                            );
                            if (res.ok) {
                              const updated = (await res.json()) as ConciergeConversation;
                              setConversation(updated);
                              notifyConversationUpdated();
                            }
                          }}
                        >
                          Giữ lịch trình hiện tại
                        </button>
                      </div>
                    </div>
                  );
                })}
            </section>
          ) : null}

          <AuthHandoffCard
            conversation={conversation}
            customer={customer}
            onCustomerChange={setCustomer}
            onUpdateToCurrentCatalogue={updateToCurrentCatalogue}
            onConversationChange={(updated) => {
              setConversation(updated);
              notifyConversationUpdated();
            }}
            returnTo={`/journey/${conversation.id}`}
          />

          <section className="border-t border-[var(--v2j-hairline)] pt-5">
            <p className="text-xs font-semibold tracking-[0.12em] uppercase text-[#466057]">
              Trợ lý ADORA
            </p>
            <p className="mt-2 text-xs leading-6 text-[var(--v2j-ink-muted)]">
              Trợ lý ADORA thấy các thay đổi của bạn, nên bạn có thể trò chuyện tiếp về đúng hành
              trình này.
            </p>
            <button
              type="button"
              className="v2j-btn-secondary v2j-btn-sm mt-3 w-full"
              onClick={(e) =>
                openWithContext(e.currentTarget, {
                  conversationId: conversation.id,
                  prompt:
                    "Giải thích trạng thái hành trình hiện tại sau các chỉnh sửa vừa rồi.",
                })
              }
            >
              <Sparkles className="size-3.5" aria-hidden="true" />
              Hỏi về hành trình này
            </button>
          </section>

          {/* Secondary sync details */}
          <details className="border-t border-[var(--v2j-hairline)] pt-4 text-xs text-[var(--v2j-ink-muted)]">
            <summary className="cursor-pointer font-medium text-[var(--v2j-ink)] select-none">
              Thông tin hành trình
            </summary>
            <div className="mt-3 grid gap-2 leading-5">
              <p className="m-0">
                Bản hiện tại:{" "}
                <strong data-v2j-revision-badge>Phiên bản #{conversation.revision}</strong>
              </p>
              <p className="m-0">
                Trạng thái lịch trình:{" "}
                <strong>
                  {smartComp?.status === "complete"
                    ? "Đã đủ các ngày"
                    : smartComp?.status === "partial"
                      ? "Mới có một phần"
                      : "Đang soạn"}
                </strong>
              </p>
              <button
                type="button"
                className="mt-1 inline-flex items-center gap-1.5 text-left font-semibold text-[var(--v2j-forest)] hover:underline"
                disabled={mutating}
                onClick={() => void loadWorkspace()}
              >
                <RefreshCw className="size-3" aria-hidden="true" />
                Tải lại hành trình
              </button>
            </div>
          </details>

          {smartComp?.status === "partial" ? (
            <div className="v2j-alert">
              <p className="m-0 flex items-center gap-1.5 text-xs font-semibold">
                <AlertTriangle className="size-3.5 text-[var(--v2j-gold)]" aria-hidden="true" />
                {sightseeingOnly && !hasLightDay ? "Chưa gồm chặng đi và về" : "Lịch trình một phần"}
              </p>
              <p className="mt-1 m-0 text-xs leading-5 text-[var(--v2j-ink-muted)]">
                {sightseeingOnly && !hasLightDay
                  ? "Các ngày đã đủ điểm tham quan. Bạn cần tự sắp xếp giờ đến và giờ về."
                  : "Một số ngày ít điểm hơn vì thời gian di chuyển hoặc chưa đủ địa điểm hợp sở thích."}
              </p>
            </div>
          ) : null}
        </aside>
      </div>
    </div>
  );
}
