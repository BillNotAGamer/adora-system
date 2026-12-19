import { orderSchema, type Order } from "@/lib/commerce-contract";
import { sessionSchema, type Customer } from "@/lib/customer-contract";

export type CheckoutOrderResult =
  | { kind: "loaded"; customer: Customer; order: Order }
  | { kind: "signed-out" | "not-found" | "failed" };

/** Load one owned order, keeping "could not load" apart from "not signed in" and "not found". */
export async function loadCheckoutOrder(
  orderId: string,
  signal: AbortSignal,
): Promise<CheckoutOrderResult> {
  const options = { signal, cache: "no-store" as const };
  async function read(url: string, headers?: HeadersInit) {
    const response = await fetch(url, { ...options, headers });
    if ([502, 503, 504].includes(response.status) && !signal.aborted) {
      await new Promise((resolve) => window.setTimeout(resolve, 1800));
      return fetch(url, { ...options, headers });
    }
    return response;
  }
  try {
    const session = await read("/api/customer");
    if (session.status === 401) return { kind: "signed-out" };
    if (!session.ok) return { kind: "failed" };
    const current = sessionSchema.parse(await session.json());
    let customer = current.user;
    if (!customer && current.can_restore) {
      const restored = await fetch("/api/customer", {
        method: "POST",
        signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "restore" }),
      });
      if (restored.ok) customer = sessionSchema.parse(await restored.json()).user;
      else if (restored.status !== 401) return { kind: "failed" };
    }
    if (!customer) return { kind: "signed-out" };
    const response = await read(
      `/api/customer?resource=commerce&action=orders&id=${encodeURIComponent(orderId)}`,
      { "X-Adora-Expected-Customer": customer.id },
    );
    if (response.status === 401) return { kind: "signed-out" };
    if (response.status === 404 || response.status === 422) return { kind: "not-found" };
    if (!response.ok) return { kind: "failed" };
    const order = orderSchema.parse(await response.json());
    return order.id === orderId ? { kind: "loaded", customer, order } : { kind: "failed" };
  } catch {
    return { kind: "failed" };
  }
}
