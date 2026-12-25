/** The groups an instructor teaches, and their results (#405): reads for Server Components. */
import "server-only";

import { userApi } from "./api/server";
import type { components } from "./api/schema";
import type { Loaded } from "./catalog";

type Schemas = components["schemas"];
export type TaughtGroup = Schemas["TaughtGroupOut"];
export type GroupMessage = Schemas["CohortMessageOut"];
export type GroupResults = Schemas["GroupResultsOut"];
export type GroupExerciseResults = Schemas["GroupExerciseResultsOut"];

type Client = Awaited<ReturnType<typeof userApi>>;

/** One read; "missing" also when the visitor doesn't teach the group. */
async function load<T>(
  call: (client: Client) => Promise<{ data?: T; response: Response }>,
): Promise<Loaded<T>> {
  try {
    const { data, response } = await call(await userApi());
    if (response.ok && data !== undefined) return { ok: true, data };
    const missing = response.status === 404 || response.status === 422;
    return { ok: false, reason: missing ? "missing" : "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Every group the visitor is assigned to. */
export function getTaughtGroups(): Promise<Loaded<TaughtGroup[]>> {
  return load((c) => c.GET("/instructor/groups"));
}

/** What the students said about each lecture, without names (#437). */
export function getGroupFeedback(id: string): Promise<Loaded<Schemas["LectureFeedbackOut"][]>> {
  return load((c) =>
    c.GET("/cohorts/{cohort_id}/feedback", { params: { path: { cohort_id: id } } }),
  );
}

/** Students and exercises of one group. */
export function getGroupResults(id: string): Promise<Loaded<GroupResults>> {
  return load((c) =>
    c.GET("/instructor/groups/{cohort_id}", { params: { path: { cohort_id: id } } }),
  );
}

/** One exercise in one group. */
export function getGroupExercise(
  id: string,
  exerciseId: string,
): Promise<Loaded<GroupExerciseResults>> {
  return load((c) =>
    c.GET("/instructor/groups/{cohort_id}/exercises/{exercise_id}", {
      params: { path: { cohort_id: id, exercise_id: exerciseId } },
    }),
  );
}

/** What was written to a group (#433); null when it can't be loaded. */
export async function getGroupMessages(id: string): Promise<GroupMessage[] | null> {
  const found = await load((c) =>
    c.GET("/cohorts/{cohort_id}/messages", { params: { path: { cohort_id: id } } }),
  );
  return found.ok ? found.data : null;
}
