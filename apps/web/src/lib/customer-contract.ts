import type { ApiComponents } from "@adora/api-client";
import { z } from "zod";
import { parseReferenceResult, referenceRequestSchema } from "./reference-planning.ts";

export type Customer = ApiComponents["schemas"]["UserResponse"];
export type Journey = ApiComponents["schemas"]["JourneyView"];
export type SaveJourney = ApiComponents["schemas"]["SaveJourney"];
export const sessionSchema = z.object({ user: z.object({ id: z.string().uuid(), email: z.string().email(),
  display_name: z.string(), status: z.string(), roles: z.array(z.string()), email_verified: z.boolean(),
  email_verified_at: z.string().nullable().optional(),
  preferred_language: z.enum(["vi", "en"]).default("vi"),
  ai_consent_default: z.boolean().default(false),
  created_at: z.string().nullable().optional() }).nullable(),
  can_restore: z.boolean() });
const journeySchema = z.object({ id: z.string().uuid(), title: z.string(), revision: z.number().int().positive(),
  created_at: z.string(), updated_at: z.string(), retention_until: z.string(),
  source_status: z.enum(["available", "stale_or_unavailable"]), request: referenceRequestSchema,
  mode: z.enum(["deterministic-preview", "live-ai"]), manifest_sha256: z.string(),
  contract: z.literal("demo02-reference-journey-v1"), result: z.unknown() });
export function parseJourney(value: unknown): Journey {
  const parsed = journeySchema.parse(value);
  return { ...parsed, result: parsed.result === null ? null : parseReferenceResult(parsed.result) };
}
