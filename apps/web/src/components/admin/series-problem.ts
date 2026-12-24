/** Messages for the rules the API applies to series (#324). */
import type { Dictionary } from "@/i18n/get-dictionary";
import { errorMessage, type Problem } from "@/lib/api/errors";

const REASONS: Record<string, keyof Dictionary["adminSeries"]> = {
  slug_taken: "errSlugTaken",
  missing_summary: "errMissingSummary",
  series_not_ready: "errNotReady",
  young_course: "errYoungCourse",
  course_in_series: "errCourseTaken",
  unknown_course: "errUnknownCourse",
};

export function seriesProblem(
  t: Pick<Dictionary, "adminSeries" | "errors">,
  problem: Problem,
): string {
  const key = problem.reason ? REASONS[problem.reason] : undefined;
  return key ? t.adminSeries[key] : errorMessage(t, problem);
}
