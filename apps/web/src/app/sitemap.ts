import type { MetadataRoute } from "next";

import { productionWebOrigin } from "@/lib/site-origin";

export default function sitemap(): MetadataRoute.Sitemap {
  return ["/", "/destinations", "/discover", "/terms", "/privacy", "/refund-policy", "/support"].map((path) => ({
    url: new URL(path, productionWebOrigin).href,
  }));
}
