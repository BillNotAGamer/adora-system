import type { Customer } from "./customer-contract.ts";

/**
 * The one place the browser renews a customer session.
 *
 * Refresh credentials are single use: presenting one twice signs the customer out everywhere. So
 * every caller in this tab shares one attempt, and only one tab at a time may renew.
 */

export type CustomerSession =
  | { state: "member"; user: Customer }
  | { state: "guest" }
  /** Could not be determined (network, server). Never treat this as signed out. */
  | { state: "unavailable" };

type Fetcher = (input: string, init?: RequestInit) => Promise<Response>;
type Exclusive = <T>(run: () => Promise<T>) => Promise<T>;

interface SessionPeek {
  user: Customer | null;
  can_restore: boolean;
}

const SESSION_URL = "/api/customer";
const LOCK_NAME = "adora-customer-refresh";
const LEASE_KEY = "adora.customer.refresh-lease";
/** Longer than a renewal takes; a tab closed mid-renewal must not block the others for long. */
const LEASE_MS = 20_000;
const LEASE_POLL_MS = 120;

const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

type LeaseStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

/** Cross-tab exclusion for browsers without Web Locks, built on a short lease in localStorage. */
export function leaseExclusive(
  storage: LeaseStorage,
  now: () => number = Date.now,
  pause: (ms: number) => Promise<void> = wait,
): Exclusive {
  return async (run) => {
    const id = `${now()}-${Math.random().toString(36).slice(2)}`;
    const holder = () => {
      const [owner, expiry] = (storage.getItem(LEASE_KEY) ?? "").split("|");
      return owner && Number(expiry) > now() ? owner : null;
    };
    try {
      const giveUpAt = now() + LEASE_MS;
      while (now() < giveUpAt) {
        if (holder() === null) {
          storage.setItem(LEASE_KEY, `${id}|${now() + LEASE_MS}`);
          // Two tabs can write at the same moment; the last writer keeps the lease.
          await pause(LEASE_POLL_MS / 2);
          if (holder() === id) break;
        }
        await pause(LEASE_POLL_MS);
      }
    } catch {
      // Storage blocked: this tab still shares one attempt between its own callers.
      return run();
    }
    try {
      return await run();
    } finally {
      try {
        if (holder() === id) storage.removeItem(LEASE_KEY);
      } catch {
        // The lease expires on its own.
      }
    }
  };
}

function browserExclusive(): Exclusive {
  if (typeof navigator !== "undefined" && navigator.locks) {
    return (run) => navigator.locks.request(LOCK_NAME, run) as ReturnType<typeof run>;
  }
  try {
    if (typeof window !== "undefined") return leaseExclusive(window.localStorage);
  } catch {
    // Storage access itself can throw in restricted contexts.
  }
  return (run) => run();
}

export function createCustomerSession(
  fetcher: Fetcher = (input, init) => fetch(input, init),
  exclusive: Exclusive = (run) => browserExclusive()(run),
) {
  let pending: Promise<CustomerSession> | null = null;

  async function peek(): Promise<SessionPeek | null> {
    const response = await fetcher(SESSION_URL, { cache: "no-store" });
    return response.ok ? ((await response.json()) as SessionPeek) : null;
  }

  async function resolve(): Promise<CustomerSession> {
    try {
      const first = await peek();
      if (!first) return { state: "unavailable" };
      if (first.user) return { state: "member", user: first.user };
      if (!first.can_restore) return { state: "guest" };
      return await exclusive(async (): Promise<CustomerSession> => {
        // Another tab may have renewed the session while this one waited.
        const current = await peek();
        if (!current) return { state: "unavailable" };
        if (current.user) return { state: "member", user: current.user };
        if (!current.can_restore) return { state: "guest" };
        const renewed = await fetcher(SESSION_URL, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "restore" }),
        });
        if (renewed.ok) {
          const { user } = (await renewed.json()) as SessionPeek;
          return user ? { state: "member", user } : { state: "guest" };
        }
        return { state: renewed.status === 401 ? "guest" : "unavailable" };
      });
    } catch {
      return { state: "unavailable" };
    }
  }

  function readCustomerSession(): Promise<CustomerSession> {
    pending ??= resolve().finally(() => {
      pending = null;
    });
    return pending;
  }

  /**
   * Fetch for customer endpoints. A 401 renews the session and repeats the request once. The
   * request did not run the first time: a 401 is answered before anything is changed.
   */
  async function customerFetch(
    input: string,
    init: RequestInit = {},
    customerId?: string,
  ): Promise<Response> {
    const headers = new Headers(init.headers);
    if (customerId) headers.set("X-Adora-Expected-Customer", customerId);
    const request = { cache: "no-store" as const, ...init, headers };
    const response = await fetcher(input, request);
    if (response.status !== 401) return response;
    const session = await readCustomerSession();
    if (session.state === "unavailable") return response;
    // Never replay one person's request as another person, or as a guest.
    if (customerId && (session.state !== "member" || session.user.id !== customerId)) {
      return response;
    }
    return fetcher(input, request);
  }

  return { readCustomerSession, customerFetch };
}

const shared = createCustomerSession();

export const readCustomerSession = shared.readCustomerSession;
export const customerFetch = shared.customerFetch;

/** What the server said about a refused request, or `fallback` when it said nothing usable. */
export async function responseMessage(response: Response, fallback: string): Promise<string> {
  const body = (await response.json().catch(() => null)) as { message?: unknown } | null;
  return typeof body?.message === "string" && body.message ? body.message : fallback;
}
