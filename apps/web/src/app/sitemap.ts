import type { MetadataRoute } from "next";

import { productionWebOrigin } from "@/lib/site-origin";
import { TRAVEL_REGIONS } from "@/lib/travel-regions";

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    "/",
    "/destinations",
    "/discover",
    ...TRAVEL_REGIONS.map((region) => `/destinations/${region.slug}`),
    "/terms",
    "/privacy",
    "/refund-policy",
    "/support",
  ].map((path) => ({ url: new URL(path, productionWebOrigin).href }));
}
