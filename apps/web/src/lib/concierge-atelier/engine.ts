import { PERIOD_LABELS, TRIPS } from "../demo/trips.ts";
import { normalizeText } from "../demo/text.ts";
import type {
  AtelierActivity,
  AtelierCostBreakdown,
  AtelierDay,
  AtelierJourney,
  AtelierState,
  CostLineItem,
  PreferenceFact,
  PreferenceKey,
  RefinementKind,
  RevisionSummary,
} from "./types.ts";

export interface DiscoveryQuestion {
  key: PreferenceKey;
  eyebrow: string;
  title: string;
  hint: string;
  multi?: boolean;
  optional?: boolean;
  choices: { id: string; label: string; detail?: string }[];
}

export const ATELIER_QUESTIONS: readonly DiscoveryQuestion[] = [
  {
    key: "intention",
    eyebrow: "01 · Cảm hứng khởi đầu",
    title: "Bạn muốn chuyến đi có cảm giác gì?",
    hint: "Chọn tối đa 2 cảm hứng.",
    multi: true,
    choices: [
      { id: "calm-nature", label: "Bình yên & thiên nhiên", detail: "Rừng thông, sương sớm, yên tĩnh" },
      { id: "romantic-escape", label: "Lãng mạn hai người", detail: "Đi chậm, ngắm hoàng hôn, riêng tư" },
      { id: "coffee-culture", label: "Cà phê & văn hóa bản địa", detail: "Pha thủ công, nhà kính hoa, phố đêm" },
      { id: "friends-explore", label: "Nhóm bạn khám phá", detail: "Chia sẻ món ngon, đi bộ nhẹ, trò chuyện" },
    ],
  },
  {
    key: "companions",
    eyebrow: "02 · Người đồng hành",
    title: "Bạn dự định đi cùng ai?",
    hint: "Để ước tính chi phí mỗi người. Không cần tuổi hay giới tính.",
    choices: [
      { id: "solo", label: "Một mình", detail: "1 người · linh hoạt" },
      { id: "couple", label: "Hai người", detail: "2 người · không gian ấm cúng" },
      { id: "small-group", label: "Nhóm bạn nhỏ (4 người)", detail: "4 người · chia sẻ chi phí" },
      { id: "family", label: "Gia đình nhỏ (3 người)", detail: "3 người · ít đi bộ dốc" },
    ],
  },
  {
    key: "destination",
    eyebrow: "03 · Điểm đến",
    title: "Bạn muốn đi đâu?",
    hint: "Lịch trình mẫu hiện dành cho Đà Lạt; nơi khác được ghi chú lại.",
    choices: [
      { id: "da-lat", label: "Đà Lạt — Cao nguyên sương sớm", detail: "Có lịch trình mẫu" },
      { id: "suggest-highland", label: "Gợi ý vùng cao nguyên yên tĩnh", detail: "Gợi ý Đà Lạt" },
      { id: "other-note", label: "Nơi khác (ghi chú lại)", detail: "Chưa có lịch trình mẫu" },
    ],
  },
  {
    key: "duration",
    eyebrow: "04 · Thời lượng & nhịp đi",
    title: "Bạn có mấy ngày?",
    hint: "Chọn khung gần nhất.",
    choices: [
      { id: "2", label: "2 ngày cuối tuần", detail: "Gọn, tập trung điểm nổi bật" },
      { id: "3", label: "3 ngày đi chậm", detail: "Thong thả giữa các buổi" },
    ],
  },
  {
    key: "budget",
    eyebrow: "05 · Ngân sách dự kiến",
    title: "Bạn định chi khoảng bao nhiêu?",
    hint: "Chi phí tham khảo, không phải báo giá.",
    choices: [
      { id: "lean", label: "Tinh gọn · ~3–4 triệu / chuyến", detail: "Homestay, món địa phương" },
      { id: "balanced", label: "Cân bằng · ~5–7 triệu / chuyến", detail: "Chỗ ở yên tĩnh, trải nghiệm chọn lọc" },
      { id: "curated", label: "Tuyển chọn · ~9–12 triệu / chuyến", detail: "Chỗ ở riêng tư, xe riêng" },
    ],
  },
  {
    key: "accessibility",
    eyebrow: "06 · Lưu ý di chuyển (tùy chọn)",
    title: "Bạn cần lưu ý gì khi di chuyển?",
    hint: "Có thể bỏ qua. Không cần chia sẻ thông tin y tế.",
    optional: true,
    choices: [
      { id: "no-extra", label: "Không cần lưu ý thêm" },
      { id: "gentle-walk", label: "Ưu tiên đường bằng, hạn chế leo dốc" },
      { id: "late-morning", label: "Bắt đầu sau 8:30" },
    ],
  },
];

export const REFINEMENT_OPTIONS: readonly {
  id: RefinementKind;
  label: string;
  prompt: string;
}[] = [
  {
    id: "slower-pace",
    label: "Đi thong thả hơn",
    prompt: "Làm lịch trình thư thả hơn, bớt điểm dừng.",
  },
  {
    id: "lower-budget",
    label: "Giảm ngân sách ước tính",
    prompt: "Giảm ngân sách xuống mức tiết kiệm hơn.",
  },
  {
    id: "toggle-duration",
    label: "Đổi thời lượng (2 ↔ 3 ngày)",
    prompt: "Đổi số ngày giữa 2 ngày và 3 ngày.",
  },
  {
    id: "coffee-culture",
    label: "Ưu tiên cà phê & văn hóa",
    prompt: "Ưu tiên trải nghiệm cà phê thủ công và văn hóa bản địa.",
  },
  {
    id: "group-four",
    label: "Chỉnh cho nhóm 4 người",
    prompt: "Điều chỉnh kế hoạch và chi phí cho nhóm 4 người.",
  },
];

const DAY_IMAGES = [
  { src: "/images/home/highland-coffee-ritual.webp", alt: "Cà phê pha phin bên rừng thông" },
  { src: "/images/discover/dalat-flower-greenhouse.webp", alt: "Những luống hoa dưới mái nhà kính ở Đà Lạt" },
  { src: "/images/home/dalat-pine-trail.webp", alt: "Lối mòn xuyên rừng thông nhìn về mặt hồ phủ sương" },
];

export const initialAtelierState: AtelierState = {
  phase: "invitation",
  stepIndex: 0,
  editingKey: null,
  answers: {
    intention: [],
    companions: null,
    destination: null,
    duration: null,
    budget: null,
    accessibility: null,
  },
  skippedKeys: {},
  confirmedInferences: {},
  messages: [
    {
      id: 1,
      role: "assistant",
      eyebrow: "Trợ lý ADORA",
      text: "Chào bạn. Cùng phác thảo chuyến đi Đà Lạt trong vài bước ngắn. Bạn có thể bỏ qua, sửa hoặc ghi chú thêm bất cứ lúc nào.",
      provenance: "scripted-atelier",
    },
  ],
  freeNotes: [],
  draft: "",
  error: "",
  nextId: 2,
  activeDay: 1,
  mobileView: "conversation",
  lastRevision: null,
  refinements: {
    slowerPace: false,
    lowerBudget: false,
    coffeeCulture: false,
    groupFour: false,
  },
};

export type AtelierAction =
  | { type: "start"; presetIntention?: string }
  | { type: "select_choice"; key: PreferenceKey; value: string }
  | { type: "next_step" }
  | { type: "skip_step" }
  | { type: "go_interpretation" }
  | { type: "edit_preference"; key: PreferenceKey }
  | { type: "confirm_inference"; key: PreferenceKey }
  | { type: "reveal_journey" }
  | { type: "apply_refinement"; kind: RefinementKind }
  | { type: "set_day"; day: number }
  | { type: "set_mobile_view"; view: "conversation" | "canvas" }
  | { type: "draft"; value: string }
  | { type: "submit_text"; text: string }
  | { type: "reset" };

function getInferredCompanionFromIntention(intention: string[]): {
  count: number;
  label: string;
  rationale: string;
} | null {
  const isRomantic = intention.includes("romantic-escape");
  const isFriends = intention.includes("friends-explore");
  // Ambiguous / conflicting intentions: do not invent a traveler count; ask explicitly.
  if (isRomantic && isFriends) return null;
  if (isRomantic) {
    return {
      count: 2,
      label: "Hai người (2 khách)",
      rationale: "Gợi ý theo cảm hứng “Lãng mạn hai người”",
    };
  }
  if (isFriends) {
    return {
      count: 4,
      label: "Nhóm bạn nhỏ (4 khách)",
      rationale: "Gợi ý theo cảm hứng “Nhóm bạn khám phá”",
    };
  }
  return null;
}

function isStepResolvedInForwardFlow(state: AtelierState, key: PreferenceKey): boolean {
  if (state.skippedKeys[key]) return true;
  if (key === "intention") return state.answers.intention.length > 0;
  if (key === "companions") {
    if (state.answers.companions !== null || state.refinements.groupFour) return true;
    return getInferredCompanionFromIntention(state.answers.intention) !== null;
  }
  return state.answers[key] !== null;
}

function findNextUnresolvedStepIndex(state: AtelierState, startIndex: number): number {
  for (let i = Math.max(0, startIndex); i < ATELIER_QUESTIONS.length; i += 1) {
    const q = ATELIER_QUESTIONS[i];
    if (q && !isStepResolvedInForwardFlow(state, q.key)) {
      return i;
    }
  }
  return ATELIER_QUESTIONS.length;
}

export function getTravelerCount(state: AtelierState): number {
  if (state.refinements.groupFour) return 4;
  const comp = state.answers.companions;
  if (comp === "solo") return 1;
  if (comp === "couple") return 2;
  if (comp === "small-group") return 4;
  if (comp === "family") return 3;
  const inferred = getInferredCompanionFromIntention(state.answers.intention);
  if (inferred) return inferred.count;
  return 2;
}

function getChoiceLabel(questionIndex: number, choiceId: string): string | null {
  return (
    ATELIER_QUESTIONS[questionIndex]?.choices.find((c) => c.id === choiceId)?.label ?? null
  );
}

export function deriveInterpretation(state: AtelierState): PreferenceFact[] {
  const { answers, confirmedInferences, refinements } = state;

  const intentionLabels = answers.intention
    .map((id) => getChoiceLabel(0, id))
    .filter((v): v is string => Boolean(v));

  let companionValue: string | null = null;
  let companionProv: PreferenceFact["provenance"] = "missing";
  let companionNote: string | undefined;
  const inferredComp = getInferredCompanionFromIntention(answers.intention);
  if (refinements.groupFour) {
    companionValue = "Nhóm bạn nhỏ (4 người)";
    companionProv = "confirmed";
  } else if (answers.companions) {
    companionValue = getChoiceLabel(1, answers.companions);
    companionProv = "confirmed";
  } else if (inferredComp) {
    companionValue = inferredComp.label;
    companionProv = confirmedInferences.companions ? "confirmed" : "inferred";
    companionNote = inferredComp.rationale;
  }

  let destValue: string | null = null;
  let destProv: PreferenceFact["provenance"] = "missing";
  let destNote: string | undefined;
  if (answers.destination === "da-lat") {
    destValue = "Đà Lạt — Cao nguyên sương sớm";
    destProv = "confirmed";
  } else if (answers.destination === "suggest-highland") {
    destValue = "Đà Lạt (gợi ý cao nguyên yên tĩnh)";
    destProv = confirmedInferences.destination ? "confirmed" : "inferred";
    destNote = "Dựa trên mong muốn đi cao nguyên";
  } else if (answers.destination === "other-note") {
    destValue = "Nơi khác (đã ghi chú — lịch mẫu dùng Đà Lạt)";
    destProv = "confirmed";
  } else {
    destValue = "Đà Lạt (mặc định)";
    destProv = confirmedInferences.destination ? "confirmed" : "inferred";
    destNote = "Chưa chọn điểm đến; tạm dùng Đà Lạt";
  }

  const durationValue =
    answers.duration === "2"
      ? "2 ngày cuối tuần"
      : answers.duration === "3"
        ? "3 ngày đi chậm"
        : "3 ngày đi chậm (tạm tính)";
  const durationProv: PreferenceFact["provenance"] = answers.duration
    ? "confirmed"
    : confirmedInferences.duration
      ? "confirmed"
      : "inferred";

  const effectiveBudget = refinements.lowerBudget ? "lean" : answers.budget;
  const budgetLabel = effectiveBudget ? getChoiceLabel(4, effectiveBudget) : null;

  const accessLabel = answers.accessibility
    ? getChoiceLabel(5, answers.accessibility)
    : null;

  return [
    {
      key: "intention",
      label: "Cảm hứng & nhịp đi",
      value: intentionLabels.length > 0 ? intentionLabels.join(" · ") : null,
      provenance: intentionLabels.length > 0 ? "confirmed" : "missing",
    },
    {
      key: "companions",
      label: "Người đồng hành",
      value: companionValue,
      provenance: companionProv,
      rationale: companionNote,
    },
    {
      key: "destination",
      label: "Điểm đến",
      value: destValue,
      provenance: destProv,
      rationale: destNote,
    },
    {
      key: "duration",
      label: "Thời lượng",
      value: durationValue,
      provenance: durationProv,
      rationale: answers.duration ? undefined : "Tạm chọn 3 ngày cho thong thả",
    },
    {
      key: "budget",
      label: "Khung ngân sách",
      value: budgetLabel,
      provenance: effectiveBudget ? "confirmed" : "missing",
      rationale: effectiveBudget ? undefined : "Chưa chọn, tạm dùng mức Cân bằng",
    },
    {
      key: "accessibility",
      label: "Lưu ý di chuyển (tùy chọn)",
      value: accessLabel,
      provenance: accessLabel ? "confirmed" : "missing",
    },
  ];
}

/**
 * Pure, mathematically consistent VND cost estimator.
 * Guarantees totalVnd === sum(items.amountVnd) and perPersonVnd === Math.round(totalVnd / travelerCount).
 */
export function computeJourneyCost(
  durationDays: number,
  budgetTier: "lean" | "balanced" | "curated",
  travelerCount: number,
  slowerPace: boolean,
): AtelierCostBreakdown {
  const nights = Math.max(1, durationDays - 1);
  const rooms = Math.ceil(travelerCount / 2);

  const nightlyRate =
    budgetTier === "lean" ? 750_000 : budgetTier === "curated" ? 2_400_000 : 1_350_000;
  const transportPerDay =
    budgetTier === "lean" ? 220_000 : budgetTier === "curated" ? 750_000 : 380_000;
  const activityPerPersonPerDay = slowerPace
    ? budgetTier === "lean"
      ? 120_000
      : 180_000
    : budgetTier === "lean"
      ? 180_000
      : budgetTier === "curated"
        ? 360_000
        : 240_000;
  const foodPerPersonPerDay =
    budgetTier === "lean" ? 280_000 : budgetTier === "curated" ? 650_000 : 420_000;

  const accommodation = nights * rooms * nightlyRate;
  const transport = durationDays * transportPerDay;
  const activities = durationDays * travelerCount * activityPerPersonPerDay;
  const food = durationDays * travelerCount * foodPerPersonPerDay;
  const buffer = Math.round((accommodation + transport + activities + food) * 0.08 / 10_000) * 10_000;

  const transportAssumption =
    budgetTier === "curated"
      ? "Xe riêng có tài xế"
      : budgetTier === "lean"
        ? "Xe máy, đi bộ, taxi chặng ngắn"
        : travelerCount >= 4
          ? "Taxi 7 chỗ đi chung"
          : "Taxi hoặc thuê xe";

  const foodAssumption =
    budgetTier === "lean"
      ? "Quán địa phương, bánh căn, cà phê vườn"
      : budgetTier === "curated"
        ? "Nhà hàng chọn lọc, cà phê đặc sản"
        : "Cà phê pha phin, bữa trưa nhẹ, bữa tối ấm";

  const items: CostLineItem[] = [
    {
      category: "accommodation",
      label: `Lưu trú (${nights} đêm · ${rooms} phòng)`,
      amountVnd: accommodation,
      assumption:
        budgetTier === "lean"
          ? "Homestay yên tĩnh ven trung tâm"
          : budgetTier === "curated"
            ? "Villa hoặc resort trong rừng thông"
            : "Chỗ ở nhỏ, yên tĩnh",
    },
    {
      category: "transport",
      label: `Di chuyển nội vùng (${durationDays} ngày${travelerCount >= 4 ? " · chia sẻ nhóm" : ""})`,
      amountVnd: transport,
      assumption: transportAssumption,
    },
    {
      category: "activities",
      label: "Trải nghiệm & phí tham quan",
      amountVnd: activities,
      assumption: slowerPace
        ? "Ít điểm thu phí, ưu tiên không gian mở"
        : budgetTier === "lean"
          ? "Ưu tiên đi bộ và điểm tham quan phí thấp"
          : "Đi bộ rừng thông, nhà kính hoa, trải nghiệm địa phương",
    },
    {
      category: "food",
      label: "Ẩm thực & cà phê",
      amountVnd: food,
      assumption: foodAssumption,
    },
    {
      category: "buffer",
      label: "Dự phòng (~8%)",
      amountVnd: buffer,
      assumption: "Cho thời tiết, đồ ấm, chi phí phát sinh",
    },
  ];

  const totalVnd = items.reduce((sum, item) => sum + item.amountVnd, 0);
  const perPersonVnd = Math.round(totalVnd / Math.max(1, travelerCount));

  return {
    currency: "VND",
    provenance: "illustrative-estimate",
    travelerCount,
    items,
    totalVnd,
    perPersonVnd,
    uncertaintyRange: "±15–20% tùy mùa, cuối tuần và hạng phòng",
    exclusions: [
      "Vé máy bay hoặc xe liên tỉnh đến Đà Lạt",
      "Bảo hiểm du lịch, mua sắm cá nhân",
      "Đặt chỗ, phụ thu lễ Tết",
    ],
  };
}

export function buildAtelierJourney(state: AtelierState): AtelierJourney {
  const durationDays = state.answers.duration === "2" ? 2 : 3;
  const baseTrip = TRIPS.find((t) => t.durationDays === durationDays) ?? TRIPS[0];
  if (!baseTrip) {
    throw new Error("Expected at least one demo trip fixture in TRIPS.");
  }
  const travelerCount = getTravelerCount(state);
  const budgetTier: "lean" | "balanced" | "curated" = state.refinements.lowerBudget
    ? "lean"
    : state.answers.budget ?? "balanced";

  const timeWindows: Record<string, string> = state.refinements.slowerPace
    ? {
        Sáng: state.answers.accessibility === "late-morning" ? "09:00 – 11:30" : "08:00 – 10:30",
        Trưa: "12:00 – 14:30",
        Chiều: "15:30 – 18:00",
        Tối: "19:00 – 21:00",
      }
    : {
        Sáng: state.answers.accessibility === "late-morning" ? "08:45 – 11:15" : "06:30 – 09:30",
        Trưa: "11:45 – 14:00",
        Chiều: "15:00 – 17:30",
        Tối: "18:30 – 20:45",
      };

  const days: AtelierDay[] = baseTrip.days.map((d, idx) => {
    let activities: AtelierActivity[] = d.activities.map((a) => {
      const periodLabel = PERIOD_LABELS[a.period];
      return {
        id: a.id,
        periodLabel,
        timeWindow: timeWindows[periodLabel] ?? "Linh hoạt",
        title: a.title,
        summary: a.summary,
        locationNote: a.locationNote,
        experienceSlug: a.experienceSlug,
      };
    });

    if (budgetTier === "lean") {
      activities = activities.map((act, actIdx) =>
        actIdx === 1
          ? {
              ...act,
              title: `${act.title} (phương án tiết kiệm)`,
              summary: "Đi bộ thong thả qua con dốc yên tĩnh và dừng ở quán địa phương gần nơi ở.",
              locationNote: `${act.locationNote} · Chi phí nhẹ`,
            }
          : act,
      );
    }

    if (state.refinements.slowerPace && activities.length > 2) {
      activities = activities.slice(0, Math.min(3, activities.length - 1));
    }

    if (state.refinements.coffeeCulture && idx === 1 && activities.length > 0) {
      const first = activities[0];
      if (first) {
        activities[0] = {
          ...first,
          title: "Xưởng rang & cà phê thủ công buổi sớm",
          summary: "Thử Arabica Cầu Đất pha phin và trò chuyện với người rang.",
          locationNote: "Xưởng rang nhỏ trên đồi thông",
          experienceSlug: "ca-phe-nho-giot-cao-nguyen",
        };
      }
    }

    if (state.refinements.coffeeCulture && idx === 2 && activities.length > 0) {
      const last = activities[activities.length - 1];
      if (last) {
        activities[activities.length - 1] = {
          ...last,
          title: "Xưởng gốm & trà thảo mộc",
          summary: "Kết thúc với trà atisô ấm và ghé xưởng thủ công nhỏ.",
          locationNote: "Xưởng thủ công trên đồi",
        };
      }
    }

    const mood = DAY_IMAGES[idx % DAY_IMAGES.length] ?? {
      src: baseTrip.cover.src,
      alt: baseTrip.cover.alt,
    };
    return {
      day: d.day,
      title: d.title,
      summary: state.refinements.slowerPace
        ? `${d.summary} (Đã giãn nhịp, thêm thời gian nghỉ giữa ngày.)`
        : d.summary,
      moodImageSrc: mood.src,
      moodImageAlt: mood.alt,
      activities,
    };
  });

  const cost = computeJourneyCost(
    durationDays,
    budgetTier,
    travelerCount,
    state.refinements.slowerPace,
  );

  const appliedRefinements: string[] = [];
  if (state.refinements.slowerPace) appliedRefinements.push("Đi chậm hơn");
  if (state.refinements.lowerBudget) appliedRefinements.push("Ngân sách tiết kiệm");
  if (state.refinements.coffeeCulture) appliedRefinements.push("Ưu tiên cà phê & văn hóa");
  if (state.refinements.groupFour) appliedRefinements.push("Chia sẻ cho nhóm 4 người");

  const paceLabel = state.refinements.slowerPace
    ? "Rất chậm · nhiều thời gian nghỉ"
    : state.refinements.coffeeCulture
      ? "Chậm · nhiều cà phê & bản địa"
      : baseTrip.pace;

  return {
    slug: baseTrip.slug,
    title:
      durationDays === 2
        ? "Đà Lạt 2 ngày thong thả"
        : "Đà Lạt 3 ngày giữa cao nguyên",
    subtitle:
      "Lịch trình mẫu theo lựa chọn của bạn, để hình dung nhịp đi và chi phí.",
    destinationName: "Đà Lạt",
    durationDays,
    paceLabel,
    coverSrc: baseTrip.cover.src,
    coverAlt: baseTrip.cover.alt,
    accommodationAssumption: cost.items[0]?.assumption ?? "Chỗ ở yên tĩnh",
    transportAssumption: cost.items[1]?.assumption ?? "Di chuyển nội vùng linh hoạt",
    days,
    cost,
    appliedRefinements,
    lastRevision: state.lastRevision,
    notes: [...baseTrip.planNotes],
    provenance: "scripted-demo-fixture",
  };
}

function detectRefinementFromText(text: string): RefinementKind | null {
  const n = normalizeText(text);
  const hasNegation =
    /\b(khong|dung|chang|khoi|bo qua|huy|not|dont|don't|no)\b/.test(n) ||
    n.includes("khong muon") ||
    n.includes("dung ");
  if (hasNegation) return null;

  // Whole words only: "14 người" is not "4 người", nor "12 ngày" "2 ngày".
  const has = (...phrases: string[]) => new RegExp(`\\b(?:${phrases.join("|")})\\b`).test(n);
  // Stripping diacritics would turn "Chăm" and "chăm sóc" into "chậm", so read the typed word.
  const slow = /(?<!\p{L})(?:chậm|cham)(?!\p{L})/u.test(text.normalize("NFC").toLowerCase());

  const matches: RefinementKind[] = [];
  if (slow || has("thu tha", "it di", "relax")) {
    matches.push("slower-pace");
  }
  if (has("ngan sach", "tiet kiem", "re hon", "budget")) {
    matches.push("lower-budget");
  }
  if (has("2 ngay", "3 ngay", "them 1 ngay", "them ngay")) {
    matches.push("toggle-duration");
  }
  if (has("ca phe", "van hoa", "coffee")) {
    matches.push("coffee-culture");
  }
  if (has("4 nguoi", "nhom")) {
    matches.push("group-four");
  }
  // Ambiguous / multi-intent requests are preserved verbatim instead of guessing one partial change
  if (matches.length !== 1) return null;
  return matches[0] ?? null;
}

export function atelierReducer(state: AtelierState, action: AtelierAction): AtelierState {
  switch (action.type) {
    case "reset":
      return initialAtelierState;

    case "draft":
      return { ...state, draft: action.value, error: "" };

    case "set_day":
      return { ...state, activeDay: action.day };

    case "set_mobile_view":
      return { ...state, mobileView: action.view };

    case "start": {
      const nextAnswers = action.presetIntention
        ? { ...state.answers, intention: [action.presetIntention] }
        : state.answers;
      const presetLabel = action.presetIntention
        ? getChoiceLabel(0, action.presetIntention)
        : null;
      const inferred = getInferredCompanionFromIntention(nextAnswers.intention);
      const messages = presetLabel
        ? [
            ...state.messages,
            {
              id: state.nextId,
              role: "user" as const,
              eyebrow: "Bạn",
              text: `Muốn chuyến đi theo cảm hứng: ${presetLabel}.`,
              provenance: "user-input" as const,
            },
            {
              id: state.nextId + 1,
              role: "assistant" as const,
              eyebrow: "Trợ lý ADORA",
              text: inferred
                ? `Với cảm hứng “${presetLabel}”, ADORA tạm tính ${inferred.label.toLowerCase()}; bạn có thể sửa ở bước Tóm tắt. Bạn muốn đi đâu?`
                : "Đã ghi nhận cảm hứng. Thêm vài thông tin nữa để phác thảo lịch trình.",
              provenance: "scripted-atelier" as const,
            },
          ]
        : state.messages;

      const candidateState: AtelierState = {
        ...state,
        phase: "discovery",
        answers: nextAnswers,
        messages,
        nextId: presetLabel ? state.nextId + 2 : state.nextId,
        error: "",
      };
      const nextStep = action.presetIntention
        ? findNextUnresolvedStepIndex(candidateState, 1)
        : 0;

      return {
        ...candidateState,
        stepIndex: nextStep >= ATELIER_QUESTIONS.length ? 0 : nextStep,
      };
    }

    case "select_choice": {
      const q = ATELIER_QUESTIONS.find((item) => item.key === action.key);
      if (!q || !q.choices.some((c) => c.id === action.value)) return state;
      const nextSkipped = { ...state.skippedKeys, [action.key]: false };
      if (action.key === "intention") {
        const cur = state.answers.intention;
        const exists = cur.includes(action.value);
        if (!exists && cur.length >= 2) {
          return { ...state, error: "Chọn tối đa 2 cảm hứng." };
        }
        const nextIntention = exists
          ? cur.filter((v) => v !== action.value)
          : [...cur, action.value];
        return {
          ...state,
          answers: { ...state.answers, intention: nextIntention },
          skippedKeys: nextSkipped,
          error: "",
        };
      }
      if (action.key === "companions") {
        return {
          ...state,
          answers: { ...state.answers, companions: action.value },
          skippedKeys: nextSkipped,
          refinements: { ...state.refinements, groupFour: false },
          error: "",
        };
      }
      if (action.key === "duration") {
        const dur = action.value === "2" ? "2" : "3";
        return {
          ...state,
          answers: { ...state.answers, duration: dur },
          skippedKeys: nextSkipped,
          activeDay: 1,
          error: "",
        };
      }
      if (action.key === "budget") {
        const b = action.value as "lean" | "balanced" | "curated";
        return {
          ...state,
          answers: { ...state.answers, budget: b },
          skippedKeys: nextSkipped,
          refinements: { ...state.refinements, lowerBudget: b === "lean" },
          error: "",
        };
      }
      return {
        ...state,
        answers: { ...state.answers, [action.key]: action.value },
        skippedKeys: nextSkipped,
        error: "",
      };
    }

    case "next_step": {
      const q = ATELIER_QUESTIONS[state.stepIndex];
      const userSummary = (() => {
        if (!q) return null;
        if (q.key === "intention") {
          const labels = state.answers.intention
            .map((id) => q.choices.find((c) => c.id === id)?.label)
            .filter(Boolean);
          return labels.length ? labels.join(" · ") : null;
        }
        const val = state.answers[q.key];
        return val ? q.choices.find((c) => c.id === val)?.label ?? null : null;
      })();

      const appended = userSummary
        ? [
            ...state.messages,
            {
              id: state.nextId,
              role: "user" as const,
              eyebrow: "Bạn",
              text: userSummary,
              provenance: "user-input" as const,
            },
          ]
        : state.messages;

      if (state.editingKey) {
        return {
          ...state,
          phase: "interpretation",
          editingKey: null,
          messages: appended,
          nextId: userSummary ? state.nextId + 1 : state.nextId,
          error: "",
        };
      }

      const nextStateForScan: AtelierState = {
        ...state,
        messages: appended,
        nextId: userSummary ? state.nextId + 1 : state.nextId,
        error: "",
      };
      const nextIdx = findNextUnresolvedStepIndex(nextStateForScan, state.stepIndex + 1);

      if (nextIdx >= ATELIER_QUESTIONS.length) {
        return {
          ...nextStateForScan,
          phase: "interpretation",
          messages: [
            ...appended,
            {
              id: nextStateForScan.nextId,
              role: "assistant",
              eyebrow: "Trợ lý ADORA · Tóm tắt lựa chọn",
              text: "ADORA đã tóm tắt lựa chọn của bạn và vài mục tạm giả định ở bảng bên cạnh. Kiểm tra và sửa trước khi xem lịch trình.",
              provenance: "scripted-atelier",
            },
          ],
          nextId: nextStateForScan.nextId + 1,
        };
      }

      return {
        ...nextStateForScan,
        stepIndex: nextIdx,
      };
    }

    case "skip_step": {
      if (state.editingKey) {
        return { ...state, phase: "interpretation", editingKey: null, error: "" };
      }
      const q = ATELIER_QUESTIONS[state.stepIndex];
      const nextSkipped = q ? { ...state.skippedKeys, [q.key]: true } : state.skippedKeys;
      const nextState: AtelierState = { ...state, skippedKeys: nextSkipped, error: "" };
      const nextIdx = findNextUnresolvedStepIndex(nextState, state.stepIndex + 1);
      if (nextIdx >= ATELIER_QUESTIONS.length) {
        return { ...nextState, phase: "interpretation" };
      }
      return { ...nextState, stepIndex: nextIdx };
    }

    case "go_interpretation":
      return { ...state, phase: "interpretation", editingKey: null, error: "" };

    case "edit_preference": {
      const idx = ATELIER_QUESTIONS.findIndex((q) => q.key === action.key);
      if (idx < 0) return state;
      return {
        ...state,
        phase: "discovery",
        stepIndex: idx,
        editingKey: action.key,
        mobileView: "conversation",
        error: "",
      };
    }

    case "confirm_inference":
      return {
        ...state,
        confirmedInferences: { ...state.confirmedInferences, [action.key]: true },
      };

    case "reveal_journey":
      return {
        ...state,
        phase: "reveal",
        activeDay: 1,
        mobileView: "canvas",
        messages: [
          ...state.messages,
          {
            id: state.nextId,
            role: "assistant",
            eyebrow: "Trợ lý ADORA · Lịch trình",
            text: "Lịch trình Đà Lạt và chi phí tham khảo đã sẵn sàng. Bạn có thể xem từng ngày và điều chỉnh ngay bên dưới.",
            provenance: "scripted-atelier",
          },
        ],
        nextId: state.nextId + 1,
        error: "",
      };

    case "apply_refinement": {
      const opt = REFINEMENT_OPTIONS.find((r) => r.id === action.kind);
      const nextRef = { ...state.refinements };
      const nextAnswers = { ...state.answers };
      let reply = "";
      let lastRevision: RevisionSummary;

      if (action.kind === "slower-pace") {
        nextRef.slowerPace = !nextRef.slowerPace;
        reply = nextRef.slowerPace
          ? "Đã giãn nhịp: tối đa 2–3 điểm dừng mỗi ngày, buổi sáng bắt đầu muộn hơn và chi phí trải nghiệm đã cập nhật."
          : "Đã khôi phục số điểm dừng ban đầu.";
        lastRevision = {
          kind: action.kind,
          title: nextRef.slowerPace ? "Đã giãn nhịp đi" : "Đã khôi phục nhịp ban đầu",
          whatChanged: nextRef.slowerPace
            ? "Ít hoạt động hơn mỗi ngày, nghỉ lâu hơn."
            : "Khôi phục đầy đủ các khung giờ.",
          whyChanged: "Để bạn không phải chạy theo lịch.",
          assumptionsChanged: [
            nextRef.slowerPace ? "Khung sáng chuyển sang 08:00–10:30" : "Khung sáng trở về 06:30–09:30",
            "Chi phí trải nghiệm được tính lại theo số điểm dừng",
          ],
        };
      } else if (action.kind === "lower-budget") {
        nextRef.lowerBudget = !nextRef.lowerBudget;
        reply = nextRef.lowerBudget
          ? "Đã chuyển sang mức Tinh gọn: homestay, di chuyển chặng ngắn, món địa phương và điểm dừng tiết kiệm."
          : "Đã trở lại mức Cân bằng.";
        lastRevision = {
          kind: action.kind,
          title: nextRef.lowerBudget ? "Đã chuyển sang mức Tinh gọn" : "Đã trở lại mức Cân bằng",
          whatChanged: nextRef.lowerBudget
            ? "Lưu trú, ăn uống, di chuyển và điểm dừng giữa ngày chuyển sang mức tiết kiệm."
            : "Khôi phục chỗ ở và mức chi Cân bằng.",
          whyChanged: "Để chi phí và lịch trình khớp ngân sách mới.",
          assumptionsChanged: [
            nextRef.lowerBudget ? "Lưu trú: homestay ven trung tâm" : "Lưu trú: chỗ ở nhỏ, yên tĩnh",
            nextRef.lowerBudget ? "Di chuyển: xe máy, đi bộ, taxi ngắn" : "Di chuyển: taxi hoặc thuê xe",
          ],
        };
      } else if (action.kind === "toggle-duration") {
        const nextDur = state.answers.duration === "2" ? "3" : "2";
        nextAnswers.duration = nextDur;
        reply = `Đã đổi sang ${nextDur} ngày (${Number(nextDur) - 1} đêm) và cập nhật lịch trình cùng chi phí.`;
        lastRevision = {
          kind: action.kind,
          title: `Đã đổi sang ${nextDur} ngày`,
          whatChanged: `Phân bổ lại hoạt động cho ${nextDur} ngày và ${Number(nextDur) - 1} đêm lưu trú.`,
          whyChanged: "Số ngày quyết định số đêm phòng, di chuyển và bữa ăn.",
          assumptionsChanged: [`Lưu trú: ${Number(nextDur) - 1} đêm`, `Di chuyển: ${nextDur} ngày`],
        };
      } else if (action.kind === "coffee-culture") {
        nextRef.coffeeCulture = !nextRef.coffeeCulture;
        reply = nextRef.coffeeCulture
          ? "Đã thêm xưởng rang cà phê buổi sớm (Ngày 02) và xưởng gốm & trà thảo mộc (Ngày 03)."
          : "Đã khôi phục các hoạt động thiên nhiên ban đầu.";
        lastRevision = {
          kind: action.kind,
          title: nextRef.coffeeCulture ? "Đã ưu tiên cà phê & văn hóa" : "Đã khôi phục hoạt động thiên nhiên",
          whatChanged: nextRef.coffeeCulture
            ? "Sáng Ngày 02 chuyển sang xưởng rang Arabica Cầu Đất; thêm xưởng gốm và trà."
            : "Các điểm thiên nhiên ban đầu trở lại lịch trình.",
          whyChanged: "Hợp hơn nếu bạn thích cà phê và thủ công địa phương.",
          assumptionsChanged: ["Ngày 02–03 ưu tiên xưởng rang và thủ công"],
        };
      } else {
        nextRef.groupFour = !nextRef.groupFour;
        reply = nextRef.groupFour
          ? "Đã tính lại cho 4 người: 2 phòng và taxi 7 chỗ đi chung."
          : "Đã khôi phục số lượng khách theo lựa chọn ban đầu.";
        lastRevision = {
          kind: action.kind,
          title: nextRef.groupFour ? "Đã chỉnh cho nhóm 4 người" : "Đã khôi phục số khách ban đầu",
          whatChanged: nextRef.groupFour
            ? "4 khách, 2 phòng, đi chung xe 7 chỗ."
            : "Số phòng và chi phí mỗi người theo lựa chọn ban đầu.",
          whyChanged: "Đi 4 người có thể chia tiền phòng và xe.",
          assumptionsChanged: [
            nextRef.groupFour ? "Lưu trú: 2 phòng cho 4 khách" : "Số phòng theo số khách ban đầu",
            nextRef.groupFour ? "Di chuyển: taxi 7 chỗ đi chung" : "Di chuyển như ban đầu",
          ],
        };
      }

      return {
        ...state,
        phase: "refinement",
        answers: nextAnswers,
        refinements: nextRef,
        lastRevision,
        activeDay: 1,
        messages: [
          ...state.messages,
          {
            id: state.nextId,
            role: "user",
            eyebrow: "Bạn · Điều chỉnh",
            text: opt?.prompt ?? action.kind,
            provenance: "user-input",
          },
          {
            id: state.nextId + 1,
            role: "assistant",
            eyebrow: "Trợ lý ADORA · Đã cập nhật",
            text: reply,
            provenance: "scripted-atelier",
          },
        ],
        nextId: state.nextId + 2,
        error: "",
      };
    }

    case "submit_text": {
      const trimmed = action.text.trim();
      if (!trimmed) return state;
      if (trimmed.length > 1000) {
        return { ...state, error: "Ghi chú tối đa 1000 ký tự." };
      }

      // If in reveal/refinement and text clearly matches a deterministic refinement intent:
      if (state.phase === "reveal" || state.phase === "refinement") {
        const matchedRefinement = detectRefinementFromText(trimmed);
        if (matchedRefinement) {
          const updated = atelierReducer(
            { ...state, draft: "" },
            { type: "apply_refinement", kind: matchedRefinement },
          );
          return updated;
        }
      }

      // Honest fallback for unsupported free-text requests (never pretends live AI!)
      return {
        ...state,
        draft: "",
        error: "",
        freeNotes: [...state.freeNotes, trimmed],
        messages: [
          ...state.messages,
          {
            id: state.nextId,
            role: "user",
            eyebrow: "Bạn · Ghi chú",
            text: trimmed,
            provenance: "user-input",
          },
          {
            id: state.nextId + 1,
            role: "assistant",
            eyebrow: "Trợ lý ADORA",
            text: "ADORA đã lưu ghi chú này. Lịch trình mẫu Đà Lạt chưa tự đổi theo yêu cầu tự do; bạn có thể dùng các nút điều chỉnh bên cạnh.",
            provenance: "unsupported-notice",
          },
        ],
        nextId: state.nextId + 2,
      };
    }
  }
}
