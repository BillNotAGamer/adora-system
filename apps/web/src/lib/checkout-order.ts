import { orderSchema, type Order } from "@/lib/commerce-contract";
import type { Customer } from "@/lib/customer-contract";
import { customerFetch, readCustomerSession } from "@/lib/customer-session";

export type CheckoutOrderResult =
  | { kind: "loaded"; customer: Customer; order: Order }
  | { kind: "signed-out" | "not-found" | "failed" };

/** Load one owned order, keeping "could not load" apart from "not signed in" and "not found". */
export async function loadCheckoutOrder(
  orderId: string,
  signal: AbortSignal,
): Promise<CheckoutOrderResult> {
  const pause = () => new Promise((resolve) => window.setTimeout(resolve, 1800));
  try {
    let session = await readCustomerSession();
    if (session.state === "unavailable" && !signal.aborted) {
      await pause();
      session = await readCustomerSession();
    }
    if (session.state === "unavailable") return { kind: "failed" };
    if (session.state === "guest") return { kind: "signed-out" };
    const customer = session.user;
    const read = () =>
      customerFetch(
        `/api/customer?resource=commerce&action=orders&id=${encodeURIComponent(orderId)}`,
        { signal },
        customer.id,
      );
    let response = await read();
    if ([502, 503, 504].includes(response.status) && !signal.aborted) {
      await pause();
      response = await read();
    }
    if (response.status === 401) return { kind: "signed-out" };
    if (response.status === 404 || response.status === 422) return { kind: "not-found" };
    if (!response.ok) return { kind: "failed" };
    const order = orderSchema.parse(await response.json());
    return order.id === orderId ? { kind: "loaded", customer, order } : { kind: "failed" };
  } catch {
    return { kind: "failed" };
  }
}
