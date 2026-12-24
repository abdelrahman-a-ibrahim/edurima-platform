"use client";
/** Our admins choose the private group that teaches each live course to a class (#383). */
import Link from "next/link";
import { useRouter } from "next/navigation";

import { Select } from "@/components/admin/select";
import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

import { type Course, type OrganisationText, peopleProblem } from "./types";

type Group = Pick<
  components["schemas"]["AdminCohortOut"],
  "id" | "course_id" | "name_en" | "name_ar"
>;

export function ClassGroups({
  classId,
  courses,
  chosen,
  groups,
  locale,
  t,
}: {
  classId: string;
  /** The live courses of the class. */
  courses: Course[];
  /** The group of each course now, by course id. */
  chosen: Record<string, string>;
  /** Every private group. */
  groups: Group[];
  locale: Locale;
  t: OrganisationText & Pick<Dictionary, "adminCohorts">;
}) {
  const o = t.organisation;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const ar = locale === "ar";

  // Saved at once: there is nothing else to fill in.
  async function choose(courseId: string, cohortId: string) {
    const answer = await run<unknown>(() =>
      api.PUT("/admin/classes/{class_id}/courses/{course_id}/group", {
        params: { path: { class_id: classId, course_id: courseId } },
        body: { cohort_id: cohortId || null },
      }),
    );
    if (answer) router.refresh();
  }

  return (
    <section className="border-stroke bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5">
      <div>
        <h3 className="font-display text-lg font-bold">{o.groupsTitle}</h3>
        <p className="text-ink-muted mt-1 text-sm">{o.groupsBody}</p>
      </div>
      {problem && <Alert tone="error">{peopleProblem(t, problem)}</Alert>}
      {courses.map((course) => {
        const own = groups.filter((g) => g.course_id === course.id);
        const title = ar ? course.title_ar : course.title_en;
        return own.length > 0 ? (
          <Select
            key={course.id}
            label={title}
            value={chosen[course.id] ?? ""}
            disabled={busy}
            onChange={(e) => choose(course.id, e.target.value)}
          >
            <option value="">{o.noGroup}</option>
            {own.map((g) => (
              <option key={g.id} value={g.id}>
                {ar ? g.name_ar : g.name_en}
              </option>
            ))}
          </Select>
        ) : (
          <div key={course.id} className="text-sm">
            <p className="font-semibold">{title}</p>
            <p className="text-ink-muted">
              {o.noPrivateGroups}{" "}
              <Link href={`/${locale}/admin/cohorts`} className="text-accent font-semibold">
                {t.adminCohorts.title}
              </Link>
            </p>
          </div>
        );
      })}
    </section>
  );
}
