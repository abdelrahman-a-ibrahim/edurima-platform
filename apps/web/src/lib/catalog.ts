/**
 * Public catalog data for Server Components (live courses and their cohorts).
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

/** List open live-course cohorts (first page; the catalog is small for now). */
export async function listCohorts(): Promise<Loaded<CohortSummary[]>> {
  try {
    const { data, response } = await publicApi.GET("/catalog/cohorts", {
      params: { query: { limit: 50 } },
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
