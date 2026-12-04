import type { ApiComponents } from "@adora/api-client";
import { z } from "zod";

export type Simulation = ApiComponents["schemas"]["SimulationView"];
export const simulationSchema = z.strictObject({
  id: z.string().uuid(), order_id: z.string().uuid(), mode: z.literal("isolated-demo-payment-v1"),
  amount_vnd: z.number().int().positive(), currency: z.literal("VND"),
  outcome: z.enum(["success", "declined", "cancelled", "timeout"]),
  status: z.enum(["pending", "succeeded_demo", "declined", "cancelled", "timeout", "expired"]),
  expires_at: z.string(), completed_at: z.string().nullable(), event_token: z.string().nullable(), receipt_available: z.boolean(),
}).refine(v => v.receipt_available === (v.status === "succeeded_demo") && (v.status === "pending" ? v.event_token !== null : v.event_token === null), "Inconsistent simulation evidence");
export const simulationHistorySchema = z.strictObject({ attempts: z.array(simulationSchema), order_status: z.enum(["pending_payment", "cancelled", "paid_demo"]), reconciled: z.boolean() });
