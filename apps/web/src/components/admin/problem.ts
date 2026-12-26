/**
 * Admin error messages (#113): the API sends a stable `reason` for rule
 * violations (e.g. "no_lectures"); these map them to the admin's language.
 */
import type { Dictionary } from "@/i18n/get-dictionary";
import { errorMessage, type Problem } from "@/lib/api/errors";

const REASONS: Record<string, keyof Dictionary["adminCohorts"]> = {
  slug_taken: "errSlugTaken",
  no_lectures: "errNoLectures",
  no_price: "errNoPrice",
  has_students: "errHasStudents",
  below_seats_taken: "errBelowSeats",
  not_scheduled: "errNotScheduled",
  cohort_closed: "errClosed",
  unknown_user: "errUnknownUser",
  not_instructor: "errNotInstructor",
  already_assigned: "errAlreadyAssigned",
  past_date: "errPastDate",
  early_not_lower: "errEarlyNotLower",
  not_for_sale: "errNotForSale",
};

/** Message for an admin API error. */
export function adminProblem(
  t: Pick<Dictionary, "adminCohorts" | "errors">,
  problem: Problem | undefined,
): string {
  const key = problem?.reason ? REASONS[problem.reason] : undefined;
  return key ? t.adminCohorts[key] : errorMessage(t, problem);
}
