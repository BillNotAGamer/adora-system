import type { ApiComponents } from "@adora/api-client";
import type { SmartRequest } from "./smart-travel.ts";

export type ReferenceRequest = ApiComponents["schemas"]["ReferenceRequest"];
export type ReferenceResult = ApiComponents["schemas"]["ReferenceResult"];
export type ReferenceDraft = { input: ReferenceRequest; result: ReferenceResult | null; ownerId?: string; compositionInput?: SmartRequest };
export const INITIAL_REFERENCE_DRAFT: ReferenceDraft = {
  input: { cluster: "hanoi", days: 3, interests: ["culture"], pace: "balanced", travelers: 2,
    max_daily_geodesic_km: 15, notes: "", require_verified_access: false, require_verified_budget: false },
  result: null,
};
