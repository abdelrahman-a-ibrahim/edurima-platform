/** What the organisation components share (#382). */
import type { Dictionary } from "@/i18n/get-dictionary";
import type { components } from "@/lib/api/schema";
import { errorMessage, type Problem } from "@/lib/api/errors";

export type OrganisationText = Pick<Dictionary, "organisation" | "errors">;
export type Person = components["schemas"]["PersonOut"];
export type Credentials = components["schemas"]["CredentialsOut"];
export type Course = components["schemas"]["CourseOut"];

/** The message for a problem, with the names it is about when the API sends them. */
export function peopleProblem(t: OrganisationText, problem: Problem): string {
  const { usernames, students } = problem as { usernames?: string[]; students?: string[] };
  const names = usernames ?? students;
  // A school's ages differ from those of the section on our site.
  const message =
    problem.reason === "age_out_of_range" ? t.organisation.wrongAge : errorMessage(t, problem);
  return names?.length ? `${message} ${names.join(" · ")}` : message;
}
