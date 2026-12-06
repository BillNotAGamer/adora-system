import assert from "node:assert/strict";
import test from "node:test";

import {
  createGovernedMediaLoader,
  parseWorkspaceGovernedMedia,
  resolveDestinationSlug,
  selectGovernedMediaForSlug,
  type DestinationDetailMediaResponse,
  type WorkspaceGovernedMediaEntry,
} from "./workspace-governed-media.ts";

interface Deferred<T> {
  promise: Promise<T>;
  resolve: (value: T) => void;
  reject: (reason?: unknown) => void;
}

function createDeferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function makeDetail(heroImage: string | null, slugTag: string): DestinationDetailMediaResponse {
  return {
    hero_image: heroImage,
    governed_media: heroImage ? [{ attribution_text: `ADORA ${slugTag}` }] : [],
    representative_activities: [
      {
        id: `act-${slugTag}`,
        media: { thumbnail_url: `/media/${slugTag}/act.webp`, alt_text: `Activity ${slugTag}` },
      },
    ],
    transport_previews: [
      {
        options: [
          {
            mode: "flight",
            illustrative_media: {
              thumbnail_url: `/media/${slugTag}/flight.webp`,
              alt_text: `Flight ${slugTag}`,
            },
          },
          {
            mode: "coach",
            illustrative_media: {
              thumbnail_url: `/media/${slugTag}/coach.webp`,
              alt_text: `Coach ${slugTag}`,
            },
          },
        ],
      },
    ],
    local_transfer_media: {
      thumbnail_url: `/media/${slugTag}/local.webp`,
      alt_text: `Local transfer ${slugTag}`,
      illustrative_notice: "Ảnh minh hoạ di chuyển nội vùng mô phỏng",
    },
    accommodation_media: [
      {
        id: `acc-${slugTag}`,
        card_url: `/media/${slugTag}/accom.webp`,
        alt_text: `Accommodation ${slugTag}`,
      },
    ],
  };
}

test("resolveDestinationSlug maps pilot clusters and returns null for missing/unknown keys", () => {
  assert.equal(resolveDestinationSlug("dalat"), "da-lat");
  assert.equal(resolveDestinationSlug("hanoi"), "ha-noi");
  assert.equal(resolveDestinationSlug("danang-hoian"), "da-nang-hoi-an");
  assert.equal(resolveDestinationSlug(null), null);
  assert.equal(resolveDestinationSlug(undefined), null);
  assert.equal(resolveDestinationSlug("unknown-cluster"), null);
});

test("selectGovernedMediaForSlug prevents stale destination media immediately on destination switch", () => {
  const dalatEntry: WorkspaceGovernedMediaEntry = {
    slug: "da-lat",
    data: parseWorkspaceGovernedMedia(makeDetail("/media/da-lat/hero.webp", "da-lat")),
  };
  assert.equal(selectGovernedMediaForSlug(dalatEntry, "da-lat")?.heroImage, "/media/da-lat/hero.webp");
  // Switching to Ha Noi before its response resolves MUST immediately yield null, never Da Lat media
  assert.equal(selectGovernedMediaForSlug(dalatEntry, "ha-noi"), null);
  // Clearing active cluster MUST yield null without requiring synchronous setState in useEffect
  assert.equal(selectGovernedMediaForSlug(dalatEntry, null), null);
});

test("parseWorkspaceGovernedMedia maps destination, activity, flight, coach, local transfer, and accommodation", () => {
  const parsed = parseWorkspaceGovernedMedia(makeDetail("/media/ha-noi/hero.webp", "ha-noi"));
  assert.equal(parsed.heroImage, "/media/ha-noi/hero.webp");
  assert.equal(parsed.heroAttribution, "ADORA ha-noi");
  assert.equal(parsed.activityMediaById["act-ha-noi"]?.thumbnail_url, "/media/ha-noi/act.webp");
  assert.equal(parsed.transportMediaByMode.flight?.thumbnail_url, "/media/ha-noi/flight.webp");
  assert.equal(parsed.transportMediaByMode.coach?.thumbnail_url, "/media/ha-noi/coach.webp");
  assert.equal(parsed.transportMediaByMode.local?.thumbnail_url, "/media/ha-noi/local.webp");
  assert.equal(parsed.accommodationMedia[0]?.card_url, "/media/ha-noi/accom.webp");
});

test("out-of-order async completion ignores stale destination response", async () => {
  const calls: Array<{
    url: string;
    signal?: AbortSignal;
    deferred: Deferred<{ ok: boolean; json: () => Promise<unknown> }>;
  }> = [];

  const loader = createGovernedMediaLoader((url, init) => {
    const deferred = createDeferred<{ ok: boolean; json: () => Promise<unknown> }>();
    calls.push({ url, signal: init?.signal, deferred });
    return deferred.promise;
  });

  const state: { committed: WorkspaceGovernedMediaEntry | null } = { committed: null };
  const cleanup1 = loader.loadForSlug("da-lat", (entry) => {
    state.committed = entry;
  });
  const cleanup2 = loader.loadForSlug("ha-noi", (entry) => {
    state.committed = entry;
  });

  assert.equal(calls.length, 2);
  assert.equal(calls[0]?.signal?.aborted, true, "Previous destination fetch must be aborted");
  assert.equal(calls[1]?.signal?.aborted, false);

  // Newer ha-noi request finishes first
  calls[1]!.deferred.resolve({
    ok: true,
    json: async () => makeDetail("/media/ha-noi/hero.webp", "ha-noi"),
  });
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(state.committed?.slug, "ha-noi");
  assert.equal(state.committed?.data.heroImage, "/media/ha-noi/hero.webp");

  // Older slow da-lat request resolves later — MUST NOT overwrite ha-noi
  calls[0]!.deferred.resolve({
    ok: true,
    json: async () => makeDetail("/media/da-lat/hero.webp", "da-lat"),
  });
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(state.committed?.slug, "ha-noi");
  assert.equal(state.committed?.data.heroImage, "/media/ha-noi/hero.webp");

  cleanup1();
  cleanup2();
});

test("rapid switching and unmount abort in-flight fetches and prevent late commits", async () => {
  const signals: Array<AbortSignal | undefined> = [];
  const deferreds: Array<Deferred<{ ok: boolean; json: () => Promise<unknown> }>> = [];

  const loader = createGovernedMediaLoader((_url, init) => {
    const deferred = createDeferred<{ ok: boolean; json: () => Promise<unknown> }>();
    signals.push(init?.signal);
    deferreds.push(deferred);
    return deferred.promise;
  });

  let commitCount = 0;
  let committed: WorkspaceGovernedMediaEntry | null = null;
  const onCommit = (entry: WorkspaceGovernedMediaEntry | null) => {
    commitCount += 1;
    committed = entry;
  };

  loader.loadForSlug("da-lat", onCommit);
  loader.loadForSlug("ha-noi", onCommit);
  const cleanupLast = loader.loadForSlug("da-nang-hoi-an", onCommit);

  assert.equal(signals[0]?.aborted, true);
  assert.equal(signals[1]?.aborted, true);
  assert.equal(signals[2]?.aborted, false);

  // Simulate component unmount before final request completes
  cleanupLast();
  assert.equal(signals[2]?.aborted, true);

  deferreds[2]!.resolve({
    ok: true,
    json: async () => makeDetail("/media/da-nang-hoi-an/hero.webp", "da-nang-hoi-an"),
  });
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(commitCount, 0);
  assert.equal(committed, null);
});

test("missing slug performs zero fetches and withdrawn/non-OK response clears active media cleanly", async () => {
  let fetchCount = 0;
  const loader = createGovernedMediaLoader(async () => {
    fetchCount += 1;
    return {
      ok: false,
      json: async () => ({}),
    };
  });

  let committed: WorkspaceGovernedMediaEntry | null = {
    slug: "ha-noi",
    data: parseWorkspaceGovernedMedia(makeDetail("/media/ha-noi/hero.webp", "ha-noi")),
  };

  loader.loadForSlug(null, (entry) => {
    committed = entry;
  });
  assert.equal(fetchCount, 0);
  assert.equal(selectGovernedMediaForSlug(committed, null), null);

  loader.loadForSlug("ha-noi", (entry) => {
    committed = entry;
  });
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(fetchCount, 1);
  assert.equal(committed, null);
});
