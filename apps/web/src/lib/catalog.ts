/**
 * Public catalog data for Server Components (live courses, workshops and their cohorts).
 *
 * Calls the API's public /catalog endpoints (cached there for 30 s). These are
 * request-time reads: pages call them inside <Suspense> after `connection()`,
 * so builds never need the API to be reachable.
 */
import "server-only";

import type { components } from "./api/schema";
import { publicApi } from "./api/server";

export type CohortSummary = components["schemas"]["CohortSummaryOut"];
export type CohortDetail = components["schemas"]["CohortDetailOut"];

/** Result of a catalog read: data, "missing" (404) or "unavailable" (API down). */
export type Loaded<T> = { ok: true; data: T } | { ok: false; reason: "missing" | "unavailable" };

/** Product kinds sold as cohorts: live courses and live workshops (docs/glossary.md). */
export type CohortKind = "live" | "workshop";

/** List open cohorts of one kind (first page; the catalog is small for now). */
export async function listCohorts(kind: CohortKind): Promise<Loaded<CohortSummary[]>> {
  try {
    const { data, response } = await publicApi.GET("/catalog/cohorts", {
      params: { query: { limit: 50, kind } },
    });
    return response.ok && data
      ? { ok: true, data: data.items }
      : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Get one cohort's page data by slug. */
export async function getCohort(slug: string): Promise<Loaded<CohortDetail>> {
  try {
    const { data, response } = await publicApi.GET("/catalog/cohorts/{slug}", {
      params: { path: { slug } },
    });
    if (response.status === 404) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type RecordedCourse = components["schemas"]["RecordedCourseOut"];
export type RecordedCourseDetail = components["schemas"]["RecordedCourseDetailOut"];

/** Recorded courses on sale (#30). */
export async function listRecordedCourses(): Promise<Loaded<RecordedCourse[]>> {
  try {
    const { data, response } = await publicApi.GET("/catalog/recorded-courses");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** One recorded course with its outline, by slug. */
export async function getRecordedCourse(slug: string): Promise<Loaded<RecordedCourseDetail>> {
  try {
    const { data, response } = await publicApi.GET("/catalog/recorded-courses/{slug}", {
      params: { path: { slug } },
    });
    if (response.status === 404) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type SeriesSummary = components["schemas"]["SeriesOut"];
export type SeriesDetail = components["schemas"]["SeriesDetailOut"];
export type SeriesBadge = components["schemas"]["SeriesBadgeOut"];

/** Series of courses on sale (#325). */
export async function listSeries(): Promise<Loaded<SeriesSummary[]>> {
  try {
    const { data, response } = await publicApi.GET("/catalog/series");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** One series with its courses and their groups, by slug. */
export async function getSeries(slug: string): Promise<Loaded<SeriesDetail>> {
  try {
    const { data, response } = await publicApi.GET("/catalog/series/{slug}", {
      params: { path: { slug } },
    });
    if (response.status === 404) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type YoungCourse = components["schemas"]["YoungCourseOut"];
export type YoungCourseDetail = components["schemas"]["YoungCourseDetailOut"];

/** Courses for ages 9 to 17 (#370). */
export async function listYoungCourses(): Promise<Loaded<YoungCourse[]>> {
  try {
    const { data, response } = await publicApi.GET("/catalog/young-courses");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** One of them with its curriculum and groups, by slug. */
export async function getYoungCourse(slug: string): Promise<Loaded<YoungCourseDetail>> {
  try {
    const { data, response } = await publicApi.GET("/catalog/young-courses/{slug}", {
      params: { path: { slug } },
    });
    if (response.status === 404) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type Game = components["schemas"]["GameOut"];
export type GameDetail = components["schemas"]["GameDetailOut"];

/** Published games for ages 9 to 17 (#406). */
export async function listGames(): Promise<Loaded<Game[]>> {
  try {
    const { data, response } = await publicApi.GET("/catalog/games");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** One of them, by slug. */
export async function getGame(slug: string): Promise<Loaded<GameDetail>> {
  try {
    const { data, response } = await publicApi.GET("/catalog/games/{slug}", {
      params: { path: { slug } },
    });
    if (response.status === 404) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}
