"use client";

import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  Clock,
  Compass,
  MapPin,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import "@/components/discover/discover-survey.css";
import { PhotoCredit } from "@/components/media/photo-credit";
import { useConcierge } from "@/components/concierge/concierge-provider";
import {
  EditorialDestinationArt,
  type EditorialMotif,
} from "@/components/journey/editorial-destination-art";
import { GovernedMediaFrame } from "@/components/journey/governed-media-frame";
import { VisitingFacts } from "@/components/journey/visiting-info";
import {
  INITIAL_DESTINATION_PREFERENCES,
  INITIAL_EMOTIONAL_ANSWERS,
  INITIAL_TRAVEL_PROFILE,
  computeBudgetBreakdown,
  coverageBadgeVi,
  formatBudgetVnd,
  type ActivityListResponse,
  type BudgetScope,
  type CompanionType,
  type ComposeJourneyResponse,
  type CompositionConflictReport,
  type DestinationCandidate,
  type DestinationPreferences,
  type DiscoverySurveyView,
  type DurationKind,
  type EmotionalAnswers,
  type MobilityPreference,
  type OriginHub,
  type PaceType,
  type ReviewImportance,
  type SurveyStage,
  type SurveyTaxonomyResponse,
  type TravelProfile,
} from "@/lib/discovery-survey";
import { regionOf } from "@/lib/regions";
import { customerFetch } from "@/lib/customer-session";

const STORAGE_KEY = "adora_active_discovery_survey_id";

/** Kept for the browser, not the tab: a survey promised for days must survive closing the tab. */
function rememberedSurveyId(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY) ?? window.sessionStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function rememberSurveyId(id: string): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, id);
  } catch {
    // Storage blocked: the survey still works in this tab.
  }
}

const CATEGORY_CARD_VISUALS: Record<string, { src: string; alt: string; caption: string }> = {
  mountains_highlands: {
    src: "/images/home/adora-highlands-hero.webp",
    alt: "Cảnh sắc cao nguyên thông xanh Đà Lạt",
    caption: "Cao nguyên",
  },
  forests_parks: {
    src: "/images/home/dalat-pine-trail.webp",
    alt: "Đường mòn rừng thông buổi sớm",
    caption: "Rừng thông",
  },
  resort_relaxation: {
    src: "/images/discover/dalat-lake-dusk.webp",
    alt: "Mặt hồ cao nguyên lúc chiều muộn",
    caption: "Thư giãn",
  },
  traditional_villages: {
    src: "/images/discover/dalat-flower-greenhouse.webp",
    alt: "Không gian canh tác và làng nghề địa phương",
    caption: "Thủ công",
  },
  walking_streets_urban: {
    src: "/images/discover/dalat-night-food.webp",
    alt: "Nhịp sống dạo phố và ẩm thực địa phương buổi tối",
    caption: "Đô thị",
  },
  art_culture: {
    src: "/images/home/highland-coffee-ritual.webp",
    alt: "Không gian thưởng thức văn hóa địa phương",
    caption: "Văn hóa",
  },
};

const STEPS: Array<{ id: SurveyStage; num: string; label: string }> = [
  { id: "emotional", num: "1", label: "Cảm xúc" },
  { id: "preferences", num: "2", label: "Sở thích điểm đến" },
  { id: "profile", num: "3", label: "Thông tin chuyến đi" },
  { id: "recommendations", num: "4", label: "Gợi ý điểm đến" },
  { id: "activities", num: "5", label: "Chọn hoạt động" },
  { id: "composed", num: "6", label: "Hành trình" },
];

const COMPANION_OPTIONS: Array<{ value: CompanionType; label: string; defaultCount: number }> = [
  { value: "solo", label: "Đi một mình", defaultCount: 1 },
  { value: "couple", label: "Cặp đôi", defaultCount: 2 },
  { value: "family", label: "Gia đình", defaultCount: 4 },
  { value: "friends", label: "Nhóm bạn", defaultCount: 4 },
];

const ORIGIN_OPTIONS: Array<{ value: OriginHub; label: string }> = [
  { value: "SGN", label: "TP. Hồ Chí Minh (SGN)" },
  { value: "HAN", label: "Hà Nội (HAN)" },
  { value: "DAD", label: "Đà Nẵng (DAD)" },
  { value: "DLI", label: "Đà Lạt (DLI)" },
];

function motifForCluster(cluster: string): EditorialMotif {
  return regionOf(cluster)?.mood ?? "coastal";
}

export function DiscoverySurveyExperience() {
  const router = useRouter();
  const { setPreferredConversationId, openWithContext } = useConcierge();

  const [taxonomy, setTaxonomy] = useState<SurveyTaxonomyResponse | null>(null);
  const [survey, setSurvey] = useState<DiscoverySurveyView | null>(null);
  const [stage, setStage] = useState<SurveyStage>("emotional");

  const [emotional, setEmotional] = useState<EmotionalAnswers>(INITIAL_EMOTIONAL_ANSWERS);
  const [prefs, setPrefs] = useState<DestinationPreferences>(INITIAL_DESTINATION_PREFERENCES);
  const [profile, setProfile] = useState<TravelProfile>(INITIAL_TRAVEL_PROFILE);
  const [aiConsent, setAiConsent] = useState(false);

  const [activitiesData, setActivitiesData] = useState<ActivityListResponse | null>(null);
  const [selectedActivityIds, setSelectedActivityIds] = useState<string[]>([]);
  const selectedIdsRef = useRef<string[]>([]);
  useEffect(() => {
    selectedIdsRef.current = selectedActivityIds;
  }, [selectedActivityIds]);
  const [activitySearch, setActivitySearch] = useState("");
  const [activityAreaFilter, setActivityAreaFilter] = useState<string>("all");
  const [conflictReport, setConflictReport] = useState<CompositionConflictReport | null>(null);
  const [inspectedDiscoveryOnly, setInspectedDiscoveryOnly] =
    useState<DestinationCandidate | null>(null);

  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const syncFromSurvey = useCallback((view: DiscoverySurveyView) => {
    setSurvey(view);
    setEmotional(view.emotional_answers);
    setPrefs(view.destination_preferences);
    setProfile(view.travel_profile);
    const nextIds = view.selected_activity_ids ?? [];
    selectedIdsRef.current = nextIds;
    setSelectedActivityIds(nextIds);
  }, []);

  const loadActivities = useCallback(async (surveyId: string) => {
    const res = await customerFetch(
      `/api/customer/discovery-survey?action=activities&id=${encodeURIComponent(surveyId)}`,
      { cache: "no-store" },
    );
    if (!res.ok) {
      const err = (await res.json().catch(() => ({}))) as { message?: string };
      throw new Error(err.message ?? "Không thể tải danh sách hoạt động.");
    }
    const payload = (await res.json()) as ActivityListResponse;
    setActivitiesData(payload);
    setSelectedActivityIds(payload.selected_activity_ids ?? []);
  }, []);

  useEffect(() => {
    let active = true;
    async function boot() {
      setLoading(true);
      setErrorMsg(null);
      try {
        const taxRes = await customerFetch("/api/customer/discovery-survey?action=taxonomy", {
          cache: "no-store",
        });
        if (!taxRes.ok) throw new Error("Không thể tải danh mục điểm đến.");
        const taxJson = (await taxRes.json()) as SurveyTaxonomyResponse;
        if (!active) return;
        setTaxonomy(taxJson);

        const existingId = rememberedSurveyId();
        if (existingId) {
          const getRes = await customerFetch(
            `/api/customer/discovery-survey?action=get&id=${encodeURIComponent(existingId)}`,
            { cache: "no-store" },
          );
          if (getRes.ok) {
            const existing = (await getRes.json()) as DiscoverySurveyView;
            if (!active) return;
            syncFromSurvey(existing);
            setStage(existing.stage === "composed" ? "recommendations" : existing.stage);
            if (existing.selected_destination_id && existing.stage === "activities") {
              await loadActivities(existing.id);
            }
            return;
          }
          // Only start over when the survey is really gone, not when it could not be reached.
          if (getRes.status !== 404) {
            const err = (await getRes.json().catch(() => ({}))) as { message?: string };
            throw new Error(err.message ?? "Chưa mở được khảo sát. Vui lòng tải lại trang.");
          }
        }

        // Nothing is stored yet: the survey is created when the visitor submits the first stage.
        setStage("emotional");
      } catch (err) {
        if (active) {
          setErrorMsg(err instanceof Error ? err.message : "Chưa mở được khảo sát. Vui lòng tải lại trang.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void boot();
    return () => {
      active = false;
    };
  }, [loadActivities, syncFromSurvey]);

  const persistStages = useCallback(
    async (nextStage: SurveyStage) => {
      setBusyAction("saving");
      setErrorMsg(null);
      try {
        let surveyId = survey?.id;
        if (!surveyId) {
          const createRes = await customerFetch("/api/customer/discovery-survey?action=create", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ai_consent: false }),
          });
          if (!createRes.ok) throw new Error("Không thể khởi tạo phiên khảo sát mới.");
          const created = (await createRes.json()) as DiscoverySurveyView;
          surveyId = created.id;
          rememberSurveyId(created.id);
          // Keep the id even if saving the answers fails, so a retry does not create another row.
          setSurvey(created);
        }
        const res = await customerFetch(
          `/api/customer/discovery-survey?action=stages&id=${encodeURIComponent(surveyId)}`,
          {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              stage: nextStage,
              emotional_answers: emotional,
              destination_preferences: prefs,
              travel_profile: profile,
            }),
          },
        );
        if (!res.ok) {
          const err = (await res.json().catch(() => ({}))) as { message?: string };
          throw new Error(err.message ?? "Không thể lưu câu trả lời khảo sát.");
        }
        const updated = (await res.json()) as DiscoverySurveyView;
        syncFromSurvey(updated);
        setStage(nextStage);
        if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Lỗi lưu tiến trình khảo sát.");
      } finally {
        setBusyAction(null);
      }
    },
    [emotional, prefs, profile, survey, syncFromSurvey],
  );

  const handleCompleteSurvey = useCallback(async () => {
    if (!survey) return;
    setBusyAction("completing");
    setErrorMsg(null);
    setInspectedDiscoveryOnly(null);
    try {
      const res = await customerFetch(
        `/api/customer/discovery-survey?action=complete&id=${encodeURIComponent(survey.id)}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            ai_consent: aiConsent,
            emotional_answers: emotional,
            destination_preferences: prefs,
            travel_profile: profile,
          }),
        },
      );
      if (!res.ok) {
        const err = (await res.json().catch(() => ({}))) as { message?: string };
        throw new Error(err.message ?? "Không thể tổng hợp gợi ý điểm đến.");
      }
      const updated = (await res.json()) as DiscoverySurveyView;
      syncFromSurvey(updated);
      setStage("recommendations");
      if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Lỗi tổng hợp gợi ý điểm đến.");
    } finally {
      setBusyAction(null);
    }
  }, [aiConsent, emotional, prefs, profile, survey, syncFromSurvey]);

  const handleSelectDestination = useCallback(
    async (candidate: DestinationCandidate) => {
      if (!survey) return;
      if (!candidate.itinerary_ready) {
        setInspectedDiscoveryOnly(candidate);
        return;
      }
      setBusyAction(`select:${candidate.destination_id}`);
      setErrorMsg(null);
      setConflictReport(null);
      setInspectedDiscoveryOnly(null);
      try {
        const res = await customerFetch(
          `/api/customer/discovery-survey?action=select-destination&id=${encodeURIComponent(survey.id)}`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ destination_id: candidate.destination_id }),
          },
        );
        if (!res.ok) {
          const err = (await res.json().catch(() => ({}))) as { message?: string };
          throw new Error(err.message ?? "Không thể chọn điểm đến này.");
        }
        const updated = (await res.json()) as DiscoverySurveyView;
        syncFromSurvey(updated);
        await loadActivities(updated.id);
        setActivitySearch("");
        setActivityAreaFilter("all");
        setStage("activities");
        if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Lỗi chọn điểm đến.");
      } finally {
        setBusyAction(null);
      }
    },
    [loadActivities, survey, syncFromSurvey],
  );

  const toggleActivity = useCallback(
    async (entityId: string) => {
      if (!survey) return;
      const current = selectedIdsRef.current;
      const next = current.includes(entityId)
        ? current.filter((id) => id !== entityId)
        : [...current, entityId];
      selectedIdsRef.current = next;
      setSelectedActivityIds(next);
      setConflictReport(null);
      try {
        const res = await customerFetch(
          `/api/customer/discovery-survey?action=select-activities&id=${encodeURIComponent(survey.id)}`,
          {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ activity_ids: next }),
          },
        );
        if (res.ok) {
          const updated = (await res.json()) as DiscoverySurveyView;
          setSurvey(updated);
        }
      } catch {
        // Optimistic state retained; validated strictly on confirmation
      }
    },
    [survey],
  );

  const handleConfirmAndCompose = useCallback(
    async (overrides?: { override_days?: number; override_pace?: PaceType }) => {
      if (!survey) return;
      if (selectedActivityIds.length === 0) {
        setErrorMsg("Chọn ít nhất 1 hoạt động trước khi tạo lịch trình.");
        return;
      }
      setBusyAction("composing");
      setErrorMsg(null);
      setConflictReport(null);
      try {
        // Ensure latest selected IDs are persisted first
        const persisted = await customerFetch(
          `/api/customer/discovery-survey?action=select-activities&id=${encodeURIComponent(survey.id)}`,
          {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ activity_ids: selectedActivityIds }),
          },
        );
        if (!persisted.ok) {
          const err = (await persisted.json().catch(() => ({}))) as { message?: string };
          throw new Error(err.message ?? "Chưa lưu được các hoạt động bạn chọn.");
        }

        const res = await customerFetch(
          `/api/customer/discovery-survey?action=confirm-and-compose&id=${encodeURIComponent(survey.id)}`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              confirm_selections: true,
              ai_consent: aiConsent,
              override_days: overrides?.override_days ?? null,
              override_pace: overrides?.override_pace ?? null,
            }),
          },
        );

        if (res.status === 409) {
          const body = (await res.json().catch(() => ({}))) as {
            detail?: CompositionConflictReport;
            message?: string;
          };
          if (body.detail && typeof body.detail === "object" && "has_conflict" in body.detail) {
            setConflictReport(body.detail);
          } else {
            setErrorMsg(body.message ?? "Số hoạt động đã chọn vượt quá thời gian hiện có.");
          }
          return;
        }
        if (!res.ok) {
          const err = (await res.json().catch(() => ({}))) as { message?: string };
          throw new Error(err.message ?? "Chưa tạo được lịch trình từ lựa chọn của bạn.");
        }

        const composed = (await res.json()) as ComposeJourneyResponse;
        syncFromSurvey(composed.survey);
        setPreferredConversationId(composed.conversation_id);
        router.push(`/journey/${composed.conversation_id}`);
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Chưa tạo được lịch trình.");
      } finally {
        setBusyAction(null);
      }
    },
    [aiConsent, router, selectedActivityIds, setPreferredConversationId, survey, syncFromSurvey],
  );

  const handleRestartSurvey = useCallback(async () => {
    setBusyAction("restarting");
    setErrorMsg(null);
    setConflictReport(null);
    setInspectedDiscoveryOnly(null);
    try {
      const res = await customerFetch("/api/customer/discovery-survey?action=create", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ai_consent: false }),
      });
      if (!res.ok) throw new Error("Không thể tạo phiên khảo sát mới.");
      const created = (await res.json()) as DiscoverySurveyView;
      rememberSurveyId(created.id);
      syncFromSurvey(created);
      setActivitiesData(null);
      setStage("emotional");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Không thể làm mới khảo sát.");
    } finally {
      setBusyAction(null);
    }
  }, [syncFromSurvey]);

  const budgetBreakdown = useMemo(
    () =>
      computeBudgetBreakdown(profile.total_budget_vnd, profile.budget_scope, profile.travelers),
    [profile.budget_scope, profile.total_budget_vnd, profile.travelers],
  );

  const filteredActivities = useMemo(() => {
    if (!activitiesData) return [];
    const q = activitySearch.trim().toLowerCase();
    return activitiesData.activities.filter((act) => {
      if (activityAreaFilter !== "all" && act.area !== activityAreaFilter) return false;
      if (!q) return true;
      return (
        act.display_name.toLowerCase().includes(q) ||
        act.source_name.toLowerCase().includes(q) ||
        act.taxonomy.toLowerCase().includes(q)
      );
    });
  }, [activitiesData, activityAreaFilter, activitySearch]);

  const availableAreas = useMemo(() => {
    if (!activitiesData) return [];
    return Array.from(new Set(activitiesData.activities.map((a) => a.area))).sort();
  }, [activitiesData]);

  const selectedActivityObjects = useMemo(() => {
    if (!activitiesData) return [];
    const map = new Map(activitiesData.activities.map((a) => [a.entity_id, a]));
    return selectedActivityIds
      .map((id) => map.get(id))
      .filter((item): item is NonNullable<typeof item> => Boolean(item));
  }, [activitiesData, selectedActivityIds]);

  const estimatedSelectedMinutes = useMemo(() => {
    const visitSum = selectedActivityObjects.reduce((s, a) => s + a.estimated_visit_minutes, 0);
    const transfer = Math.max(0, selectedActivityObjects.length - 1) * 20;
    return visitSum + transfer;
  }, [selectedActivityObjects]);

  const stepIndex = STEPS.findIndex((s) => s.id === stage);

  const toggleTag = (
    field: "mood_tags" | "desired_outcome_tags" | "meaningful_tags",
    code: string,
  ) => {
    setEmotional((prev) => {
      const current = prev[field];
      const next = current.includes(code)
        ? current.filter((c) => c !== code)
        : current.length < 6
          ? [...current, code]
          : current;
      return { ...prev, [field]: next };
    });
  };

  const toggleCategory = (code: string) => {
    setPrefs((prev) => {
      const next = prev.category_codes.includes(code)
        ? prev.category_codes.filter((c) => c !== code)
        : [...prev.category_codes, code];
      return { ...prev, category_codes: next };
    });
  };

  const canJumpToStep = (target: SurveyStage): boolean => {
    if (target === "emotional" || target === "preferences" || target === "profile") return true;
    if (target === "recommendations") return Boolean(survey?.recommendation_snapshot);
    if (target === "activities")
      return Boolean(survey?.selected_destination_id && activitiesData?.itinerary_ready);
    if (target === "composed") return Boolean(survey?.composed_conversation_id);
    return false;
  };

  return (
    <div className="disc-shell" data-discovery-survey-root>
      <section className="disc-hero">
        <div className="adora-container">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <span className="disc-eyebrow">ADORA · Khám phá &amp; Khảo sát</span>
              <h1 className="disc-title">Chọn chuyến đi hợp với bạn.</h1>
              <p className="disc-lead">
                Sáu bước ngắn: chia sẻ sở thích, chọn điểm đến, chọn hoạt động rồi lập lịch trình.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                className="disc-btn-secondary"
                onClick={(e) =>
                  openWithContext(e.currentTarget, {
                    prompt: "Giải thích cách ADORA gợi ý điểm đến từ câu trả lời khảo sát.",
                  })
                }
              >
                <Sparkles className="size-3.5" aria-hidden="true" />
                <span>Hỏi Trợ lý ADORA</span>
              </button>
              <button
                type="button"
                className="disc-btn-secondary"
                onClick={() => void handleRestartSurvey()}
                disabled={busyAction !== null}
                data-survey-restart-btn
              >
                <RefreshCw className="size-3.5" aria-hidden="true" />
                <span>Làm mới khảo sát</span>
              </button>
            </div>
          </div>

          <nav aria-label="Tiến trình khám phá ADORA" className="disc-stepper">
            {STEPS.map((item, idx) => {
              const isCurrent = item.id === stage;
              const isDone = idx < stepIndex;
              const enabled = canJumpToStep(item.id);
              return (
                <button
                  key={item.id}
                  type="button"
                  disabled={!enabled}
                  aria-current={isCurrent ? "step" : undefined}
                  data-state={isCurrent ? "active" : isDone ? "done" : "upcoming"}
                  data-step-id={item.id}
                  className="disc-step-btn"
                  onClick={() => {
                    if (item.id === "composed" && survey?.composed_conversation_id) {
                      router.push(`/journey/${survey.composed_conversation_id}`);
                      return;
                    }
                    setStage(item.id);
                  }}
                >
                  <span className="disc-step-num">Bước {item.num}</span>
                  <span className="disc-step-label">{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>
      </section>

      <div className="adora-container disc-stage">
        {errorMsg ? (
          <div className="disc-alert mb-6 flex items-start gap-3" role="alert">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            <div>{errorMsg}</div>
          </div>
        ) : null}

        {loading || !taxonomy ? (
          <div className="py-16 text-center text-sm text-[var(--adora-text-secondary)]">
            Đang tải khảo sát…
          </div>
        ) : null}

        {/* ================= STAGE A: EMOTIONAL DISCOVERY ================= */}
        {!loading && taxonomy && stage === "emotional" ? (
          <section aria-labelledby="stage-a-heading" data-survey-stage="emotional">
            <div className="disc-section-head">
              <div>
                <span className="disc-eyebrow">Bước 1 · Cảm xúc &amp; nhịp đi</span>
                <h2 id="stage-a-heading" className="disc-h2">
                  Bạn muốn chuyến đi lần này có không khí ra sao?
                </h2>
                <p className="disc-sub">
                  Chọn nhanh các gợi ý hoặc viết vài dòng tự nhiên. ADORA chưa lập lịch trình ở bước
                  này.
                </p>
              </div>
            </div>

            <div className="disc-field-stack">
              <div className="disc-field-block">
                <label htmlFor="mood-text" className="disc-label">
                  1. Tâm trạng hiện tại của bạn ra sao?
                </label>
                <p className="disc-hint">
                  Ví dụ: muốn rời khỏi sự hối hả của thành phố, hoặc đang háo hức khám phá vùng đất mới.
                </p>
                <textarea
                  id="mood-text"
                  rows={2}
                  className="disc-textarea"
                  value={emotional.mood_text}
                  onChange={(e) => setEmotional((p) => ({ ...p, mood_text: e.target.value }))}
                  placeholder="Chia sẻ ngắn gọn tâm trạng của bạn (không bắt buộc nếu đã chọn gợi ý)…"
                />
                <div className="disc-chip-row" role="group" aria-label="Gợi ý tâm trạng">
                  {taxonomy.emotional_suggestions.mood.map((opt) => (
                    <button
                      key={opt.code}
                      type="button"
                      className="disc-chip"
                      aria-pressed={emotional.mood_tags.includes(opt.code)}
                      onClick={() => toggleTag("mood_tags", opt.code)}
                    >
                      {opt.label_vi}
                    </button>
                  ))}
                </div>
              </div>

              <div className="disc-field-block">
                <label htmlFor="outcome-text" className="disc-label">
                  2. Bạn mong muốn mang điều gì về sau chuyến đi này?
                </label>
                <textarea
                  id="outcome-text"
                  rows={2}
                  className="disc-textarea"
                  value={emotional.desired_outcome_text}
                  onChange={(e) =>
                    setEmotional((p) => ({ ...p, desired_outcome_text: e.target.value }))
                  }
                  placeholder="Ví dụ: cảm giác thư thái nhẹ nhàng, hiểu thêm lịch sử văn hóa, hay niềm vui cùng gia đình…"
                />
                <div className="disc-chip-row" role="group" aria-label="Gợi ý kỳ vọng sau chuyến đi">
                  {taxonomy.emotional_suggestions.desired_outcome.map((opt) => (
                    <button
                      key={opt.code}
                      type="button"
                      className="disc-chip"
                      aria-pressed={emotional.desired_outcome_tags.includes(opt.code)}
                      onClick={() => toggleTag("desired_outcome_tags", opt.code)}
                    >
                      {opt.label_vi}
                    </button>
                  ))}
                </div>
              </div>

              <div className="disc-field-block">
                <label htmlFor="meaningful-text" className="disc-label">
                  3. Điều gì sẽ khiến chuyến đi trở nên thực sự đáng nhớ với bạn?
                </label>
                <textarea
                  id="meaningful-text"
                  rows={2}
                  className="disc-textarea"
                  value={emotional.meaningful_text}
                  onChange={(e) =>
                    setEmotional((p) => ({ ...p, meaningful_text: e.target.value }))
                  }
                  placeholder="Ví dụ: lịch trình vừa phải không vội vã, không gian thiên nhiên đẹp để trò chuyện…"
                />
                <div className="disc-chip-row" role="group" aria-label="Gợi ý yếu tố đáng nhớ">
                  {taxonomy.emotional_suggestions.meaningful.map((opt) => (
                    <button
                      key={opt.code}
                      type="button"
                      className="disc-chip"
                      aria-pressed={emotional.meaningful_tags.includes(opt.code)}
                      onClick={() => toggleTag("meaningful_tags", opt.code)}
                    >
                      {opt.label_vi}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <p className="mt-5 text-xs leading-relaxed text-[var(--adora-text-secondary)]">
              {taxonomy.non_therapeutic_notice_vi}
            </p>

            <div className="disc-actions">
              <span className="text-xs text-[var(--adora-text-secondary)]">
                Bản nháp được lưu tự động, không cần đăng nhập trước.
              </span>
              <button
                type="button"
                className="disc-btn-primary"
                disabled={busyAction !== null}
                onClick={() => void persistStages("preferences")}
                data-survey-next-btn
              >
                <span>Tiếp tục chọn trải nghiệm</span>
                <ArrowRight className="size-4" aria-hidden="true" />
              </button>
            </div>
          </section>
        ) : null}

        {/* ================= STAGE B: DESTINATION PREFERENCES ================= */}
        {!loading && taxonomy && stage === "preferences" ? (
          <section aria-labelledby="stage-b-heading" data-survey-stage="preferences">
            <div className="disc-section-head">
              <div>
                <span className="disc-eyebrow">Bước 2 · Sở thích điểm đến</span>
                <h2 id="stage-b-heading" className="disc-h2">
                  Những không gian và trải nghiệm nào thu hút bạn?
                </h2>
                <p className="disc-sub">
                  Chọn một hoặc nhiều danh mục bạn thích.
                </p>
              </div>
              <label className="inline-flex items-center gap-2.5 border border-[var(--adora-hairline)] bg-white px-3.5 py-2 text-xs font-semibold">
                <input
                  type="checkbox"
                  checked={prefs.strict_category_match}
                  onChange={(e) =>
                    setPrefs((p) => ({ ...p, strict_category_match: e.target.checked }))
                  }
                  data-strict-category-toggle
                />
                <span>Chỉ hiện điểm khớp mọi danh mục</span>
              </label>
            </div>

            <div className="disc-cat-grid" role="group" aria-label="Danh mục điểm đến và trải nghiệm">
              {taxonomy.categories.map((cat) => {
                const selected = prefs.category_codes.includes(cat.code);
                const badge = coverageBadgeVi(cat.coverage_status);
                const visual = CATEGORY_CARD_VISUALS[cat.code];
                const isUnavailable = cat.coverage_status === "unavailable_in_current_dataset";
                return (
                  <button
                    key={cat.code}
                    type="button"
                    aria-pressed={selected}
                    data-category-code={cat.code}
                    className={`disc-cat-card${isUnavailable ? " disc-cat-unavailable" : ""}`}
                    onClick={() => toggleCategory(cat.code)}
                  >
                    {visual ? (
                      <div className="disc-cat-media">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img src={visual.src} alt={visual.alt} loading="lazy" />
                        <span className="disc-cat-media-caption">Minh họa · {visual.caption}</span>
                      </div>
                    ) : null}
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-sm font-semibold text-[var(--adora-ink)]">
                        {cat.label_vi}
                      </span>
                      {selected ? (
                        <Check className="size-4 shrink-0 text-[var(--adora-gold)]" aria-hidden="true" />
                      ) : null}
                    </div>
                    <span className="disc-badge" data-tone={badge.tone}>
                      {badge.label}
                    </span>
                    <p className="text-xs leading-relaxed text-[var(--adora-text-secondary)]">
                      {cat.description_vi}
                    </p>
                    <div className="mt-auto pt-2 text-[0.72rem] text-[var(--adora-text-secondary)]">
                      {isUnavailable ? (
                        <span>Chưa có điểm phù hợp</span>
                      ) : (
                        <>
                          <strong>{cat.itinerary_ready_count}</strong> điểm có lịch trình
                          {cat.national_discovery_count > 0 ? (
                            <>
                              {" · "}
                              <strong>{cat.national_discovery_count}</strong> điểm để khám phá
                            </>
                          ) : null}
                        </>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="disc-actions">
              <button
                type="button"
                className="disc-btn-secondary"
                disabled={busyAction !== null}
                onClick={() => void persistStages("emotional")}
              >
                <ArrowLeft className="size-4" aria-hidden="true" />
                <span>Quay lại: Cảm xúc</span>
              </button>
              <button
                type="button"
                className="disc-btn-primary"
                disabled={busyAction !== null}
                onClick={() => void persistStages("profile")}
                data-survey-next-btn
              >
                <span>Tiếp tục: Thông tin chuyến</span>
                <ArrowRight className="size-4" aria-hidden="true" />
              </button>
            </div>
          </section>
        ) : null}

        {/* ================= STAGE C: TRAVEL PROFILE ================= */}
        {!loading && taxonomy && stage === "profile" ? (
          <section aria-labelledby="stage-c-heading" data-survey-stage="profile">
            <div className="disc-section-head">
              <div>
                <span className="disc-eyebrow">Bước 3 · Thông tin chuyến đi</span>
                <h2 id="stage-c-heading" className="disc-h2">
                  Thông tin chuyến đi của bạn
                </h2>
                <p className="disc-sub">
                  Chưa cần chọn điểm đến. ADORA sẽ gợi ý nơi phù hợp sau bước này.
                </p>
              </div>
            </div>

            <div className="disc-profile-grid">
              <div>
                <span className="disc-label">Bạn đồng hành cùng ai?</span>
                <div className="disc-chip-row" role="group" aria-label="Người đồng hành">
                  {COMPANION_OPTIONS.map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      className="disc-chip"
                      aria-pressed={profile.companions === opt.value}
                      data-companion={opt.value}
                      onClick={() =>
                        setProfile((p) => ({
                          ...p,
                          companions: opt.value,
                          travelers: opt.value === "solo" ? 1 : Math.max(2, opt.defaultCount),
                        }))
                      }
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label htmlFor="travelers-count" className="disc-label">
                  Số lượng người tham gia (1–12)
                </label>
                <input
                  id="travelers-count"
                  type="number"
                  min={1}
                  max={12}
                  className="disc-input"
                  value={profile.travelers}
                  onChange={(e) =>
                    setProfile((p) => ({
                      ...p,
                      travelers: Math.max(1, Math.min(12, Number(e.target.value) || 1)),
                    }))
                  }
                />
              </div>

              <div>
                <label htmlFor="departure-origin" className="disc-label">
                  Điểm khởi hành
                </label>
                <select
                  id="departure-origin"
                  className="disc-select"
                  value={profile.departure_origin}
                  onChange={(e) =>
                    setProfile((p) => ({ ...p, departure_origin: e.target.value as OriginHub }))
                  }
                >
                  {ORIGIN_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <span className="disc-label">Thời lượng chuyến đi</span>
                <div className="disc-chip-row" role="group" aria-label="Loại thời lượng">
                  {(
                    [
                      ["half_day", "Nửa ngày"],
                      ["one_day", "1 ngày"],
                      ["multi_day", "Nhiều ngày (2–7 ngày)"],
                    ] as Array<[DurationKind, string]>
                  ).map(([kind, label]) => (
                    <button
                      key={kind}
                      type="button"
                      className="disc-chip"
                      aria-pressed={profile.duration_kind === kind}
                      data-duration-kind={kind}
                      onClick={() =>
                        setProfile((p) => ({
                          ...p,
                          duration_kind: kind,
                          days: kind === "multi_day" ? Math.max(2, p.days) : 1,
                        }))
                      }
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {profile.duration_kind === "multi_day" ? (
                  <div className="mt-3 flex items-center gap-3">
                    <label htmlFor="trip-days" className="text-xs font-semibold">
                      Số ngày:
                    </label>
                    <input
                      id="trip-days"
                      type="number"
                      min={2}
                      max={7}
                      className="disc-input max-w-28"
                      value={profile.days}
                      onChange={(e) =>
                        setProfile((p) => ({
                          ...p,
                          days: Math.max(2, Math.min(7, Number(e.target.value) || 3)),
                        }))
                      }
                    />
                  </div>
                ) : null}
              </div>

              <div>
                <span className="disc-label">Ngày khởi hành</span>
                <div className="flex flex-wrap items-center gap-3">
                  <label className="inline-flex items-center gap-2 text-xs font-medium">
                    <input
                      type="checkbox"
                      checked={profile.flexible_dates}
                      onChange={(e) =>
                        setProfile((p) => ({
                          ...p,
                          flexible_dates: e.target.checked,
                          start_date: e.target.checked ? null : p.start_date,
                        }))
                      }
                    />
                    <span>Linh hoạt ngày đi</span>
                  </label>
                  {!profile.flexible_dates ? (
                    <input
                      type="date"
                      aria-label="Chọn ngày khởi hành cụ thể"
                      className="disc-input max-w-48"
                      value={profile.start_date ?? ""}
                      onChange={(e) =>
                        setProfile((p) => ({ ...p, start_date: e.target.value || null }))
                      }
                    />
                  ) : null}
                </div>
              </div>

              <div>
                <label htmlFor="budget-vnd" className="disc-label">
                  Ngân sách chuyến đi dự kiến (VND)
                </label>
                <div className="mb-2 flex flex-wrap gap-2" role="group" aria-label="Phạm vi ngân sách">
                  {(
                    [
                      ["total_group", "Tổng ngân sách cả nhóm"],
                      ["per_person", "Ngân sách mỗi người"],
                    ] as Array<[BudgetScope, string]>
                  ).map(([scope, label]) => (
                    <button
                      key={scope}
                      type="button"
                      className="disc-chip"
                      aria-pressed={profile.budget_scope === scope}
                      onClick={() => setProfile((p) => ({ ...p, budget_scope: scope }))}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <input
                  id="budget-vnd"
                  type="number"
                  min={100000}
                  step={500000}
                  className="disc-input"
                  value={profile.total_budget_vnd ?? ""}
                  placeholder="Để trống nếu chưa cố định ngân sách"
                  onChange={(e) => {
                    const raw = e.target.value.trim();
                    setProfile((p) => ({
                      ...p,
                      total_budget_vnd: raw ? Number(raw) || null : null,
                    }));
                  }}
                  onBlur={() =>
                    setProfile((p) => ({
                      ...p,
                      total_budget_vnd:
                        p.total_budget_vnd === null
                          ? null
                          : Math.min(500_000_000, Math.max(100_000, Math.round(p.total_budget_vnd))),
                    }))
                  }
                />
                {budgetBreakdown.groupVnd !== null ? (
                  <p className="mt-1.5 text-xs text-[var(--adora-text-secondary)]">
                    Quy đổi: <strong>{formatBudgetVnd(budgetBreakdown.groupVnd)}</strong> cả nhóm ·{" "}
                    <strong>{formatBudgetVnd(budgetBreakdown.perPersonVnd)}</strong> / người.
                  </p>
                ) : null}
              </div>

              <div>
                <span className="disc-label">Nhịp độ & di chuyển</span>
                <div className="disc-chip-row">
                  {(
                    [
                      ["slow", "Chậm rãi (2 điểm/ngày)"],
                      ["balanced", "Cân bằng (3 điểm/ngày)"],
                      ["active", "Năng động (4 điểm/ngày)"],
                    ] as Array<[PaceType, string]>
                  ).map(([pace, label]) => (
                    <button
                      key={pace}
                      type="button"
                      className="disc-chip"
                      aria-pressed={profile.pace === pace}
                      onClick={() => setProfile((p) => ({ ...p, pace }))}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <label className="mt-3 inline-flex items-center gap-2 text-xs font-medium">
                  <input
                    type="checkbox"
                    checked={profile.avoid_flight}
                    onChange={(e) => setProfile((p) => ({ ...p, avoid_flight: e.target.checked }))}
                  />
                  <span>Hạn chế đi máy bay nếu có phương án đường bộ</span>
                </label>
              </div>

              <div>
                <label htmlFor="mobility-pref" className="disc-label">
                  Nhu cầu di chuyển
                </label>
                <select
                  id="mobility-pref"
                  className="disc-select"
                  value={profile.mobility_preferences}
                  onChange={(e) =>
                    setProfile((p) => ({
                      ...p,
                      mobility_preferences: e.target.value as MobilityPreference,
                    }))
                  }
                >
                  <option value="standard">Tiêu chuẩn</option>
                  <option value="low_walking">Ưu tiên ít đi bộ</option>
                  <option value="step_free_preferred">
                    Ưu tiên di chuyển nhẹ (cần kiểm tra tại chỗ)
                  </option>
                </select>
                <p className="mt-1.5 text-xs text-[var(--adora-text-secondary)]">
                  {taxonomy.mobility_data_notice_vi}
                </p>
              </div>

              <div>
                <span className="disc-label">Bạn quan tâm đánh giá đến mức nào?</span>
                <div className="disc-chip-row">
                  {(
                    [
                      ["high", "Rất quan trọng"],
                      ["medium", "Tham khảo vừa phải"],
                      ["low", "Không đặt nặng"],
                    ] as Array<[ReviewImportance, string]>
                  ).map(([lvl, label]) => (
                    <button
                      key={lvl}
                      type="button"
                      className="disc-chip"
                      aria-pressed={profile.review_importance === lvl}
                      onClick={() => setProfile((p) => ({ ...p, review_importance: lvl }))}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <p className="mt-1.5 text-xs text-[var(--adora-text-secondary)]">
                  {taxonomy.review_data_notice_vi}
                </p>
              </div>

              <div className="disc-notice self-end">
                <label className="flex items-start gap-2.5 text-xs font-medium text-[var(--adora-ink)]">
                  <input
                    type="checkbox"
                    checked={aiConsent}
                    onChange={(e) => setAiConsent(e.target.checked)}
                    className="mt-0.5"
                  />
                  <span>
                    Cho phép dịch vụ AI bên ngoài tóm tắt câu trả lời tự do thành sở thích du lịch (nếu tắt, ADORA dùng bộ lọc có sẵn).
                  </span>
                </label>
              </div>
            </div>

            <div className="disc-actions">
              <button
                type="button"
                className="disc-btn-secondary"
                disabled={busyAction !== null}
                onClick={() => void persistStages("preferences")}
              >
                <ArrowLeft className="size-4" aria-hidden="true" />
                <span>Quay lại: Sở thích</span>
              </button>
              <button
                type="button"
                className="disc-btn-primary"
                disabled={busyAction !== null}
                onClick={() => void handleCompleteSurvey()}
                data-survey-complete-btn
              >
                <Compass className="size-4" aria-hidden="true" />
                <span>
                  {busyAction === "completing"
                    ? "Đang tìm điểm đến…"
                    : "Nhận gợi ý điểm đến"}
                </span>
              </button>
            </div>
          </section>
        ) : null}

        {/* ================= STAGE D: PERSONALIZED RECOMMENDATIONS ================= */}
        {!loading && taxonomy && stage === "recommendations" && survey?.recommendation_snapshot ? (
          <section aria-labelledby="stage-d-heading" data-survey-stage="recommendations">
            <div className="disc-section-head">
              <div>
                <span className="disc-eyebrow">Bước 4 · Gợi ý điểm đến</span>
                <h2 id="stage-d-heading" className="disc-h2">
                  Điểm đến phù hợp với hồ sơ của bạn
                </h2>
                <p className="disc-sub">
                  Chọn điểm đến bạn thích, rồi chọn hoạt động ở bước tiếp theo.
                </p>
              </div>
              <button
                type="button"
                className="disc-btn-secondary"
                onClick={() => setStage("profile")}
                data-modify-survey-btn
              >
                Chỉnh sửa khảo sát
              </button>
            </div>

            {survey.ai_interpreted_profile ? (
              <div className="disc-notice mb-8">
                <div className="mb-1 flex flex-wrap items-center gap-2 text-xs font-bold uppercase tracking-[0.08em] text-[var(--adora-ink)]">
                  <span>Tóm tắt định hướng:</span>
                  <span className="disc-badge" data-tone="ready">
                    {survey.ai_interpreted_profile.normalization_source === "gemini"
                      ? "Tóm tắt bởi AI"
                      : "Theo bộ lọc có sẵn"}
                  </span>
                </div>
                <p className="text-sm text-[var(--adora-ink)]">
                  {survey.ai_interpreted_profile.summary_vi}
                </p>
              </div>
            ) : null}

            {/* Empty state when hard constraints yield 0 itinerary-ready candidates */}
            {survey.recommendation_snapshot.candidates.length === 0 ? (
              <div className="disc-alert mb-8" data-recommendations-empty-state>
                <h3 className="font-serif text-xl font-medium">
                  Chưa có điểm đến khớp mọi lựa chọn
                </h3>
                <p className="mt-2 text-sm">
                  {survey.recommendation_snapshot.empty_state_message_vi}
                </p>
                {survey.recommendation_snapshot.filtered_out_reasons.length > 0 ? (
                  <ul className="mt-3 list-disc space-y-1 pl-5 text-xs">
                    {survey.recommendation_snapshot.filtered_out_reasons.map((item) => (
                      <li key={item.destination_id}>
                        <strong>{item.display_name}:</strong> {item.reason_vi}
                      </li>
                    ))}
                  </ul>
                ) : null}
                {survey.recommendation_snapshot.suggested_relaxations.length > 0 ? (
                  <div className="mt-4">
                    <p className="text-xs font-bold uppercase tracking-[0.08em]">Gợi ý điều chỉnh:</p>
                    <ul className="mt-1 list-disc space-y-1 pl-5 text-xs">
                      {survey.recommendation_snapshot.suggested_relaxations.map((s) => (
                        <li key={s}>{s}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                <div className="mt-4 flex flex-wrap gap-3">
                  <button
                    type="button"
                    className="disc-btn-primary"
                    onClick={() => setStage("preferences")}
                  >
                    Điều chỉnh sở thích danh mục
                  </button>
                  <button
                    type="button"
                    className="disc-btn-secondary"
                    onClick={() => setStage("profile")}
                  >
                    Điều chỉnh ngân sách / thời lượng
                  </button>
                </div>
              </div>
            ) : (
              <div className="disc-dest-grid" data-itinerary-ready-candidates>
                {survey.recommendation_snapshot.candidates.map((cand) => (
                  <article
                    key={cand.destination_id}
                    className="disc-dest-card"
                    data-candidate-id={cand.destination_id}
                  >
                    <div className="disc-dest-media">
                      {cand.media.url ? (
                        <GovernedMediaFrame
                          src={cand.media.url}
                          alt={cand.media.alt_text}
                          sizes="(max-width: 860px) 100vw, 50vw"
                          testId={`survey-cand-media-${cand.slug}`}
                          fallback={
                            <EditorialDestinationArt
                              motif={motifForCluster(cand.cluster)}
                              title={cand.display_name}
                              regionLabel={cand.province_name}
                            />
                          }
                        />
                      ) : (
                        <EditorialDestinationArt
                          motif={motifForCluster(cand.cluster)}
                          title={cand.display_name}
                          regionLabel={cand.province_name}
                        />
                      )}
                    </div>
                    <div className="disc-dest-body">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="disc-badge" data-tone="ready">
                          Có thể lập lịch trình · {cand.activity_count} điểm tham quan
                        </span>
                        <span className="text-xs font-bold tracking-[0.08em] text-[var(--adora-gold)]">
                          {cand.fit_label_vi ??
                            (cand.match_score >= 85
                              ? "Rất phù hợp"
                              : cand.match_score >= 70
                                ? "Phù hợp cao"
                                : "Phù hợp")}
                        </span>
                      </div>
                      <div>
                        <h3 className="font-serif text-2xl font-medium">{cand.display_name}</h3>
                        <p className="mt-1 text-sm text-[var(--adora-text-secondary)]">
                          {cand.tagline}
                        </p>
                      </div>
                      <ul className="space-y-1.5 text-xs leading-relaxed text-[var(--adora-ink)]">
                        {cand.match_reasons.map((r) => (
                          <li key={r} className="flex items-start gap-2">
                            <Check className="mt-0.5 size-3.5 shrink-0 text-[var(--adora-gold)]" />
                            <span>{r}</span>
                          </li>
                        ))}
                      </ul>
                      <div className="border-t border-[var(--adora-hairline)] pt-3 text-xs text-[var(--adora-text-secondary)]">
                        <div>
                          Ước tính di chuyển & nội vùng (mô phỏng):{" "}
                          <strong className="text-[var(--adora-ink)]">
                            {formatBudgetVnd(cand.estimated_travel_subtotal_group_vnd)}
                          </strong>{" "}
                          cả nhóm
                        </div>
                        <div className="mt-1">
                          Thời lượng gợi ý: {cand.recommended_days_min ?? 2}–
                          {cand.recommended_days_max ?? 5} ngày
                        </div>
                      </div>
                      <p className="text-[0.72rem] leading-snug text-[var(--adora-text-secondary)]">
                        {cand.data_limitations[0]}
                      </p>
                      <div className="mt-auto pt-2">
                        <button
                          type="button"
                          className="disc-btn-primary w-full"
                          disabled={busyAction !== null}
                          onClick={() => void handleSelectDestination(cand)}
                          data-select-destination-btn={cand.destination_id}
                        >
                          <span>
                            {busyAction === `select:${cand.destination_id}`
                              ? "Đang tải hoạt động…"
                              : `Chọn ${cand.display_name} & Xem hoạt động`}
                          </span>
                          <ArrowRight className="size-4" aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}

            {/* Discovery-only nationwide highlights (explicitly distinguished) */}
            {survey.recommendation_snapshot.discovery_only_highlights.length > 0 ? (
              <div className="mt-12 border-t border-[var(--adora-hairline)] pt-8">
                <span className="disc-eyebrow">Gợi ý khám phá thêm</span>
                <h3 className="font-serif text-xl font-medium">
                  Các điểm đến khác trên cả nước
                </h3>
                <p className="mt-1 mb-5 text-xs text-[var(--adora-text-secondary)]">
                  Các điểm này chưa có lịch trình theo ngày.
                </p>
                <div className="disc-dest-grid">
                  {survey.recommendation_snapshot.discovery_only_highlights.map((item) => (
                    <article
                      key={item.destination_id}
                      className="disc-dest-card"
                      data-discovery-only-id={item.destination_id}
                    >
                      <div className="disc-dest-body">
                        <span className="disc-badge" data-tone="discovery">
                          Chỉ để khám phá
                        </span>
                        <h4 className="font-serif text-xl font-medium">{item.display_name}</h4>
                        <p className="text-xs leading-relaxed text-[var(--adora-text-secondary)]">
                          {item.tagline}
                        </p>
                        <p className="text-[0.72rem] text-[var(--adora-text-secondary)]">
                          {item.data_limitations[0]}
                        </p>
                        <button
                          type="button"
                          className="disc-btn-secondary mt-auto"
                          onClick={() => setInspectedDiscoveryOnly(item)}
                        >
                          Xem giới hạn
                        </button>
                      </div>
                    </article>
                  ))}
                </div>
              </div>
            ) : null}

            {inspectedDiscoveryOnly ? (
              <div className="disc-notice mt-6" role="status" data-discovery-only-notice>
                <strong className="block text-sm text-[var(--adora-ink)]">
                  {inspectedDiscoveryOnly.display_name} — Chỉ để khám phá
                </strong>
                <p className="mt-1 text-xs">
                  {inspectedDiscoveryOnly.data_limitations.join(" ")} Nguồn:{" "}
                  {inspectedDiscoveryOnly.provenance_summary}.
                </p>
              </div>
            ) : null}
          </section>
        ) : null}

        {/* ================= STAGE E: CUSTOMER ACTIVITY SELECTION ================= */}
        {!loading && taxonomy && stage === "activities" && activitiesData ? (
          <section aria-labelledby="stage-e-heading" data-survey-stage="activities">
            <div className="disc-section-head">
              <div>
                <span className="disc-eyebrow">Bước 5 · Chọn hoạt động</span>
                <h2 id="stage-e-heading" className="disc-h2">
                  Chọn các điểm tham quan & hoạt động tại {activitiesData.destination_name}
                </h2>
                <p className="disc-sub">
                  Chọn những điểm bạn muốn đi. ADORA chỉ lập lịch sau khi bạn xác nhận.
                </p>
              </div>
              <button
                type="button"
                className="disc-btn-secondary"
                onClick={() => setStage("recommendations")}
              >
                <ArrowLeft className="size-4" aria-hidden="true" />
                <span>Đổi điểm đến</span>
              </button>
            </div>

            {conflictReport?.has_conflict ? (
              <div className="disc-alert mb-6" role="alert" data-composition-conflict-banner>
                <div className="font-semibold">{conflictReport.message_vi}</div>
                <div className="mt-3 flex flex-wrap gap-2">
                  {conflictReport.alternatives.map((alt) => (
                    <button
                      key={`${alt.action}-${alt.suggested_days ?? alt.suggested_pace ?? alt.keep_count ?? ""}`}
                      type="button"
                      className="disc-btn-secondary bg-white"
                      onClick={() => {
                        if (alt.action === "extend_days" && alt.suggested_days) {
                          void handleConfirmAndCompose({ override_days: alt.suggested_days });
                        } else if (alt.action === "switch_pace_active") {
                          void handleConfirmAndCompose({
                            override_pace: alt.suggested_pace ?? "active",
                          });
                        } else if (alt.action === "trim_selection" && alt.keep_activity_ids) {
                          const keep = new Set(alt.keep_activity_ids);
                          setSelectedActivityIds((prev) => prev.filter((id) => keep.has(id)));
                          setConflictReport(null);
                        }
                      }}
                    >
                      {alt.label_vi}
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            <div className="disc-act-layout">
              <div>
                <div className="mb-4 flex flex-wrap items-center gap-3">
                  <div className="relative flex-1 min-w-52">
                    <Search
                      className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 opacity-50"
                      aria-hidden="true"
                    />
                    <input
                      type="search"
                      className="disc-input disc-input-search"
                      placeholder="Tìm theo tên điểm tham quan hoặc loại hình…"
                      value={activitySearch}
                      onChange={(e) => setActivitySearch(e.target.value)}
                    />
                  </div>
                  {availableAreas.length > 1 ? (
                    <select
                      aria-label="Lọc theo khu vực"
                      className="disc-select max-w-48"
                      value={activityAreaFilter}
                      onChange={(e) => setActivityAreaFilter(e.target.value)}
                    >
                      <option value="all">Tất cả khu vực</option>
                      {availableAreas.map((area) => (
                        <option key={area} value={area}>
                          Khu vực: {area}
                        </option>
                      ))}
                    </select>
                  ) : null}
                </div>

                <div className="mb-3 text-xs text-[var(--adora-text-secondary)]">
                  Thời lượng tham quan là ước tính. Giá vé và giờ mở cửa có thể thay đổi, hãy hỏi lại
                  trước khi đi.
                </div>

                <div className="grid gap-3" data-eligible-activities-list>
                  {filteredActivities.slice(0, 48).map((act) => {
                    const isSelected = selectedActivityIds.includes(act.entity_id);
                    return (
                      <div
                        key={act.entity_id}
                        className="disc-act-row"
                        data-selected={isSelected ? "true" : "false"}
                        data-activity-id={act.entity_id}
                      >
                        {act.media_url ? (
                          // eslint-disable-next-line @next/next/no-img-element -- already resized by the media service
                          <img
                            src={act.media_url}
                            alt={act.media_alt || act.display_name}
                            width={112}
                            height={84}
                            loading="lazy"
                            decoding="async"
                            className="disc-act-photo"
                          />
                        ) : null}
                        <div className="min-w-0 flex-1 space-y-1.5">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-medium text-[var(--adora-ink)]">
                              {act.display_name}
                            </span>
                            <span className="text-[0.72rem] font-medium text-[var(--adora-gold)]">
                              {act.taxonomy_label_vi || act.taxonomy}
                            </span>
                          </div>
                          {act.editorial_note ? (
                            <p className="text-xs text-[var(--adora-text-secondary)]">
                              {act.editorial_note}
                            </p>
                          ) : null}
                          <div className="flex flex-wrap items-center gap-3 text-[0.74rem] text-[var(--adora-text-secondary)]">
                            <span className="inline-flex items-center gap-1">
                              <Clock className="size-3.5" aria-hidden="true" />
                              Khoảng {act.estimated_visit_minutes} phút
                            </span>
                            <span className="inline-flex items-center gap-1">
                              <MapPin className="size-3.5" aria-hidden="true" />
                              {act.area_label_vi || act.area}
                            </span>
                          </div>
                          <VisitingFacts info={act.visiting} />
                          <PhotoCredit
                            text={act.media_credit}
                            sourceUrl={act.media_source_url}
                            licenseUrl={act.media_license_url}
                            className="text-[11px] text-[var(--adora-text-secondary)]"
                          />
                        </div>
                        <button
                          type="button"
                          className={isSelected ? "disc-btn-primary" : "disc-btn-secondary"}
                          aria-pressed={isSelected}
                          data-toggle-activity-btn={act.entity_id}
                          onClick={() => void toggleActivity(act.entity_id)}
                        >
                          {isSelected ? (
                            <>
                              <Check className="size-3.5" aria-hidden="true" />
                              <span>Đã chọn</span>
                            </>
                          ) : (
                            <span>Chọn</span>
                          )}
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>

              <aside className="disc-summary-panel" aria-label="Danh sách hoạt động bạn đã chọn">
                <span className="disc-eyebrow">Lựa chọn của bạn</span>
                <h3 className="font-serif text-xl font-medium">
                  {activitiesData.destination_name}
                </h3>
                <p className="mt-1 text-xs text-[var(--adora-text-secondary)]">
                  {profile.duration_kind === "half_day" ? (
                    <>
                      Khung <strong>Nửa ngày (tối đa 4 giờ)</strong> · Đã chọn{" "}
                      <strong>{selectedActivityIds.length}</strong> điểm (~
                      <strong>{estimatedSelectedMinutes}</strong> / {activitiesData.available_visit_minutes}{" "}
                      phút)
                    </>
                  ) : (
                    <>
                      Đã chọn <strong>{selectedActivityIds.length}</strong> / tối đa gợi ý{" "}
                      <strong>{activitiesData.max_recommended_activities}</strong> điểm · ~
                      <strong>{estimatedSelectedMinutes}</strong> / {activitiesData.available_visit_minutes}{" "}
                      phút
                    </>
                  )}
                </p>

                {selectedActivityObjects.length === 0 ? (
                  <p className="mt-4 border-t border-[var(--adora-hairline)] pt-4 text-xs text-[var(--adora-text-secondary)]">
                    Chọn điểm bạn muốn ghé từ danh sách để tạo lịch trình.
                  </p>
                ) : (
                  <ul className="mt-4 space-y-2 border-t border-[var(--adora-hairline)] pt-4">
                    {selectedActivityObjects.map((act) => (
                      <li
                        key={act.entity_id}
                        className="flex items-center justify-between gap-2 text-xs"
                      >
                        <span className="truncate font-medium">{act.display_name}</span>
                        <button
                          type="button"
                          aria-label={`Bỏ chọn ${act.display_name}`}
                          className="p-1 text-[var(--adora-text-secondary)] hover:text-[var(--adora-ink)]"
                          onClick={() => void toggleActivity(act.entity_id)}
                        >
                          <Trash2 className="size-3.5" aria-hidden="true" />
                        </button>
                      </li>
                    ))}
                  </ul>
                )}

                <div className="mt-5 border-t border-[var(--adora-hairline)] pt-4">
                  <button
                    type="button"
                    className="disc-btn-primary w-full"
                    disabled={selectedActivityIds.length === 0 || busyAction !== null}
                    onClick={() => void handleConfirmAndCompose()}
                    data-confirm-compose-btn
                  >
                    <span>
                      {busyAction === "composing"
                        ? "Đang lập lịch trình…"
                        : "Tạo lịch trình"}
                    </span>
                    <ArrowRight className="size-4" aria-hidden="true" />
                  </button>
                  <p className="mt-2.5 text-[0.72rem] leading-snug text-[var(--adora-text-secondary)]">
                    {activitiesData.data_limitations[0]}
                  </p>
                </div>
              </aside>
            </div>
          </section>
        ) : null}
      </div>
    </div>
  );
}
