import { z } from "zod";
import { compositionSchema } from "./smart-travel.ts";
import type { ReferenceResult } from "./reference-session.ts";
export type { ReferenceRequest, ReferenceResult } from "./reference-session.ts";

const regionKey = z.string().regex(/^[a-z0-9-]{2,40}$/);
export const referenceRequestSchema = z.strictObject({
  cluster: regionKey, days: z.number().int().min(1).max(7),
  interests: z.array(z.enum(["culture", "nature", "discovery"])).min(1).max(3),
  pace: z.enum(["slow", "balanced", "active"]).default("balanced"),
  travelers: z.number().int().min(1).max(12).default(2),
  require_verified_access: z.boolean().default(false), require_verified_budget: z.boolean().default(false),
  max_daily_geodesic_km: z.number().int().min(1).max(30).default(15),
  notes: z.string().max(1000).default(""),
});
const placeSchema = z.strictObject({
  id: z.string().regex(/^(osm:(node|way|relation)\/[0-9]+|overture:[a-f0-9-]{36}|wikidata:Q[0-9]+|commons:[0-9]+)$/),
  name: z.string().min(1).max(300), cluster: regionKey,
  area: regionKey,
  latitude: z.number().min(-90).max(90), longitude: z.number().min(-180).max(180),
  taxonomy: z.string(), topics: z.array(z.enum(["culture", "nature", "discovery"])),
  quality: z.enum(["R1", "R2"]), evidence_fields: z.array(z.string()), geometry_method: z.string(),
  verification: z.array(z.strictObject({ url: z.string().url().refine(value => value.startsWith("https://")),
    verified_fields: z.array(z.string()), reviewed_at: z.string(), retrieved_at: z.string(),
    independence: z.string(), uncertainty: z.string(), artifact_sha256: z.string().regex(/^[a-f0-9]{64}$/) })),
  evidence: z.array(z.strictObject({ source_id: z.string(), snapshot: z.string(), dataset: z.string(),
    provider_fields: z.array(z.string()), lineage: z.array(z.strictObject({ provider: z.string().nullable(),
      dataset: z.string().nullable(), property: z.string().nullable(), record_id: z.string().nullable(),
      version: z.string().nullable(), license: z.string().nullable(), update_time: z.string().nullable() })) })).min(1),
  licenses: z.array(z.string()).min(1), source_url: z.string().url().refine(value => {
    const u = new URL(value);
    return u.protocol === "https:" && ["www.openstreetmap.org", "docs.overturemaps.org", "www.wikidata.org", "commons.wikimedia.org"].includes(u.hostname)
      && !u.username && !u.password;
  }),
  price_vnd: z.null(), opening_hours: z.null(), availability: z.null(),
  entrance_verified: z.literal(false), operationally_eligible: z.literal(false),
  category_label: z.string().nullish(), summary: z.string().nullish(),
  suggested_visit_minutes: z.number().int().min(15).max(480).nullish(),
  aliases: z.array(z.string()).optional(), verified_on: z.string().nullish(),
  image: z.object({ url: z.url({ protocol: /^https$/ }), thumbnail_url: z.url({ protocol: /^https$/ }), alt: z.string(), author: z.string(), license: z.string(), license_url: z.string().nullish(), source_url: z.string().url() }).nullish(),
});
const resultSchema = z.strictObject({
  composition: compositionSchema.nullable().default(null),
  mode: z.enum(["deterministic-preview", "live-ai"]), status: z.enum(["complete", "partial", "unsupported"]),
  provider_status: z.string().default("not-requested"), generation_receipt: z.string().nullable().default(null),
  request: referenceRequestSchema, batch: z.enum(["coverage-20261126-final-v2", "adora-verified-attractions-v1", "adora-national-attractions-v2"]),
  manifest_sha256: z.string().regex(/^[a-f0-9]{64}$/),
  eligibility_version: z.literal("demo01-reference-v1"), considered: z.number().int().nonnegative(),
  eligible: z.number().int().nonnegative(), rejection_counts: z.record(z.string(), z.number().int().nonnegative()),
  days: z.array(z.strictObject({ day: z.number().int().min(1).max(7), area: z.string(),
    visits: z.array(z.strictObject({ place: placeSchema, estimated_visit_minutes: z.number().int().positive(),
      duration_basis: z.literal("planning-estimate"), geodesic_from_previous_km: z.number().nonnegative().nullable() })).max(4),
  })).max(7), warnings: z.array(z.string()), total_price_vnd: z.null(),
});

export function parseReferenceResult(value: unknown): ReferenceResult {
  const result = resultSchema.parse(value);
  if (result.mode === "live-ai" && (!result.generation_receipt || !["validated-provider-inference", "saved-generation-no-new-inference"].includes(result.provider_status)))
    throw new Error("Unverified AI provenance");
  const ids = new Set<string>();
  if (result.days.length !== result.request.days) throw new Error("Invalid day count");
  result.days.forEach((day, i) => {
    if (day.day !== i + 1) throw new Error("Invalid day sequence");
    day.visits.forEach(({ place }) => {
      if (ids.has(place.id) || place.cluster !== result.request.cluster || place.area !== day.area)
        throw new Error("Invalid reference grounding");
      ids.add(place.id);
    });
  });
  const composition = result.composition;
  if (composition) {
    if (composition.days.length !== result.days.length || composition.request.days !== result.request.days)
      throw new Error("Composition day count mismatch");
    composition.days.forEach((day, i) => {
      const referenceDay = result.days[i];
      if (!referenceDay) throw new Error("Missing composed reference day");
      const ids = referenceDay.visits.map(v => v.place.id);
      if (day.day !== i + 1 || JSON.stringify(day.visits.map(v => v.reference_id)) !== JSON.stringify(ids)
        || day.visits.some((v, j) => v.start_minute < day.free_from_minute || v.end_minute > day.free_until_minute || v.end_minute <= v.start_minute || (j > 0 && v.start_minute < (day.visits[j - 1]?.end_minute ?? 0))))
        throw new Error("Ungrounded or conflicting time composition");
    });
    const transport = composition.local_legs.reduce((n, leg) => n + leg.illustrative_cost_vnd, 0)
      + [composition.inbound, composition.outbound].reduce((n, option) => n + (option?.illustrative_fare_vnd ?? 0) * composition.request.travelers, 0);
    if (transport !== composition.estimated_transport_subtotal_vnd)
      throw new Error("Inconsistent illustrative transport subtotal");
    const tickets = composition.tickets;
    if (tickets) {
      const sum = (basis: string) => tickets.stops.reduce((n, stop) => n + (stop.basis === basis ? stop.total_vnd ?? 0 : 0), 0);
      if (tickets.stops.some(stop => !ids.has(stop.reference_id)) || sum("official") !== tickets.official_vnd || sum("reported") !== tickets.reported_vnd)
        throw new Error("Inconsistent ticket estimate");
    }
  }
  return result;
}

export function loopbackPreviewUrl(base: string | undefined): string {
  if (!base) throw new Error("Local preview not configured");
  const url = new URL(base);
  if (url.protocol !== "http:" || !["127.0.0.1", "localhost", "[::1]"].includes(url.hostname)
    || url.username || url.password || url.pathname !== "/" || url.search || url.hash)
    throw new Error("Only a local development API is permitted");
  return `${url.origin}/api/v1/demo-planning/preview`;
}
