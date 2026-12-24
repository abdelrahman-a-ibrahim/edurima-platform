/**
 * Points and the weekly board of students aged 9 to 17, for Server Components
 * (#377). Forwards the visitor's cookies: call inside <Suspense>. Null means
 * "not for this visitor": adults, points switched off, or not loaded.
 */
import "server-only";

import type { components } from "./api/schema";
import { userApi } from "./api/server";

export type MyPoints = components["schemas"]["MyPointsOut"];
export type Board = components["schemas"]["BoardOut"];
export type PointValues = components["schemas"]["PointValues"];
export type AdminBoardRow = components["schemas"]["AdminBoardRowOut"];
export type Week = "this" | "last";

/** The answer's data, or null for any kind of "no". */
async function load<T>(
  call: (client: Awaited<ReturnType<typeof userApi>>) => Promise<{ data?: T }>,
): Promise<T | null> {
  try {
    return (await call(await userApi())).data ?? null;
  } catch {
    return null;
  }
}

/** The visitor's own points. */
export function getMyPoints(): Promise<MyPoints | null> {
  return load((c) => c.GET("/me/points"));
}

/** The board of the visitor's own age group. */
export function getMyBoard(week: Week): Promise<Board | null> {
  return load((c) => c.GET("/me/board", { params: { query: { week } } }));
}

/** A child's points, for the guardian. */
export function getChildPoints(childId: string): Promise<MyPoints | null> {
  return load((c) =>
    c.GET("/family/children/{child_id}/points", { params: { path: { child_id: childId } } }),
  );
}

/** What each thing is worth (admin). */
export function getPointSettings(): Promise<PointValues | null> {
  return load((c) => c.GET("/admin/points/settings"));
}

/** One group's board with real names (admin). */
export function getAdminBoard(group: Board["group"], week: Week): Promise<AdminBoardRow[] | null> {
  return load((c) => c.GET("/admin/points/board", { params: { query: { group, week } } }));
}
