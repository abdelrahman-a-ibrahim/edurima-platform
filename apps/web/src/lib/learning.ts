/**
 * The student's own groups and lectures, for Server Components (#129).
 * Forwards the visitor's cookies (request-time data): call inside <Suspense>.
 */
import "server-only";

import type { components } from "./api/schema";
import { userApi } from "./api/server";
import type { Loaded } from "./catalog";

export type MyCohort = components["schemas"]["MyCohortOut"];
export type MySession = components["schemas"]["SessionStatusOut"];

/** Load the groups the visitor is enrolled in, with each lecture's join status. */
export async function getMyCohorts(): Promise<Loaded<MyCohort[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/me/cohorts");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type MyCourse = components["schemas"]["MyCourseOut"];
export type MyCourseDetail = components["schemas"]["MyCourseDetailOut"];
export type MyLesson = components["schemas"]["MyLessonOut"];

/** The visitor's recorded courses with their progress (#15). */
export async function getMyCourses(): Promise<Loaded<MyCourse[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/me/courses");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** One recorded course with its lessons; "missing" when it isn't the visitor's. */
export async function getMyCourse(id: string): Promise<Loaded<MyCourseDetail>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/me/courses/{course_id}", {
      params: { path: { course_id: id } },
    });
    if (response.status === 404 || response.status === 422) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type MySeries = components["schemas"]["MySeriesOut"];

/** Series the visitor has a course of (#328); empty when they can't be loaded, so the
 *  courses still show, only without their series. */
export async function getMySeries(): Promise<MySeries[]> {
  try {
    const client = await userApi();
    const { data } = await client.GET("/me/series");
    return data ?? [];
  } catch {
    return [];
  }
}

/** The files of a lesson; empty when they can't be loaded (the video matters more). */
export async function getAttachments(
  lessonId: string,
): Promise<components["schemas"]["AttachmentOut"][]> {
  try {
    const client = await userApi();
    const { data } = await client.GET("/lessons/{lesson_id}/attachments", {
      params: { path: { lesson_id: lessonId } },
    });
    return data ?? [];
  } catch {
    return [];
  }
}

/**
 * The time this request is rendered at. Server Components render once per
 * request (after `connection()`), so reading the clock here is safe.
 */
export function requestTime(): number {
  return Date.now();
}

/** End time of a lecture (start + duration), in ms. */
export function endsAt(s: MySession): number {
  return new Date(s.starts_at).getTime() + s.duration_minutes * 60_000;
}

/** Lectures still to come (or running now), soonest first. */
export function upcoming(sessions: MySession[], now: number): MySession[] {
  return sessions
    .filter((s) => s.status !== "cancelled" && s.status !== "ended" && endsAt(s) > now)
    .sort((a, b) => a.starts_at.localeCompare(b.starts_at));
}

/** The next lecture across all groups, with its group. */
export function nextLecture(
  cohorts: MyCohort[],
  now: number,
): { cohort: MyCohort; session: MySession } | null {
  let best: { cohort: MyCohort; session: MySession } | null = null;
  for (const cohort of cohorts) {
    const first = upcoming(cohort.sessions, now)[0];
    if (first && (!best || first.starts_at < best.session.starts_at)) {
      best = { cohort, session: first };
    }
  }
  return best;
}
