import { buildBackendHeaders, resolveBackendConfig } from "./backend-origin.ts";
import { TRAVEL_REGIONS } from "./travel-regions.ts";

const FALLBACK_TITLE = "Thông tin điểm đến";

export async function getDestinationTitle(slug: string): Promise<string> {
  if (!/^[a-z0-9-]{2,80}$/.test(slug)) return FALLBACK_TITLE;

  const region = TRAVEL_REGIONS.find((entry) => entry.slug === slug || entry.key === slug);
  if (region) return region.name;

  try {
    const config = resolveBackendConfig();
    const response = await fetch(`${config.origin}/api/v1/concierge/destinations/${slug}`, {
      headers: buildBackendHeaders(config, { Accept: "application/json" }),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(2500),
    });
    if (!response.ok) return FALLBACK_TITLE;

    const detail = await response.json() as { name?: unknown } | null;
    return typeof detail?.name === "string" && detail.name.trim() ? detail.name.trim() : FALLBACK_TITLE;
  } catch {
    return FALLBACK_TITLE;
  }
}