/** Guest proofs kept in HttpOnly cookies, one per anonymous survey or conversation. Server only. */

export const SURVEY_GUEST_COOKIE = "adora_survey_guest";
export const CONCIERGE_GUEST_COOKIE = "adora_concierge_guest";
/** Same lifetime the API gives anonymous drafts. */
export const GUEST_MAX_AGE_SECONDS = 7 * 24 * 3600;
const GUEST_PATH = "/api/customer";
/** Where conversation proofs used to be written; a cookie there hides the one at GUEST_PATH. */
const LEGACY_CONCIERGE_PATH = "/api/customer/concierge";
const MAX_TOKENS = 8;
const UUID_PATTERN = /^[0-9a-f-]{36}$/i;

export interface GuestTokenBag {
  latest: string | null;
  byId: Record<string, string>;
}

export function parseGuestBag(raw?: string): GuestTokenBag {
  if (!raw) return { latest: null, byId: {} };
  if (!raw.startsWith("{")) return { latest: raw, byId: {} };
  try {
    const parsed = JSON.parse(raw) as { latest?: unknown; byId?: unknown };
    const byId: Record<string, string> = {};
    if (parsed.byId && typeof parsed.byId === "object") {
      for (const [id, token] of Object.entries(parsed.byId as Record<string, unknown>)) {
        if (UUID_PATTERN.test(id) && typeof token === "string" && token && token.length <= 200) {
          byId[id] = token;
        }
      }
    }
    const latest = typeof parsed.latest === "string" && parsed.latest ? parsed.latest : null;
    return { latest, byId };
  } catch {
    return { latest: null, byId: {} };
  }
}

export function serializeGuestBag(bag: GuestTokenBag): string {
  return JSON.stringify({
    latest: bag.latest,
    byId: Object.fromEntries(Object.entries(bag.byId).slice(-MAX_TOKENS)),
  });
}

/** Reads every cookie of this name, because one browser can hold two under different paths. */
export function readGuestBag(cookieHeader: string | null, name: string): GuestTokenBag {
  const bag: GuestTokenBag = { latest: null, byId: {} };
  for (const part of (cookieHeader ?? "").split(";")) {
    const separator = part.indexOf("=");
    if (separator < 0 || part.slice(0, separator).trim() !== name) continue;
    let raw = part.slice(separator + 1).trim();
    try {
      raw = decodeURIComponent(raw);
    } catch {
      // Not percent-encoded; use it as it is.
    }
    const found = parseGuestBag(raw);
    Object.assign(bag.byId, found.byId);
    bag.latest ??= found.latest;
  }
  return bag;
}

export function addGuestToken(bag: GuestTokenBag, id: string | null, token: string): GuestTokenBag {
  const byId = { ...bag.byId };
  if (id && UUID_PATTERN.test(id)) {
    delete byId[id];
    byId[id] = token;
  }
  return { latest: token, byId };
}

export function dropGuestToken(bag: GuestTokenBag, id: string): GuestTokenBag {
  const byId = { ...bag.byId };
  const removed = byId[id];
  delete byId[id];
  const latest =
    bag.latest && bag.latest !== removed ? bag.latest : (Object.values(byId).at(-1) ?? null);
  return { latest, byId };
}

/**
 * A signed-in browser whose short-lived access cookie ran out looks like a guest. Only the proof
 * for this exact draft makes the request a guest request; otherwise the session must be renewed
 * first, or the API would answer "not found" for the customer's own data.
 */
export function needsSessionRenewal(state: {
  hasAccess: boolean;
  hasRefresh: boolean;
  expectedCustomer: string | null;
  guestTokenForDraft: string | undefined;
}): boolean {
  if (state.hasAccess) return false;
  if (state.expectedCustomer) return true;
  return state.hasRefresh && !state.guestTokenForDraft;
}

/**
 * A leftover proof stops working once an account claims the draft, and the API then answers "not
 * found". While the browser can still renew a session, that answer may only mean it has to.
 */
export function refusedStatus(
  status: number,
  state: { hasAccess: boolean; hasRefresh: boolean },
): number {
  return (status === 403 || status === 404) && !state.hasAccess && state.hasRefresh ? 401 : status;
}

interface CookieResponse {
  headers: Headers;
  cookies: { set(name: string, value: string, options: object): unknown };
}

/** Call last: later changes to the response cookies would drop the legacy-path cleanup. */
export function writeGuestBag(
  response: CookieResponse,
  name: string,
  bag: GuestTokenBag,
  secure: boolean,
): void {
  const empty = !bag.latest && Object.keys(bag.byId).length === 0;
  response.cookies.set(name, empty ? "" : serializeGuestBag(bag), {
    httpOnly: true,
    secure,
    sameSite: "strict",
    path: GUEST_PATH,
    maxAge: empty ? 0 : GUEST_MAX_AGE_SECONDS,
  });
  if (name === CONCIERGE_GUEST_COOKIE) {
    response.headers.append(
      "Set-Cookie",
      `${name}=; Path=${LEGACY_CONCIERGE_PATH}; Max-Age=0; HttpOnly; SameSite=Strict${secure ? "; Secure" : ""}`,
    );
  }
}
