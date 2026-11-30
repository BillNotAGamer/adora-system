"use client";

import {
  ArrowDown,
  ArrowUp,
  BedDouble,
  Calendar,
  Compass,
  MapPin,
  RefreshCw,
  Replace,
  Sparkles,
  TrainFront,
  Trash2,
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
  type SchematicPoint,
} from "@/components/journey/editorial-destination-art";
import {
  INTEREST_VI,
  ORIGIN_VI,
  PACE_VI,
  formatMinutes,
  formatVnd,
  type ConciergeConversation,
} from "@/lib/concierge-v2";
import { sessionSchema, type Customer } from "@/lib/customer-contract";
import { clock } from "@/lib/smart-travel";
import { travelDate } from "@/lib/travel-presentation";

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
}

const TAB_ITEMS: Array<{ id: WorkspaceTab; label: string }> = [
  { id: "overview", label: "Tổng quan" },
  { id: "itinerary", label: "Lịch trình" },
  { id: "transport", label: "Di chuyển" },
  { id: "accommodation", label: "Lưu trú" },
  { id: "budget", label: "Ngân sách" },
];

const MODE_VI: Record<string, string> = {
  flight: "Máy bay (mô phỏng)",
  coach: "Xe khách (mô phỏng)",
  local: "Di chuyển nội vùng",
};

const AREA_VI: Record<string, string> = {
  hanoi: "Hà Nội",
  dalat: "Đà Lạt",
  danang: "Đà Nẵng",
  hoian: "Hội An",
};

const CLUSTER_ACCOMMODATION_ALTS: Record<string, string[]> = {
  dalat: [
    "Khu vực trung tâm quanh Công viên Ánh Sáng & Hồ Xuân Hương — di chuyển ngắn tới đa số điểm trong ngày.",
    "Vùng ven đồi thông hướng Hồ Tuyền Lâm — không gian tĩnh hơn, cần cộng thêm thời gian xe vào trung tâm.",
  ],
  hanoi: [
    "Khu vực Phố cổ & quanh Hồ Hoàn Kiếm — thuận tiện đi bộ và kết nối các bảo tàng di sản trung tâm.",
    "Khu vực Ba Đình / Tây Hồ — yên tĩnh hơn, di chuyển ngắn bằng ô tô tới trung tâm phố cổ.",
  ],
  "danang-hoian": [
    "Khu vực ven biển Đà Nẵng — thuận tiện cho ngày đến/đi qua sân bay DAD và các điểm trong thành phố.",
    "Cân nhắc đêm riêng tại khu vực phố cổ Hội An — giảm thời gian di chuyển khứ hồi giữa hai khu vực.",
  ],
};

async function loadCustomer(): Promise<Customer | null> {
  const resp = await fetch("/api/customer", { cache: "no-store" });
  if (!resp.ok) return null;
  const parsed = sessionSchema.parse(await resp.json());
  if (!parsed.user && parsed.can_restore) {
    const refreshed = await fetch("/api/customer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "restore" }),
    });
    if (!refreshed.ok) return null;
    return sessionSchema.parse(await refreshed.json()).user;
  }
  return parsed.user;
}

export function PersonalJourneyWorkspace({
  conversationId,
}: Readonly<{ conversationId: string }>) {
  const { openWithContext, syncVersion, notifyConversationUpdated } = useConcierge();

  const [conversation, setConversation] = useState<ConciergeConversation | null>(null);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [alternatives, setAlternatives] = useState<EligibleAlternative[]>([]);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("overview");
  const [loading, setLoading] = useState(true);
  const [mutating, setMutating] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [staleConflict, setStaleConflict] = useState(false);
  const [toastMsg, setToastMsg] = useState("");
  const [replacingStopId, setReplacingStopId] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    try {
      const [convResp, altResp, cust] = await Promise.all([
        fetch(`/api/customer/concierge?action=get&id=${conversationId}`, { cache: "no-store" }),
        fetch(`/api/customer/concierge?action=alternatives&id=${conversationId}`, {
          cache: "no-store",
        }),
        loadCustomer(),
      ]);
      setCustomer(cust);
      if (!convResp.ok) {
        setErrorMsg(
          convResp.status === 404
            ? "Không tìm thấy hành trình này hoặc bạn không có quyền truy cập."
            : "Chưa thể tải Không gian Hành trình. Vui lòng thử lại.",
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
      setErrorMsg("Mất kết nối tới máy chủ ADORA. Vui lòng kiểm tra kết nối.");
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
      const resp = await fetch(`/api/customer/concierge?action=workspace&id=${conversation.id}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(customer ? { "X-Adora-Expected-Customer": customer.id } : {}),
        },
        body: JSON.stringify({
          expected_revision: conversation.revision,
          ...payload,
        }),
      });
      if (resp.status === 409) {
        setStaleConflict(true);
        setErrorMsg(
          "Hành trình vừa được cập nhật ở phiên khác (phiên bản cũ không được phép ghi đè). Bấm Tải phiên bản mới nhất để đồng bộ.",
        );
        return;
      }
      if (!resp.ok) {
        const err = (await resp.json().catch(() => ({}))) as { message?: string };
        throw new Error(
          err.message ?? "Không thể áp dụng chỉnh sửa này do ràng buộc thời gian hoặc nguồn dữ liệu.",
        );
      }
      const updated = (await resp.json()) as ConciergeConversation;
      setConversation(updated);
      setReplacingStopId(null);
      setToastMsg(successToast);
      notifyConversationUpdated();

      // Refresh eligible alternatives after itinerary mutation
      const altResp = await fetch(
        `/api/customer/concierge?action=alternatives&id=${conversation.id}`,
        { cache: "no-store" },
      );
      if (altResp.ok) {
        const altData = (await altResp.json()) as { alternatives?: EligibleAlternative[] };
        setAlternatives(altData.alternatives ?? []);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Chỉnh sửa thất bại.");
    } finally {
      setMutating(false);
    }
  };

  const schematicPoints = useMemo<SchematicPoint[]>(() => {
    const days = conversation?.canvas.composition?.days ?? [];
    const pts: SchematicPoint[] = [];
    let order = 1;
    for (const day of days) {
      for (const v of day.visits) {
        pts.push({
          id: v.place.id,
          label: v.place.name,
          day: day.day,
          order: order++,
          latitude: v.place.latitude,
          longitude: v.place.longitude,
        });
      }
    }
    return pts;
  }, [conversation?.canvas.composition?.days]);

  if (loading) {
    return (
      <div className="v2j-container py-20">
        <div className="v2j-dossier-card v2j-dossier-card--ivory">
          <p className="v2j-eyebrow">Đang mở Hồ sơ Hành trình</p>
          <p className="mt-2 text-sm text-[var(--v2j-ink-muted)]">
            Đang đồng bộ trạng thái hành trình mới nhất từ máy chủ ADORA…
          </p>
        </div>
      </div>
    );
  }

  if (!conversation) {
    return (
      <div className="v2j-container py-20">
        <div className="v2j-dossier-card">
          <p className="v2j-eyebrow">Không gian Hành trình</p>
          <h1 className="v2j-serif mt-3 text-4xl">Hành trình không khả dụng.</h1>
          <p className="mt-3 text-sm text-[var(--v2j-ink-muted)]">
            {errorMsg || "Phiên hành trình có thể đã hết hạn hoặc thuộc tài khoản khác."}
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href="/journey" className="v2j-btn-primary">
              Mở danh sách Hành trình
            </Link>
            <Link href="/destinations" className="v2j-btn-secondary">
              Khám phá Điểm đến
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const canvas = conversation.canvas;
  const prefs = canvas.preferences;
  const comp = canvas.composition;
  const cluster = prefs.destination_cluster;
  const stopCount = comp ? comp.days.reduce((sum, d) => sum + d.visits.length, 0) : 0;
  const travelers = prefs.travelers ?? 2;
  const startIso = comp?.composition?.request.start_date ?? prefs.start_date;
  const motif =
    cluster === "hanoi" ? "heritage" : cluster === "danang-hoian" ? "coastal" : "highland";

  // Budget breakdown numbers (strict separation: unknown stays unknown, NEVER 0!)
  const transportPerPersonOneWay = canvas.selected_transport?.illustrative_fare_vnd ?? null;
  const transportRoundTripGroup =
    transportPerPersonOneWay !== null ? transportPerPersonOneWay * 2 * travelers : null;
  const localMobilityTotal =
    canvas.budget_estimate?.items.find((i) => i.label.toLowerCase().includes("nội vùng"))
      ?.amount_vnd ?? null;
  const knownTransportSubtotal = canvas.budget_estimate?.estimated_transport_subtotal_vnd ?? null;
  const adoraServiceFeeVnd = 100_000;

  return (
    <div data-v2j-workspace-root data-v2j-revision={conversation.revision}>
      {/* Editorial Workspace Hero */}
      <section className="v2j-ws-hero">
        {cluster === "dalat" ? (
          <>
            <Image
              src="/images/home/dalat-pine-trail.webp"
              alt="Đà Lạt"
              fill
              priority
              sizes="100vw"
              className="object-cover opacity-40"
            />
            <div
              className="absolute inset-0"
              style={{
                background:
                  "linear-gradient(180deg, rgba(13,22,19,0.58) 0%, rgba(13,22,19,0.92) 100%)",
              }}
            />
          </>
        ) : (
          <div className="absolute inset-0 opacity-65">
            <EditorialDestinationArt
              title={canvas.selected_destination?.name ?? conversation.title}
              regionLabel={cluster === "hanoi" ? "Đồng bằng sông Hồng" : "Duyên hải miền Trung"}
              motif={motif}
            />
          </div>
        )}

        <div className="v2j-container v2j-ws-hero-inner">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="v2j-eyebrow">Hồ sơ Hành trình Cá nhân · ADORA</span>
              <span className="v2j-pill v2j-pill--dark" data-v2j-revision-badge>
                Phiên bản #{conversation.revision}
              </span>
              {comp ? (
                <span className="v2j-pill v2j-pill--dark">
                  {comp.status === "complete" ? "Đủ khung dự kiến" : "Phác thảo một phần"}
                </span>
              ) : null}
            </div>

            <h1
              className="v2j-serif mt-3 text-[clamp(2.4rem,6vw,4.5rem)] leading-[0.96] text-[#f9f6f0]"
              data-v2j-workspace-title
            >
              {canvas.selected_destination?.name ?? prefs.destination_name ?? conversation.title}
            </h1>

            <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-[#dfd7c8]">
              <span className="inline-flex items-center gap-1.5">
                <Calendar className="size-4 text-[var(--v2j-gold-bright)]" aria-hidden="true" />
                {prefs.days ?? 3} ngày{startIso ? ` · từ ${travelDate(startIso)}` : ""}
              </span>
              <span>· {ORIGIN_VI[prefs.origin ?? "SGN"]}</span>
              <span>· {travelers} khách</span>
              <span>· {PACE_VI[prefs.pace ?? "balanced"]}</span>
            </p>
          </div>

          <div className="flex flex-wrap gap-2.5 lg:justify-end">
            <button
              type="button"
              className="v2j-btn-gold"
              data-v2j-refine-with-ai
              onClick={(e) =>
                openWithContext(e.currentTarget, { conversationId: conversation.id })
              }
            >
              <Sparkles className="size-4" aria-hidden="true" />
              Tinh chỉnh cùng AI
            </button>
            <button
              type="button"
              className="v2j-btn-ghost"
              onClick={() => void loadWorkspace()}
              disabled={mutating}
              aria-label="Đồng bộ phiên bản mới nhất"
            >
              <RefreshCw className="size-4" aria-hidden="true" />
              Đồng bộ
            </button>
          </div>
        </div>
      </section>

      {/* Sticky Section Tabs */}
      <div className="v2j-ws-tabs-wrap">
        <div className="v2j-container v2j-ws-tabs">
          <div
            className="v2j-ws-tablist"
            role="tablist"
            aria-label="Các mục trong Không gian Hành trình"
          >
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
          <span className="hidden text-xs text-[var(--v2j-ink-muted)] sm:inline">
            {stopCount} điểm tham chiếu có nguồn
          </span>
        </div>
      </div>

      {/* Main Split Editorial Layout */}
      <div className="v2j-container v2j-ws-body">
        <div className="grid gap-6">
          {/* Status / Error / Stale Revision Feedback */}
          {toastMsg ? (
            <div className="v2j-alert v2j-alert--success" role="status" data-v2j-toast>
              {toastMsg}
            </div>
          ) : null}
          {errorMsg ? (
            <div className="v2j-alert v2j-alert--error flex flex-wrap items-center justify-between gap-3" role="alert" data-v2j-error>
              <span>{errorMsg}</span>
              {staleConflict ? (
                <button
                  type="button"
                  className="v2j-btn-primary v2j-btn-sm"
                  data-v2j-reload-latest
                  onClick={() => void loadWorkspace()}
                >
                  Tải phiên bản mới nhất
                </button>
              ) : null}
            </div>
          ) : null}

          {/* TAB 1: OVERVIEW */}
          {activeTab === "overview" ? (
            <div className="v2j-panel-enter grid gap-6" data-v2j-panel="overview">
              <section className="v2j-dossier-card">
                <p className="v2j-eyebrow v2j-eyebrow--sage">Bức tranh tổng thể</p>
                <h2 className="v2j-serif mt-2 text-3xl">Hồ sơ chuyến đi của bạn</h2>
                <div className="v2j-metrics-grid mt-5">
                  <div className="v2j-metric">
                    <span className="v2j-metric-label">Điểm đến</span>
                    <span className="v2j-metric-value">
                      {canvas.selected_destination?.name ?? prefs.destination_name ?? "Chưa chọn"}
                    </span>
                  </div>
                  <div className="v2j-metric">
                    <span className="v2j-metric-label">Thời gian</span>
                    <span className="v2j-metric-value">
                      {prefs.days ?? 3} ngày{startIso ? ` · ${travelDate(startIso)}` : ""}
                    </span>
                  </div>
                  <div className="v2j-metric">
                    <span className="v2j-metric-label">Xuất phát</span>
                    <span className="v2j-metric-value">
                      {ORIGIN_VI[prefs.origin ?? "SGN"]}
                    </span>
                  </div>
                  <div className="v2j-metric">
                    <span className="v2j-metric-label">Số khách & Nhịp đi</span>
                    <span className="v2j-metric-value">
                      {travelers} khách · {PACE_VI[prefs.pace ?? "balanced"]}
                    </span>
                  </div>
                  <div className="v2j-metric">
                    <span className="v2j-metric-label">Phương tiện đang chọn</span>
                    <span className="v2j-metric-value" data-v2j-overview-transport>
                      {canvas.selected_transport
                        ? `${MODE_VI[canvas.selected_transport.mode] ?? canvas.selected_transport.mode} · ${canvas.selected_transport.carrier}`
                        : "Chưa chọn"}
                    </span>
                  </div>
                  <div className="v2j-metric">
                    <span className="v2j-metric-label">Tạm tính di chuyển (Mô phỏng)</span>
                    <span className="v2j-metric-value">
                      {knownTransportSubtotal !== null
                        ? formatVnd(knownTransportSubtotal)
                        : "Chưa tính"}
                    </span>
                  </div>
                </div>

                {prefs.interests.length ? (
                  <div className="mt-5 flex flex-wrap gap-2">
                    {prefs.interests.map((tag) => (
                      <span key={tag} className="v2j-pill v2j-pill--pilot">
                        {INTEREST_VI[tag] ?? tag}
                      </span>
                    ))}
                  </div>
                ) : null}

                <div className="mt-6 flex flex-wrap gap-3 border-t border-[var(--v2j-hairline)] pt-5">
                  <button
                    type="button"
                    className="v2j-btn-primary"
                    onClick={() => setActiveTab("itinerary")}
                  >
                    Xem & chỉnh sửa lịch trình theo ngày →
                  </button>
                  <button
                    type="button"
                    className="v2j-btn-secondary"
                    onClick={() => setActiveTab("transport")}
                  >
                    So sánh phương tiện
                  </button>
                </div>
              </section>

              {schematicPoints.length ? (
                <SchematicRouteMap
                  points={schematicPoints}
                  areaLabel={canvas.accommodation_area?.label}
                />
              ) : null}

              {canvas.unresolved_decisions.length ? (
                <section className="v2j-dossier-card v2j-dossier-card--ivory">
                  <p className="v2j-eyebrow v2j-eyebrow--sage">Quyết định còn để mở</p>
                  <ul className="mt-3 grid gap-2 text-sm text-[var(--v2j-ink-muted)]">
                    {canvas.unresolved_decisions.map((item) => (
                      <li key={item}>• {item}</li>
                    ))}
                  </ul>
                </section>
              ) : null}

              {/* Secondary Technical Disclosure (out of primary visual hierarchy) */}
              <details className="v2j-dossier-card text-xs text-[var(--v2j-ink-muted)]">
                <summary className="cursor-pointer font-semibold">
                  Thông tin đối chiếu kỹ thuật & phiên bản
                </summary>
                <dl className="mt-3 grid gap-1.5 sm:grid-cols-2">
                  <div>
                    <dt className="inline font-semibold">Mã phiên hành trình: </dt>
                    <dd className="inline">
                      <code>{conversation.id}</code>
                    </dd>
                  </div>
                  <div>
                    <dt className="inline font-semibold">Phiên bản đồng bộ: </dt>
                    <dd className="inline">#{conversation.revision}</dd>
                  </div>
                  {comp?.manifest_sha256 ? (
                    <div className="sm:col-span-2">
                      <dt className="inline font-semibold">Dấu vết kho tri thức: </dt>
                      <dd className="inline">
                        <code>{comp.manifest_sha256.slice(0, 16)}…</code>
                      </dd>
                    </div>
                  ) : null}
                </dl>
              </details>
            </div>
          ) : null}

          {/* TAB 2: INTERACTIVE DAY-BY-DAY ITINERARY */}
          {activeTab === "itinerary" ? (
            <div className="v2j-panel-enter grid gap-6" data-v2j-panel="itinerary">
              {/* Calm Inline Refinement Bar */}
              <section className="v2j-dossier-card v2j-dossier-card--ivory">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="v2j-eyebrow v2j-eyebrow--sage">
                    Điều chỉnh nhanh · Xác thực lại bởi máy chủ
                  </span>
                  {mutating ? (
                    <span className="text-xs font-semibold text-[#466057]">
                      Đang ghép lại lịch trình…
                    </span>
                  ) : null}
                </div>
                <div className="mt-4 grid gap-3 sm:grid-cols-4">
                  <div className="v2j-field">
                    <label htmlFor="ws-days">Thời lượng</label>
                    <select
                      id="ws-days"
                      value={prefs.days ?? 3}
                      disabled={mutating}
                      data-v2j-days-select
                      onChange={(e) =>
                        void mutateWorkspace(
                          { days: Number(e.target.value) },
                          `Đã cập nhật thời lượng thành ${e.target.value} ngày.`,
                        )
                      }
                    >
                      {[2, 3, 4, 5, 6, 7].map((d) => (
                        <option key={d} value={d}>
                          {d} ngày
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="v2j-field">
                    <label htmlFor="ws-pace">Nhịp tham quan</label>
                    <select
                      id="ws-pace"
                      value={prefs.pace ?? "balanced"}
                      disabled={mutating}
                      data-v2j-pace-select
                      onChange={(e) =>
                        void mutateWorkspace(
                          { pace: e.target.value },
                          `Đã điều chỉnh nhịp đi sang ${PACE_VI[e.target.value] ?? e.target.value}.`,
                        )
                      }
                    >
                      <option value="slow">Chậm · tối đa 2 điểm/ngày</option>
                      <option value="balanced">Cân bằng · tối đa 3 điểm/ngày</option>
                      <option value="active">Năng động · tối đa 4 điểm/ngày</option>
                    </select>
                  </div>
                  <div className="v2j-field">
                    <label htmlFor="ws-travelers">Số khách</label>
                    <select
                      id="ws-travelers"
                      value={travelers}
                      disabled={mutating}
                      data-v2j-travelers-select
                      onChange={(e) =>
                        void mutateWorkspace(
                          { travelers: Number(e.target.value) },
                          `Đã cập nhật số khách thành ${e.target.value} người.`,
                        )
                      }
                    >
                      {[1, 2, 3, 4, 5, 6, 8].map((n) => (
                        <option key={n} value={n}>
                          {n} khách
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="v2j-field">
                    <label htmlFor="ws-date">Ngày khởi hành</label>
                    <input
                      id="ws-date"
                      type="date"
                      value={startIso ?? "2026-12-14"}
                      min="2026-01-01"
                      max="2035-12-31"
                      disabled={mutating}
                      data-v2j-date-input
                      onChange={(e) => {
                        if (/^20[23]\d-\d{2}-\d{2}$/.test(e.target.value)) {
                          void mutateWorkspace(
                            { start_date: e.target.value },
                            `Đã đổi ngày khởi hành sang ${travelDate(e.target.value)}.`,
                          );
                        }
                      }}
                    />
                  </div>
                </div>
              </section>

              {/* Day-by-Day Timeline */}
              {comp ? (
                <div className="v2j-timeline" data-v2j-timeline>
                  {comp.days.map((day, dayIdx) => {
                    const sched = comp.composition?.days[dayIdx];
                    return (
                      <article
                        key={day.day}
                        className="v2j-day-block"
                        data-v2j-day={day.day}
                      >
                        <div className="v2j-day-head">
                          <div>
                            <span className="v2j-eyebrow v2j-eyebrow--sage">
                              Ngày {String(day.day).padStart(2, "0")} ·{" "}
                              {AREA_VI[day.area] ?? day.area}
                            </span>
                            <h3 className="v2j-serif mt-1 text-3xl">
                              {sched ? travelDate(sched.date) : `Ngày ${day.day}`}
                            </h3>
                          </div>
                          {sched ? (
                            <span className="v2j-pill">
                              Khung rảnh {clock(sched.free_from_minute)} –{" "}
                              {clock(sched.free_until_minute)} · Nghỉ {sched.rest_minutes}p
                            </span>
                          ) : null}
                        </div>

                        {!day.visits.length ? (
                          <div className="v2j-dossier-card v2j-dossier-card--ivory text-sm text-[var(--v2j-ink-muted)]">
                            Ngày này dành trọn cho chặng di chuyển đến/đi hoặc khoảng nghỉ tự do vì khung giờ còn lại không đủ ghép thêm điểm có nguồn — ADORA không tự thêm hoạt động giả.
                          </div>
                        ) : (
                          <div className="v2j-stops-rail">
                            {day.visits.map((visit, vIdx) => {
                              const slot = sched?.visits.find(
                                (s) => s.reference_id === visit.place.id,
                              );
                              const canMoveUp = vIdx > 0;
                              const canMoveDown = vIdx + 1 < day.visits.length;
                              const isReplacing = replacingStopId === visit.place.id;

                              return (
                                <div key={visit.place.id} className="grid gap-2">
                                  {vIdx > 0 && visit.geodesic_from_previous_km != null ? (
                                    <div>
                                      <span className="v2j-transfer-pill">
                                        Di chuyển nội vùng · ~
                                        {visit.geodesic_from_previous_km.toFixed(1)} km (đường chim bay tham chiếu)
                                      </span>
                                    </div>
                                  ) : null}

                                  <div
                                    className="v2j-stop-card"
                                    data-v2j-stop={visit.place.id}
                                  >
                                    <div className="flex flex-wrap items-start justify-between gap-3">
                                      <div>
                                        <div className="flex flex-wrap items-center gap-2">
                                          {slot ? (
                                            <span className="text-xs font-bold tracking-[0.08em] text-[var(--v2j-gold)]">
                                              {clock(slot.start_minute)} – {clock(slot.end_minute)}
                                            </span>
                                          ) : null}
                                          <span className="v2j-pill">
                                            {visit.place.taxonomy} · ~{visit.estimated_visit_minutes} phút
                                          </span>
                                        </div>
                                        <h4 className="v2j-serif mt-2 text-2xl text-[var(--v2j-ink)]">
                                          {visit.place.name}
                                        </h4>
                                        <p className="mt-1 text-xs text-[var(--v2j-ink-muted)]">
                                          Ước tính tham quan · Giờ mở cửa, giá vé và tình trạng tiếp cận cần xác nhận trực tiếp.
                                        </p>
                                      </div>

                                      <div className="flex flex-wrap items-center gap-1.5">
                                        {canMoveUp ? (
                                          <button
                                            type="button"
                                            className="v2j-btn-secondary v2j-btn-sm"
                                            disabled={mutating}
                                            title="Đưa lên trước"
                                            data-v2j-move-up={visit.place.id}
                                            onClick={() => {
                                              const ids = day.visits.map((x) => x.place.id);
                                              [ids[vIdx - 1], ids[vIdx]] = [
                                                ids[vIdx]!,
                                                ids[vIdx - 1]!,
                                              ];
                                              void mutateWorkspace(
                                                {
                                                  reorder_day: {
                                                    day: day.day,
                                                    ordered_place_ids: ids,
                                                  },
                                                },
                                                `Đã sắp xếp lại thứ tự điểm ngày ${day.day}.`,
                                              );
                                            }}
                                          >
                                            <ArrowUp className="size-3.5" aria-hidden="true" />
                                          </button>
                                        ) : null}
                                        {canMoveDown ? (
                                          <button
                                            type="button"
                                            className="v2j-btn-secondary v2j-btn-sm"
                                            disabled={mutating}
                                            title="Đưa xuống sau"
                                            data-v2j-move-down={visit.place.id}
                                            onClick={() => {
                                              const ids = day.visits.map((x) => x.place.id);
                                              [ids[vIdx], ids[vIdx + 1]] = [
                                                ids[vIdx + 1]!,
                                                ids[vIdx]!,
                                              ];
                                              void mutateWorkspace(
                                                {
                                                  reorder_day: {
                                                    day: day.day,
                                                    ordered_place_ids: ids,
                                                  },
                                                },
                                                `Đã sắp xếp lại thứ tự điểm ngày ${day.day}.`,
                                              );
                                            }}
                                          >
                                            <ArrowDown className="size-3.5" aria-hidden="true" />
                                          </button>
                                        ) : null}
                                        <button
                                          type="button"
                                          className="v2j-btn-secondary v2j-btn-sm"
                                          disabled={mutating || alternatives.length === 0}
                                          data-v2j-replace-toggle={visit.place.id}
                                          onClick={() =>
                                            setReplacingStopId(isReplacing ? null : visit.place.id)
                                          }
                                        >
                                          <Replace className="size-3.5" aria-hidden="true" />
                                          Đổi điểm
                                        </button>
                                        <button
                                          type="button"
                                          className="v2j-btn-secondary v2j-btn-sm"
                                          disabled={mutating}
                                          data-v2j-remove-stop={visit.place.id}
                                          onClick={() =>
                                            void mutateWorkspace(
                                              { remove_activity_id: visit.place.id },
                                              `Đã bỏ “${visit.place.name}” và ghép lại lịch trình.`,
                                            )
                                          }
                                        >
                                          <Trash2 className="size-3.5" aria-hidden="true" />
                                          Bỏ
                                        </button>
                                      </div>
                                    </div>

                                    {/* Inline Eligible Alternative Picker */}
                                    {isReplacing ? (
                                      <div
                                        className="mt-4 border-t border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] p-3.5"
                                        data-v2j-replace-picker
                                      >
                                        <p className="mb-2.5 text-xs font-bold tracking-[0.12em] uppercase text-[#466057]">
                                          Chọn điểm thay thế có nguồn cùng cụm ({alternatives.length})
                                        </p>
                                        <div className="grid gap-2 sm:grid-cols-2">
                                          {alternatives.slice(0, 6).map((alt) => (
                                            <button
                                              key={alt.id}
                                              type="button"
                                              disabled={mutating}
                                              data-v2j-replace-choice={alt.id}
                                              className="flex items-center justify-between gap-2 border border-[var(--v2j-hairline)] bg-white p-2.5 text-left hover:border-[var(--v2j-ink)]"
                                              onClick={() =>
                                                void mutateWorkspace(
                                                  {
                                                    replace_activity: {
                                                      old_id: visit.place.id,
                                                      new_id: alt.id,
                                                    },
                                                  },
                                                  `Đã thay bằng “${alt.display_name}”.`,
                                                )
                                              }
                                            >
                                              <div>
                                                <p className="text-xs font-semibold text-[var(--v2j-ink)]">
                                                  {alt.display_name}
                                                </p>
                                                <p className="text-[0.7rem] text-[var(--v2j-ink-muted)]">
                                                  {alt.taxonomy} · ~{alt.estimated_visit_minutes}p ·{" "}
                                                  {alt.quality}
                                                </p>
                                              </div>
                                              <span className="text-xs font-bold text-[var(--v2j-gold)]">
                                                Chọn →
                                              </span>
                                            </button>
                                          ))}
                                        </div>
                                      </div>
                                    ) : null}

                                    <details className="mt-3 text-xs text-[var(--v2j-ink-muted)]">
                                      <summary className="cursor-pointer">
                                        Nguồn đối chiếu ({visit.place.quality})
                                      </summary>
                                      <p className="mt-1.5">
                                        Mã nguồn: <code>{visit.place.id}</code> · Toạ độ{" "}
                                        {visit.place.latitude.toFixed(4)},{" "}
                                        {visit.place.longitude.toFixed(4)} · Giấy phép:{" "}
                                        {visit.place.licenses.join(", ")}.
                                      </p>
                                    </details>
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </article>
                    );
                  })}
                </div>
              ) : null}
            </div>
          ) : null}

          {/* TAB 3: TRANSPORTATION EXPERIENCE */}
          {activeTab === "transport" ? (
            <div className="v2j-panel-enter grid gap-6" data-v2j-panel="transport">
              <section className="v2j-dossier-card">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="v2j-eyebrow v2j-eyebrow--sage">
                      Phương tiện khứ hồi & chuyển tiếp
                    </p>
                    <h2 className="v2j-serif mt-2 text-3xl">So sánh phương án di chuyển</h2>
                  </div>
                  <span className="v2j-pill v2j-pill--discovery">DEMO — NOT VALID FOR TRAVEL</span>
                </div>

                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  <div className="v2j-field">
                    <label htmlFor="ws-origin">Điểm xuất phát</label>
                    <select
                      id="ws-origin"
                      value={prefs.origin ?? "SGN"}
                      disabled={mutating}
                      data-v2j-origin-select
                      onChange={(e) =>
                        void mutateWorkspace(
                          { origin: e.target.value },
                          `Đã đổi điểm xuất phát sang ${ORIGIN_VI[e.target.value] ?? e.target.value} và tính lại lịch trình.`,
                        )
                      }
                    >
                      <option value="SGN">TP. Hồ Chí Minh (SGN)</option>
                      <option value="HAN">Hà Nội (HAN)</option>
                      <option value="DAD">Đà Nẵng (DAD)</option>
                    </select>
                  </div>
                  <div className="v2j-field">
                    <label htmlFor="ws-mobility">Di chuyển nội vùng tại điểm đến</label>
                    <select
                      id="ws-mobility"
                      value={prefs.mobility}
                      disabled={mutating}
                      data-v2j-mobility-select
                      onChange={(e) =>
                        void mutateWorkspace(
                          { mobility: e.target.value },
                          `Đã đổi phương tiện nội vùng sang ${e.target.value === "minibus" ? "Xe 8 chỗ / Minibus" : "Xe 4 chỗ riêng"}.`,
                        )
                      }
                    >
                      <option value="car">Xe 4 chỗ riêng (ước tính)</option>
                      <option value="minibus">Xe 8 chỗ / Minibus (ước tính)</option>
                    </select>
                  </div>
                </div>

                <div className="v2j-transport-grid mt-6">
                  {canvas.transport_options.map((opt) => {
                    const isSelected = canvas.selected_transport?.id === opt.id;
                    return (
                      <div
                        key={opt.id}
                        className="v2j-transport-option"
                        data-selected={isSelected}
                        data-v2j-transport-option={opt.mode}
                      >
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <TrainFront className="size-4 text-[var(--v2j-gold)]" aria-hidden="true" />
                            <span className="font-semibold text-[var(--v2j-ink)]">
                              {MODE_VI[opt.mode] ?? opt.mode} · {opt.carrier}
                            </span>
                            {isSelected ? (
                              <span className="v2j-pill v2j-pill--pilot">Đang chọn</span>
                            ) : null}
                          </div>
                          <p className="mt-2 text-xs text-[var(--v2j-ink-muted)]">
                            Chặng: <strong>{opt.origin_hub}</strong> →{" "}
                            <strong>{opt.destination_hub}</strong> · Khởi hành mô phỏng:{" "}
                            <strong>{opt.departure.slice(11, 16)}</strong> → Đến:{" "}
                            <strong>{opt.arrival.slice(11, 16)}</strong>
                          </p>
                          <p className="mt-1 text-xs text-[var(--v2j-ink-muted)]">
                            Thời gian chặng: {formatMinutes(opt.estimated_minutes)} · Tổng cửa-tới-cửa (gồm trung chuyển ước tính):{" "}
                            <strong>{formatMinutes(opt.estimated_door_to_door_minutes)}</strong>
                          </p>
                          <p className="mt-2 text-xs italic text-[#466057]">{opt.explanation}</p>
                        </div>

                        <div className="flex flex-col items-start gap-2 sm:items-end">
                          <div className="text-right">
                            <p className="v2j-serif text-2xl text-[var(--v2j-forest)]">
                              {formatVnd(opt.illustrative_fare_vnd)}
                            </p>
                            <p className="text-[0.7rem] text-[var(--v2j-ink-muted)]">
                              Minh hoạ / khách / 1 chiều · Không đặt vé thật
                            </p>
                          </div>
                          <button
                            type="button"
                            className={isSelected ? "v2j-btn-secondary v2j-btn-sm" : "v2j-btn-primary v2j-btn-sm"}
                            disabled={mutating || isSelected}
                            data-v2j-select-transport={opt.mode}
                            onClick={() =>
                              void mutateWorkspace(
                                { transport_id: opt.id },
                                `Đã chuyển phương tiện sang ${MODE_VI[opt.mode] ?? opt.mode} và cập nhật khung giờ các ngày.`,
                              )
                            }
                          >
                            {isSelected ? "Đang áp dụng" : "Chọn phương án này"}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="v2j-alert mt-6">
                  <strong>Lưu ý minh bạch:</strong> Mọi lịch khởi hành, thời gian cửa-tới-cửa và mức giá di chuyển đều là <em>mạng lưới mô phỏng nội bộ</em> để tính khung giờ khả thi; không phải vé hãng thật, không có tồn kho thực tế và không thu tiền trên ADORA. Khi bạn đổi phương tiện, máy chủ sẽ tự động ghép lại khung giờ ngày đến/ngày về.
                </div>
              </section>
            </div>
          ) : null}

          {/* TAB 4: ACCOMMODATION EXPERIENCE */}
          {activeTab === "accommodation" ? (
            <div className="v2j-panel-enter grid gap-6" data-v2j-panel="accommodation">
              <section className="v2j-dossier-card">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="v2j-eyebrow v2j-eyebrow--sage">
                      Định hướng khu vực lưu trú biên tập
                    </p>
                    <h2 className="v2j-serif mt-2 text-3xl">Gợi ý khu vực nghỉ chân phù hợp</h2>
                  </div>
                  <span className="v2j-pill v2j-pill--discovery">
                    Theo khu vực · Chưa gồm khách sạn
                  </span>
                </div>

                {canvas.accommodation_area ? (
                  <div className="mt-5 border border-[var(--v2j-gold)] bg-[#fdfaf3] p-5">
                    <div className="flex items-center gap-2 text-xs font-bold tracking-[0.12em] uppercase text-[#775924]">
                      <BedDouble className="size-4" aria-hidden="true" />
                      Khu vực ưu tiên cho lịch trình hiện tại
                    </div>
                    <p className="v2j-serif mt-2 text-2xl text-[var(--v2j-ink)]">
                      {canvas.accommodation_area.label}
                    </p>
                    <p className="mt-2 text-sm leading-6 text-[var(--v2j-ink-muted)]">
                      Khu vực này nằm gần trọng tâm địa lý các điểm tham quan đã chọn trong{" "}
                      <strong>{prefs.days ?? 3} ngày</strong> với phương tiện nội vùng{" "}
                      <strong>
                        {prefs.mobility === "minibus" ? "Xe 8 chỗ / Minibus" : "Xe 4 chỗ riêng"}
                      </strong>
                      , giúp hạn chế di chuyển ngược chiều.
                    </p>
                  </div>
                ) : null}

                {cluster && CLUSTER_ACCOMMODATION_ALTS[cluster]?.length ? (
                  <div className="mt-6">
                    <p className="text-xs font-bold tracking-[0.14em] uppercase text-[#466057]">
                      Cân nhắc khu vực theo gu trải nghiệm
                    </p>
                    <ul className="mt-3 grid gap-3">
                      {CLUSTER_ACCOMMODATION_ALTS[cluster].map((note) => (
                        <li
                          key={note}
                          className="flex gap-3 border border-[var(--v2j-hairline)] bg-[var(--v2j-paper)] p-4 text-sm leading-6"
                        >
                          <MapPin className="mt-1 size-4 shrink-0 text-[var(--v2j-gold)]" aria-hidden="true" />
                          <span>{note}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}

                <div className="v2j-alert mt-6">
                  <strong>Giới hạn trung thực:</strong> ADORA hiện cung cấp định hướng khu vực địa lý biên tập cho 3 cụm hỗ trợ và <em>không</em> gợi ý tên khách sạn giả, hạng sao, giá phòng hay tình trạng còn phòng.
                </div>
              </section>

              {schematicPoints.length ? (
                <SchematicRouteMap
                  points={schematicPoints}
                  areaLabel={canvas.accommodation_area?.label}
                />
              ) : null}
            </div>
          ) : null}

          {/* TAB 5: JOURNEY BUDGET EXPERIENCE */}
          {activeTab === "budget" ? (
            <div className="v2j-panel-enter grid gap-6" data-v2j-panel="budget">
              <section className="v2j-dossier-card" data-v2j-budget-breakdown>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="v2j-eyebrow v2j-eyebrow--sage">Phân tách ngân sách minh bạch</p>
                    <h2 className="v2j-serif mt-2 text-3xl">Tổng quan chi phí chuyến đi</h2>
                  </div>
                  <span className="v2j-pill v2j-pill--discovery">
                    Tổng chuyến đi: Chưa biết
                  </span>
                </div>

                <div className="mt-5">
                  <div className="v2j-budget-row">
                    <div>
                      <p className="font-semibold">1. Di chuyển liên tỉnh (Mô phỏng khứ hồi)</p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        {transportPerPersonOneWay !== null
                          ? `${formatVnd(transportPerPersonOneWay)}/khách/chiều × 2 chiều × ${travelers} khách · Không phải vé thật`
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
                        Theo phương tiện{" "}
                        {prefs.mobility === "minibus" ? "Xe 8 chỗ / Minibus" : "Xe 4 chỗ riêng"} và
                        khoảng cách tham chiếu giữa các điểm.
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
                        Chưa kết nối bảng giá phòng khách sạn — không hiển thị là 0 đ.
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-semibold text-[var(--v2j-ink-muted)]">Chưa biết</p>
                    </div>
                  </div>

                  <div className="v2j-budget-row">
                    <div>
                      <p className="font-semibold">4. Vé tham quan & hoạt động</p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        Giá vé vào cửa và lịch mở cửa cần tự xác nhận trực tiếp tại điểm đến.
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-semibold text-[var(--v2j-ink-muted)]">Chưa biết</p>
                    </div>
                  </div>

                  <div className="v2j-budget-row">
                    <div>
                      <p className="font-semibold">5. Ăn uống & chi phí phát sinh khác</p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        Tuỳ chọn thực tế của đoàn — không ước đoán thiếu căn cứ.
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-semibold text-[var(--v2j-ink-muted)]">Chưa biết</p>
                    </div>
                  </div>

                  <div className="v2j-budget-row bg-[var(--v2j-ivory)] px-4">
                    <div>
                      <p className="flex items-center gap-2 font-bold text-[var(--v2j-forest)]">
                        <Wallet className="size-4 text-[var(--v2j-gold)]" aria-hidden="true" />
                        6. Phí dịch vụ ADORA Travel Dossier (Demo)
                      </p>
                      <p className="mt-0.5 text-xs text-[var(--v2j-ink-muted)]">
                        Hạng mục duy nhất do máy chủ ADORA định giá cho bộ Hồ sơ Hành trình PDF mô phỏng — không bao gồm vé di chuyển hay phòng khách sạn.
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="v2j-serif text-2xl font-bold text-[var(--v2j-forest)]">
                        {formatVnd(adoraServiceFeeVnd)}
                      </p>
                      <span className="v2j-pill v2j-pill--pilot mt-1">Thanh toán Demo</span>
                    </div>
                  </div>
                </div>

                {knownTransportSubtotal !== null ? (
                  <div className="mt-5 grid gap-2 border-t border-[var(--v2j-hairline)] pt-4 text-sm sm:grid-cols-2">
                    <div className="v2j-metric">
                      <span className="v2j-metric-label">
                        Tạm tính di chuyển (Đoàn {travelers} khách)
                      </span>
                      <span className="v2j-metric-value">{formatVnd(knownTransportSubtotal)}</span>
                    </div>
                    <div className="v2j-metric">
                      <span className="v2j-metric-label">Bình quân di chuyển / khách (Mô phỏng)</span>
                      <span className="v2j-metric-value">
                        {formatVnd(Math.round(knownTransportSubtotal / Math.max(1, travelers)))}
                      </span>
                    </div>
                  </div>
                ) : null}

                <div className="v2j-alert mt-5">
                  <strong>Vì sao tổng chuyến đi ghi “Chưa biết”?</strong> Vì chi phí lưu trú, vé tham quan và ăn uống chưa có nguồn xác thực. ADORA tuyệt đối không cộng gộp thành một con số giả làm sai lệch kế hoạch tài chính của bạn.
                </div>
              </section>
            </div>
          ) : null}
        </div>

        {/* Right Sticky Dossier Sidebar: Save & Auth Handoff + Quick AI Concierge Resume */}
        <aside className="v2j-sidebar">
          <AuthHandoffCard
            conversation={conversation}
            customer={customer}
            returnTo={`/journey/${conversation.id}`}
            onCustomerChange={(next) => {
              setCustomer(next);
              if (!next) void loadWorkspace();
            }}
            onConversationChange={(updated) => {
              setConversation(updated);
              notifyConversationUpdated();
            }}
          />

          <section className="v2j-dossier-card">
            <p className="v2j-eyebrow v2j-eyebrow--sage">Đồng bộ hai chiều cùng AI</p>
            <p className="mt-2 text-xs leading-6 text-[var(--v2j-ink-muted)]">
              Mọi chỉnh sửa bạn thực hiện tại Workspace (phiên bản <strong>#{conversation.revision}</strong>) đều được ghi nhận ngay cho cuộc trò chuyện AI Concierge tương ứng.
            </p>
            <button
              type="button"
              className="v2j-btn-secondary v2j-btn-sm mt-4 w-full"
              onClick={(e) =>
                openWithContext(e.currentTarget, { conversationId: conversation.id })
              }
            >
              <Sparkles className="size-3.5" aria-hidden="true" />
              Mở lại hội thoại Concierge
            </button>
            <Link
              href="/destinations"
              className="v2j-btn-secondary v2j-btn-sm mt-2 w-full"
            >
              <Compass className="size-3.5" aria-hidden="true" />
              Khám phá thêm điểm đến
            </Link>
          </section>
        </aside>
      </div>
    </div>
  );
}
