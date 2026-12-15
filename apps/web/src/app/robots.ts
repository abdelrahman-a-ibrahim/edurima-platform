/** robots.txt (#95): allow crawling of public pages; keep private areas out of search. */
import type { MetadataRoute } from "next";

const SITE = process.env.NEXT_PUBLIC_SITE_URL ?? "https://learn.edurima.com";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: "/",
      disallow: ["/ar/dashboard", "/en/dashboard", "/ar/checkout", "/en/checkout"],
    },
    sitemap: `${SITE}/sitemap.xml`,
  };
}
