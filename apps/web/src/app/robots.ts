/** robots.txt (#95): allow crawling of public pages; keep private areas out of search. */
import type { MetadataRoute } from "next";
import { connection } from "next/server";

import { siteUrl } from "@/lib/runtime-config";

export default async function robots(): Promise<MetadataRoute.Robots> {
  // Render per request so the site URL comes from the runtime environment.
  await connection();
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      disallow: ["dashboard", "learn", "checkout"].flatMap((area) => [
        `/ar/${area}`,
        `/en/${area}`,
      ]),
    },
    sitemap: `${siteUrl()}/sitemap.xml`,
  };
}
