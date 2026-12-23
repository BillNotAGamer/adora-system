import type { ApiComponents } from "@adora/api-client";
import { z } from "zod";

export type Catalog = ApiComponents["schemas"]["CatalogView"];
export type Quote = ApiComponents["schemas"]["QuoteView"];

export function commercialCheckoutAccess(quote: {
  claims: Pick<Quote["claims"], "payment_mode">;
  service: Pick<Quote["service"], "commercial_payment_available">;
  payment_access?: Quote["payment_access"];
  vietqr_preview?: Quote["vietqr_preview"];
}) {
  const access = quote.payment_access;
  const payable = quote.claims.payment_mode === "sepay_commercial"
    && quote.service.commercial_payment_available
    && access?.mode === "payable"
    && access.reason === "eligible"
    && quote.vietqr_preview == null;
  const blockedMessage = access && access.reason !== "preview_account"
    && access.reason !== "already_paid" && access.reason !== "eligible"
    ? access.message_vi
    : "Chưa thể tạo đơn thanh toán. Hãy làm mới báo giá hoặc thử lại sau.";
  return { payable, blockedMessage, orderId: access?.order_id, reason: access?.reason ?? "unavailable" };
}
export type Order = ApiComponents["schemas"]["OrderView"];
const hash = z.string().regex(/^[a-f0-9]{64}$/);
const amount = z.number().int().min(1).max(1e12);
const paymentMode = z.enum(["simulated", "sepay_demo", "sepay_commercial"]);
const pricing = z.strictObject({
  travelers: z.number().int().min(1).max(12),
  activity_count: z.number().int().nonnegative(),
  lines: z.array(z.strictObject({
    code: z.string(), label: z.string(), quantity: z.number().int().nonnegative(),
    unit_vnd: z.number().int(), total_vnd: z.number().int(), provenance: z.string(),
  })),
  discount: z.enum(["none", "group_5"]), grand_total: amount, version: z.literal("adora-planning-demo-v2"),
  estimated_travel_subtotal_vnd: z.number().int().nonnegative().nullable(),
  unknown_cost_categories: z.array(z.string()),
});
export const catalogSchema = z.strictObject({ contract: z.literal("adora-demo-service-catalog-v1"), sku: z.literal("ADORA-PLANNING-DEMO"),
  name: z.string(), description: z.string(), category: z.literal("adora_owned_planning"), demo_only: z.boolean(),
  currency: z.literal("VND"), amount_vnd: amount, price_version: z.string().min(1), available: z.literal(true),
  exclusions: z.string(), tax_status: z.literal("undetermined"), configuration_sha256: hash, sepay_demo_available: z.boolean().default(false), commercial_payment_available: z.boolean().default(false) });
export const quoteSchema = z.strictObject({ quote: z.string().max(12000), journey_title: z.string(), service: catalogSchema,
  claims: z.strictObject({ contract: z.literal("adora-demo-checkout-v1"), purpose: z.enum(["create_demo_service_order", "create_commercial_service_order"]),
    environment: z.enum(["local_disposable", "commercial"]), quote_id: z.string().uuid(), owner_id: z.string().uuid(), journey_id: z.string().uuid(),
    journey_revision: z.number().int().positive(), sku: z.literal("ADORA-PLANNING-DEMO"), currency: z.literal("VND"),
    amount_vnd: amount, price_version: z.string(), configuration_sha256: hash, created_unix: z.number().int(), expires_unix: z.number().int(),
    payment_mode: paymentMode.default("simulated"), pricing: pricing.nullable().optional(), charge_amount: amount.nullable().optional(),
  }),
  payment_access: z.strictObject({
    mode: z.enum(["payable", "preview"]),
    reason: z.enum(["eligible", "preview_account", "payments_paused", "account_unverified", "over_limit", "already_paid", "payment_in_review", "order_in_progress"]),
    message_vi: z.string(), order_id: z.string().uuid().nullable(),
  }).nullable().default(null),
  vietqr_preview: z.strictObject({
    payable: z.literal(false), amount_vnd: amount, size: z.number().int().min(21).max(177),
    path: z.string().max(60000).regex(/^[Mhvz\d -]+$/), notice_vi: z.string(),
  }).nullable().default(null),
}).refine(({ claims, service, vietqr_preview: preview }) =>
    (!preview || preview.amount_vnd === claims.amount_vnd) &&
    claims.configuration_sha256 === service.configuration_sha256 && claims.sku === service.sku &&
    (claims.payment_mode !== "simulated"
      ? claims.amount_vnd === claims.pricing?.grand_total && claims.price_version === claims.pricing.version && claims.charge_amount === (claims.payment_mode === "sepay_demo" ? 2000 : claims.amount_vnd)
      : claims.amount_vnd === service.amount_vnd && claims.price_version === service.price_version && !claims.charge_amount),
  "Inconsistent quote snapshot");
export const orderSchema = z.strictObject({ id: z.string().uuid(), journey_id: z.string().uuid(), journey_revision: z.number().int().positive(),
  service_sku: z.string(), service_snapshot: catalogSchema, amount_vnd: amount, currency: z.literal("VND"), price_version: z.string(),
  configuration_sha256: hash, status: z.enum(["pending_payment", "cancelled", "paid_demo", "paid", "manual_review"]), created_at: z.string(), updated_at: z.string(),
  contract: z.literal("adora-demo-checkout-v1"), payment_execution_enabled: z.boolean(),
  payment_mode: paymentMode.default("simulated"), pricing: pricing.nullable().optional(),
  grand_total: amount.nullable().optional(), charge_amount: amount.nullable().optional(),
  received_amount: z.number().int().nonnegative().nullable().optional(),
  payment_expires_at: z.string().nullable().optional(),
}).refine(value => value.configuration_sha256 === value.service_snapshot.configuration_sha256 &&
  value.service_sku === value.service_snapshot.sku &&
  (value.payment_mode !== "simulated"
    ? value.payment_execution_enabled && value.amount_vnd === value.grand_total && value.pricing?.grand_total === value.grand_total &&
      value.price_version === value.pricing?.version && value.charge_amount === (value.payment_mode === "sepay_demo" ? 2000 : value.amount_vnd) && Boolean(value.payment_expires_at) &&
      value.received_amount === (value.status === "paid" ? value.charge_amount : 0)
    : !value.payment_execution_enabled && value.amount_vnd === value.service_snapshot.amount_vnd &&
      value.price_version === value.service_snapshot.price_version), "Inconsistent immutable order snapshot");
export const paymentSchema = z.strictObject({
  status: z.enum(["pending", "expired", "manual_review", "paid", "cancelled", "refunded", "closed"]),
  charge_amount: amount,
  received_amount: z.number().int().nonnegative(),
  transferred_amount: z.number().int().nonnegative().default(0),
  refunded_amount: z.number().int().nonnegative().default(0),
  review_reason: z.string().nullable().default(null),
  journey_id: z.string().uuid(),
  can_start_new_order: z.boolean().default(false),
  expires_at: z.string(),
  payment_reference: z.string().nullable(),
  transfer_description: z.string().nullable().optional(),
  qr_url: z.url({ protocol: /^https$/, hostname: /^vietqr\.app$/ }).nullable(),
  bank: z.string().nullable(),
  account_number: z.string().nullable(),
  account_name: z.string().nullable(),
}).refine(payment =>
  (payment.status === "refunded"
    ? [0, payment.charge_amount].includes(payment.received_amount)
    : payment.received_amount === (payment.status === "paid" ? payment.charge_amount : 0)) &&
  (!payment.qr_url || new URL(payment.qr_url).searchParams.get("amount") === String(payment.charge_amount)),
  "Inconsistent transfer amount");
export const formatDemoVnd = (value: number) => new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(value);
export const orderStatusLabel = (status: Order["status"]) => ({
  pending_payment: "Chờ thanh toán",
  cancelled: "Đã hủy",
  paid_demo: "Đã thanh toán mô phỏng — không thu tiền thật",
  paid: "Đã nhận chuyển khoản VietQR",
  manual_review: "Đang đối soát chuyển khoản",
})[status];

/** An unpaid order past its deadline reads as expired, as it does everywhere else. */
export const orderLabel = (
  order: Pick<Order, "status" | "payment_mode" | "payment_expires_at">,
  now: number = Date.now(),
) => order.status === "pending_payment" && order.payment_mode !== "simulated" &&
  order.payment_expires_at && Date.parse(order.payment_expires_at) <= now
  ? "Đã hết hạn thanh toán"
  : orderStatusLabel(order.status);

/** Customers look for the bank's public name; the stored payment terms keep the interbank code. */
const BANK_NAMES: Record<string, string> = { ICB: "VietinBank", STB: "Sacombank" };

export function bankDisplayName(bank: string | null | undefined): string {
  return bank ? (BANK_NAMES[bank] ?? bank) : "—";
}
