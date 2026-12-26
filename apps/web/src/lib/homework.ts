/**
 * Homework (#456), for Server Components: the student's list and one homework,
 * a child's list, and what a group's staff see. Forwards the visitor's cookies
 * (request-time data): call inside <Suspense>.
 */
import "server-only";

import type { components } from "./api/schema";
import { userApi } from "./api/server";
import type { Loaded } from "./catalog";

type Schemas = components["schemas"];
export type MyHomework = Schemas["MyHomeworkOut"];
export type MyHomeworkDetail = Schemas["MyHomeworkDetailOut"];
export type GroupHomework = Schemas["HomeworkOut"];
export type HomeworkWorks = Schemas["WorksOut"];

type Client = Awaited<ReturnType<typeof userApi>>;

/** One read; "missing" also when the visitor may not see it. */
async function load<T>(
  call: (client: Client) => Promise<{ data?: T; response: Response }>,
): Promise<Loaded<T>> {
  try {
    const { data, response } = await call(await userApi());
    if (response.ok && data !== undefined) return { ok: true, data };
    const missing = [403, 404, 422].includes(response.status);
    return { ok: false, reason: missing ? "missing" : "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Homework of the visitor's groups; empty when it can't be loaded (the lectures matter more). */
export async function getMyHomework(): Promise<MyHomework[]> {
  const found = await load((c) => c.GET("/me/homework"));
  return found.ok ? found.data : [];
}

/** The same list of the visitor's own child. */
export async function getChildHomework(childId: string): Promise<MyHomework[]> {
  const found = await load((c) =>
    c.GET("/family/children/{child_id}/homework", { params: { path: { child_id: childId } } }),
  );
  return found.ok ? found.data : [];
}

/** One homework with the visitor's own work. */
export function getHomework(id: string): Promise<Loaded<MyHomeworkDetail>> {
  return load((c) => c.GET("/homework/{homework_id}", { params: { path: { homework_id: id } } }));
}

/** A group's homework, for its staff; null when it can't be loaded. */
export async function getGroupHomework(cohortId: string): Promise<GroupHomework[] | null> {
  const found = await load((c) =>
    c.GET("/cohorts/{cohort_id}/homework", { params: { path: { cohort_id: cohortId } } }),
  );
  return found.ok ? found.data : null;
}

/** Everything handed in for one homework, for the group's staff. */
export function getWorks(id: string): Promise<Loaded<HomeworkWorks>> {
  return load((c) =>
    c.GET("/homework/{homework_id}/works", { params: { path: { homework_id: id } } }),
  );
}
