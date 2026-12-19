import type { MetadataRoute } from "next";

import { productionWebOrigin } from "@/lib/site-origin";

/** Public planning pages are open to search engines; personal and staff areas are not. */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      disallow: ["/account", "/admin", "/api/", "/checkout", "/creative-lab", "/journey/"],
    },
    sitemap: new URL("/sitemap.xml", productionWebOrigin).href,
  };
}
