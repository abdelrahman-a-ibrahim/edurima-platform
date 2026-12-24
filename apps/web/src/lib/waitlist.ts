/**
 * The visitor's place on a cohort's waitlist, for Server Components (#130).
 *
 * Forwards the visitor's cookies (request-time data): call inside <Suspense>,
 * after requireUser so the session is fresh.
 */
import "server-only";

import type { components } from "./api/schema";
import { userApi } from "./api/server";

export type WaitlistPlace = components["schemas"]["WaitlistOut"];

/** The place of the visitor (or of their child), or null when they aren't on the list (or it can't be loaded). */
export async function getWaitlistPlace(
  cohortId: string,
  studentId?: string,
): Promise<WaitlistPlace | null> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/cohorts/{cohort_id}/waitlist", {
      params: { path: { cohort_id: cohortId }, query: { student_id: studentId } },
    });
    return response.ok && data ? data : null;
  } catch {
    // API unreachable: behave as "not on the list"; checkout re-checks anyway.
    return null;
  }
}
