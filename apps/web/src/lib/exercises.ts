/**
 * The visitor's exercises, for Server Components (#376). Forwards the cookies
 * (request-time data): call inside <Suspense>. Right answers are not in this
 * data until the student's last try: the API leaves them out.
 */
import "server-only";

import type { components } from "./api/schema";
import { userApi } from "./api/server";

export type Exercise = components["schemas"]["ExerciseOut"];
export type ExerciseDetail = components["schemas"]["ExerciseDetailOut"];

/** Every exercise of the visitor's courses, closed ones too; null when they can't be loaded. */
export async function getMyExercises(): Promise<Exercise[] | null> {
  try {
    const { data } = await (await userApi()).GET("/me/exercises");
    return data ?? null;
  } catch {
    return null;
  }
}

/** One exercise with its questions, or why it can't be shown. */
export async function getExercise(
  id: string,
): Promise<ExerciseDetail | "missing" | "closed" | "unavailable"> {
  try {
    const { data, response } = await (
      await userApi()
    ).GET("/exercises/{exercise_id}", { params: { path: { exercise_id: id } } });
    if (data) return data;
    if (response.status === 404 || response.status === 422) return "missing";
    return response.status === 409 ? "closed" : "unavailable";
  } catch {
    return "unavailable";
  }
}
