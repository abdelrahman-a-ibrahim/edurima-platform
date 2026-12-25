/**
 * sitemap.xml (#95): every public page in both languages, with hreflang
 * alternates. Cohort pages are added when the API is reachable at request
 * time; if it isn't, the static pages are still listed.
 */
import type { MetadataRoute } from "next";
import { connection } from "next/server";

import { locales } from "@/i18n/config";
import { isAvailable } from "@/config/features";
import { AUDIENCES } from "@/config/institutions";
import { AGE_GROUPS, SECONDARY } from "@/config/nextgen";
import {
  listCohorts,
  listGames,
  listRecordedCourses,
  listSeries,
  listYoungCourses,
} from "@/lib/catalog";
import { siteUrl } from "@/lib/runtime-config";

const STATIC_PATHS = [
  "",
  "/courses",
  "/courses/recorded",
  "/courses/workshops",
  "/labs",
  "/nextgen",
  ...AGE_GROUPS.map((g) => `/nextgen/${g.slug}`),
  `/nextgen/${SECONDARY}`,
  "/nextgen/games",
  "/institutions",
  ...AUDIENCES.map((a) => `/institutions/${a.slug}`),
  "/institutions/curriculum",
  "/help",
  "/signup",
  "/login",
  "/legal/terms",
  "/legal/privacy",
  "/legal/refunds",
  "/legal/cookies",
  "/legal/young",
];

/** One entry per path, with Arabic and English alternates. */
function entry(path: string): MetadataRoute.Sitemap[number] {
  const SITE = siteUrl();
  return {
    url: `${SITE}/ar${path}`,
    alternates: { languages: Object.fromEntries(locales.map((l) => [l, `${SITE}/${l}${path}`])) },
  };
}

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  await connection();
  // Live courses and workshops both have cohort pages.
  const lists = await Promise.all([listCohorts("live"), listCohorts("workshop")]);
  const cohortPaths = lists
    .flatMap((l) => (l.ok ? l.data : []))
    .map((c) => `/courses/live/${c.slug}`);
  const recorded = isAvailable("recordedCourses") ? await listRecordedCourses() : null;
  const recordedPaths = recorded?.ok ? recorded.data.map((c) => `/courses/recorded/${c.slug}`) : [];
  const series = isAvailable("series") ? await listSeries() : null;
  const seriesPaths = series?.ok ? series.data.map((s) => `/courses/series/${s.slug}`) : [];
  const young = await listYoungCourses();
  const games = await listGames();
  const gamePaths = games.ok ? games.data.map((g) => `/nextgen/games/${g.slug}`) : [];
  const youngPaths = young.ok ? young.data.map((c) => `/nextgen/courses/${c.slug}`) : [];
  return [
    ...STATIC_PATHS,
    ...cohortPaths,
    ...recordedPaths,
    ...seriesPaths,
    ...youngPaths,
    ...gamePaths,
  ].map(entry);
}
