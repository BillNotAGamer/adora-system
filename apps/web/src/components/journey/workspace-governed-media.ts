export interface GovernedThumbnailMedia {
  thumbnail_url: string;
  alt_text?: string;
  illustrative_notice?: string;
  attribution_text?: string | null;
  source_url?: string | null;
  license_url?: string | null;
}

export interface WorkspaceGovernedMedia {
  heroImage: string | null;
  heroAttribution: string | null;
  activityMediaById: Record<string, GovernedThumbnailMedia>;
  transportMediaByMode: Record<string, GovernedThumbnailMedia>;
  accommodationMedia: Array<{
    id: string;
    card_url?: string;
    alt_text?: string;
    caption?: string;
  }>;
}

export interface WorkspaceGovernedMediaEntry {
  slug: string;
  data: WorkspaceGovernedMedia;
}

export interface DestinationDetailMediaResponse {
  hero_image?: string | null;
  governed_media?: Array<{ attribution_text?: string }>;
  representative_activities?: Array<{
    id: string;
    media?: {
      thumbnail_url?: string;
      alt_text?: string;
      attribution_text?: string | null;
      source_url?: string | null;
      license_url?: string | null;
    } | null;
  }>;
  transport_previews?: Array<{
    options: Array<{
      mode: string;
      illustrative_media?: {
        thumbnail_url?: string;
        alt_text?: string;
        illustrative_notice?: string;
      } | null;
    }>;
  }>;
  local_transfer_media?: {
    thumbnail_url?: string;
    card_url?: string;
    alt_text?: string;
    caption?: string;
    attribution_text?: string;
    illustrative_notice?: string;
  } | null;
  accommodation_media?: Array<{
    id: string;
    card_url?: string;
    alt_text?: string;
    caption?: string;
  }>;
}

export const CLUSTER_TO_DESTINATION_SLUG: Record<string, string> = {
  dalat: "da-lat",
  hanoi: "ha-noi",
  "danang-hoian": "da-nang-hoi-an",
};

export function resolveDestinationSlug(clusterKey?: string | null): string | null {
  if (!clusterKey) return null;
  return CLUSTER_TO_DESTINATION_SLUG[clusterKey] ?? null;
}

export function selectGovernedMediaForSlug(
  entry: WorkspaceGovernedMediaEntry | null,
  activeSlug: string | null,
): WorkspaceGovernedMedia | null {
  if (!activeSlug || !entry || entry.slug !== activeSlug) {
    return null;
  }
  return entry.data;
}

export function parseWorkspaceGovernedMedia(
  data: DestinationDetailMediaResponse,
): WorkspaceGovernedMedia {
  const actMap: Record<string, GovernedThumbnailMedia> = {};
  for (const act of data.representative_activities ?? []) {
    if (act.media?.thumbnail_url) {
      actMap[act.id] = {
        thumbnail_url: act.media.thumbnail_url,
        alt_text: act.media.alt_text,
        attribution_text: act.media.attribution_text,
        source_url: act.media.source_url,
        license_url: act.media.license_url,
      };
    }
  }

  const trMap: Record<string, GovernedThumbnailMedia> = {};
  for (const group of data.transport_previews ?? []) {
    for (const opt of group.options) {
      if (opt.illustrative_media?.thumbnail_url && !trMap[opt.mode]) {
        trMap[opt.mode] = {
          thumbnail_url: opt.illustrative_media.thumbnail_url,
          alt_text: opt.illustrative_media.alt_text,
          illustrative_notice: opt.illustrative_media.illustrative_notice,
        };
      }
    }
  }

  if (data.local_transfer_media?.thumbnail_url && !trMap.local) {
    trMap.local = {
      thumbnail_url: data.local_transfer_media.thumbnail_url,
      alt_text: data.local_transfer_media.alt_text,
      illustrative_notice: data.local_transfer_media.illustrative_notice,
    };
  }

  return {
    heroImage: data.hero_image ?? null,
    heroAttribution: data.governed_media?.[0]?.attribution_text ?? null,
    activityMediaById: actMap,
    transportMediaByMode: trMap,
    accommodationMedia: data.accommodation_media ?? [],
  };
}

export type GovernedMediaFetchFn = (
  input: string,
  init?: { cache?: RequestCache; signal?: AbortSignal },
) => Promise<{
  ok: boolean;
  json: () => Promise<unknown>;
}>;

export interface GovernedMediaLoadController {
  loadForSlug: (
    slug: string | null,
    onCommit: (entry: WorkspaceGovernedMediaEntry | null) => void,
  ) => () => void;
  abortAll: () => void;
}

export function createGovernedMediaLoader(
  fetchFn: GovernedMediaFetchFn,
): GovernedMediaLoadController {
  let latestRequestId = 0;
  let activeController: AbortController | null = null;

  const abortAll = () => {
    latestRequestId += 1;
    if (activeController) {
      activeController.abort();
      activeController = null;
    }
  };

  const loadForSlug = (
    slug: string | null,
    onCommit: (entry: WorkspaceGovernedMediaEntry | null) => void,
  ): (() => void) => {
    abortAll();
    if (!slug) {
      return () => {};
    }

    const requestId = latestRequestId;
    const controller = new AbortController();
    activeController = controller;

    void (async () => {
      try {
        const resp = await fetchFn(
          `/api/customer/concierge?action=destination-detail&slug=${encodeURIComponent(slug)}`,
          { cache: "no-store", signal: controller.signal },
        );
        if (controller.signal.aborted || requestId !== latestRequestId) {
          return;
        }
        if (!resp.ok) {
          onCommit(null);
          return;
        }
        const raw = (await resp.json()) as DestinationDetailMediaResponse;
        if (controller.signal.aborted || requestId !== latestRequestId) {
          return;
        }
        onCommit({
          slug,
          data: parseWorkspaceGovernedMedia(raw),
        });
      } catch {
        if (controller.signal.aborted || requestId !== latestRequestId) {
          return;
        }
        // Preserve clean fallback state on transient failure without surfacing stale destination imagery
        onCommit(null);
      }
    })();

    return () => {
      controller.abort();
      if (activeController === controller) {
        activeController = null;
      }
    };
  };

  return { loadForSlug, abortAll };
}
