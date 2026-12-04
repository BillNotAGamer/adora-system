import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";
import { discoverySchema, INITIAL_SMART_REQUEST, optionSchema, smartRequestSchema } from "./smart-travel.ts";

test("curated discovery reports all accepted units and its actual source-backed geographic coverage", () => {
  const raw = fs.readFileSync(path.resolve("../../data/demo05/discovery.json"), "utf8");
  const data = discoverySchema.parse({ ...JSON.parse(raw), sha256: createHash("sha256").update(raw).digest("hex") });
  assert.equal(data.provinces.length, 34);
  assert.equal(new Set(data.provinces.map(p => p.code)).size, 34);
  assert.equal(data.entries.length, 170);
  assert.equal(data.provinces.reduce((n, p) => n + p.shortfall, 0), 0);
  assert.equal(new Set(data.entries.map(e => e.id)).size, 170);
  assert.ok(data.entries.every(e => !e.public_publication_eligible && e.internal_only));
});
test("smart requests are bounded and never authorize provider confirmation or operational facts", () => {
  assert.equal(smartRequestSchema.safeParse(INITIAL_SMART_REQUEST).success, true);
  for (const patch of [{ days: 1 }, { days: 8 }, { travelers: 30 }, { provider_confirmed: true }, { amount_vnd: 1 }])
    assert.equal(smartRequestSchema.safeParse({ ...INITIAL_SMART_REQUEST, ...patch }).success, false);
  assert.equal(optionSchema.safeParse({ status: "provider_confirmed", bookable: true }).success, false);
});

test("intent consent boundary rejects free text and destination payload additions", async () => {
  const { intentRecommendationSchema } = await import("./smart-travel.ts");
  assert.ok(intentRecommendationSchema.safeParse({ survey: INITIAL_SMART_REQUEST, consent: false }).success);
  assert.equal(intentRecommendationSchema.safeParse({ survey: INITIAL_SMART_REQUEST, consent: true, notes: "unreviewed" }).success, false);
});

test("settlement anchors remain visibly distinct from place references after parsing", async () => {
  const { discoveryCategory } = await import("./smart-travel.ts");
  const raw = fs.readFileSync(path.resolve("../../data/demo05/discovery.json"), "utf8");
  const data = discoverySchema.parse({ ...JSON.parse(raw), sha256: createHash("sha256").update(raw).digest("hex") });
  const anchors = data.entries.filter(e => ["PPLA", "PPLA2"].includes(e.entity_type ?? ""));
  assert.equal(anchors.length, 44);
  assert.ok(anchors.every(e => discoveryCategory(e).label === "Vùng khám phá"));
  const first = data.entries[0];
  assert.ok(first);
  assert.equal(discoveryCategory(first).label, "Địa điểm tham chiếu");
  assert.ok(anchors.every(e => e.cluster === "discovery-only"));
});
