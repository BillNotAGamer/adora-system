import assert from "node:assert/strict";
import test from "node:test";

import type { Customer } from "./customer-contract.ts";
import { createCustomerSession, leaseExclusive } from "./customer-session.ts";

const USER: Customer = {
  id: "00000000-0000-4000-8000-000000000001",
  email: "traveler@example.test",
  display_name: "Traveler",
  status: "active",
  roles: ["traveler"],
  email_verified: true,
  preferred_language: "vi",
  ai_consent_default: false,
};

const json = (body: unknown, status = 200) => Response.json(body, { status });

/** A server with single-use refresh credentials, shared by every tab of one browser. */
function browser(options: { signedIn?: boolean; canRestore?: boolean; restoreStatus?: number } = {}) {
  const state = {
    signedIn: options.signedIn ?? false,
    canRestore: options.canRestore ?? true,
    restores: 0,
    calls: [] as Array<{ url: string; customer: string | null }>,
  };
  const fetcher = async (url: string, init?: RequestInit) => {
    await new Promise((resolve) => setTimeout(resolve, 1));
    if (url === "/api/customer" && init?.method === "POST") {
      state.restores += 1;
      if (options.restoreStatus) {
        state.canRestore = options.restoreStatus !== 401;
        return json({}, options.restoreStatus);
      }
      state.signedIn = true;
      return json({ user: USER, can_restore: false });
    }
    if (url === "/api/customer") {
      return json({ user: state.signedIn ? USER : null, can_restore: !state.signedIn && state.canRestore });
    }
    state.calls.push({ url, customer: new Headers(init?.headers).get("X-Adora-Expected-Customer") });
    return json({}, state.signedIn ? 200 : 401);
  };
  return { state, fetcher };
}

function memoryStorage() {
  const values = new Map<string, string>();
  return {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => void values.set(key, value),
    removeItem: (key: string) => void values.delete(key),
  };
}

test("callers in one tab share a single refresh", async () => {
  const { state, fetcher } = browser();
  const session = createCustomerSession(fetcher, (run) => run());
  const results = await Promise.all(Array.from({ length: 6 }, () => session.readCustomerSession()));
  assert.equal(state.restores, 1);
  assert.ok(results.every((result) => result.state === "member"));
});

test("tabs without Web Locks still refresh one at a time", async () => {
  const { state, fetcher } = browser();
  const storage = memoryStorage();
  const tabs = Array.from({ length: 3 }, () =>
    createCustomerSession(fetcher, leaseExclusive(storage)),
  );
  const results = await Promise.all(tabs.map((tab) => tab.readCustomerSession()));
  assert.equal(state.restores, 1);
  assert.ok(results.every((result) => result.state === "member"));
});

test("an abandoned lease expires and blocked storage does not stop the refresh", async () => {
  let now = 1_000;
  const storage = memoryStorage();
  storage.setItem("adora.customer.refresh-lease", `closed-tab|${now + 500}`);
  const ran = await leaseExclusive(storage, () => now, async (ms) => void (now += ms))(async () => now);
  assert.ok(ran >= 1_500);
  const blocked = { getItem: () => { throw new Error("blocked"); }, setItem() {}, removeItem() {} };
  assert.equal(await leaseExclusive(blocked)(async () => "ran"), "ran");
});

test("only a refused refresh means signed out", async () => {
  const refused = browser({ restoreStatus: 401 });
  assert.deepEqual(
    await createCustomerSession(refused.fetcher, (run) => run()).readCustomerSession(),
    { state: "guest" },
  );
  const broken = browser({ restoreStatus: 503 });
  assert.deepEqual(
    await createCustomerSession(broken.fetcher, (run) => run()).readCustomerSession(),
    { state: "unavailable" },
  );
  const offline = createCustomerSession(async () => { throw new TypeError("offline"); }, (run) => run());
  assert.deepEqual(await offline.readCustomerSession(), { state: "unavailable" });
});

test("a request refused for an expired session is repeated once after renewal", async () => {
  const { state, fetcher } = browser();
  const { customerFetch } = createCustomerSession(fetcher, (run) => run());
  const response = await customerFetch("/api/customer/account?section=overview", {}, USER.id);
  assert.equal(response.status, 200);
  assert.equal(state.calls.length, 2);
  assert.ok(state.calls.every((call) => call.customer === USER.id));
});

test("a request is never repeated as somebody else or after an uncertain renewal", async () => {
  const other = browser();
  const asOther = createCustomerSession(other.fetcher, (run) => run());
  const refused = await asOther.customerFetch("/api/x", {}, "00000000-0000-4000-8000-000000000002");
  assert.equal(refused.status, 401);
  assert.equal(other.state.calls.length, 1);

  const broken = browser({ restoreStatus: 503 });
  const uncertain = createCustomerSession(broken.fetcher, (run) => run());
  assert.equal((await uncertain.customerFetch("/api/x")).status, 401);
  assert.equal(broken.state.calls.length, 1);
});
