import type { ApiComponents } from "@adora/api-client";
import { z } from "zod";

export type Catalog = ApiComponents["schemas"]["CatalogView"];
export type Quote = ApiComponents["schemas"]["QuoteView"];
export type Order = ApiComponents["schemas"]["OrderView"];
const hash = z.string().regex(/^[a-f0-9]{64}$/);
const amount = z.number().int().min(1).max(1e12);
export const catalogSchema = z.strictObject({ contract: z.literal("adora-demo-service-catalog-v1"), sku: z.literal("ADORA-PLANNING-DEMO"),
  name: z.string(), description: z.string(), category: z.literal("adora_owned_planning"), demo_only: z.literal(true),
  currency: z.literal("VND"), amount_vnd: amount, price_version: z.string().min(1), available: z.literal(true),
  exclusions: z.string(), tax_status: z.literal("undetermined"), configuration_sha256: hash });
export const quoteSchema = z.strictObject({ quote: z.string().max(6000), journey_title: z.string(), service: catalogSchema,
  claims: z.strictObject({ contract: z.literal("adora-demo-checkout-v1"), purpose: z.literal("create_demo_service_order"),
    environment: z.literal("local_disposable"), quote_id: z.string().uuid(), owner_id: z.string().uuid(), journey_id: z.string().uuid(),
    journey_revision: z.number().int().positive(), sku: z.literal("ADORA-PLANNING-DEMO"), currency: z.literal("VND"),
    amount_vnd: amount, price_version: z.string(), configuration_sha256: hash, created_unix: z.number().int(), expires_unix: z.number().int() }) }).refine(value =>
      value.claims.amount_vnd === value.service.amount_vnd && value.claims.price_version === value.service.price_version && value.claims.configuration_sha256 === value.service.configuration_sha256 && value.claims.sku === value.service.sku, "Inconsistent quote snapshot");
export const orderSchema = z.strictObject({ id: z.string().uuid(), journey_id: z.string().uuid(), journey_revision: z.number().int().positive(),
  service_sku: z.string(), service_snapshot: catalogSchema, amount_vnd: amount, currency: z.literal("VND"), price_version: z.string(),
  configuration_sha256: hash, status: z.enum(["pending_payment", "cancelled", "paid_demo"]), created_at: z.string(), updated_at: z.string(),
  contract: z.literal("adora-demo-checkout-v1"), payment_execution_enabled: z.literal(false) }).refine(value =>
    value.amount_vnd === value.service_snapshot.amount_vnd && value.price_version === value.service_snapshot.price_version && value.configuration_sha256 === value.service_snapshot.configuration_sha256 && value.service_sku === value.service_snapshot.sku, "Inconsistent immutable order snapshot");
export const formatDemoVnd = (value: number) => new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(value);
export const orderStatusLabel = (status: Order["status"]) => ({
  pending_payment: "Chờ tích hợp thanh toán — chưa thanh toán",
  cancelled: "Đã huỷ",
  paid_demo: "Đã thanh toán DEMO — không thu tiền thật",
})[status];
