/** The exercises of a course, on its admin page: a list that opens the editor (#376). */
import Link from "next/link";

import { buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { AdminExercise } from "@/lib/admin";
import { cn } from "@/lib/cn";
import { formatNumber, interpolate } from "@/lib/format";

export function Exercises({
  courseId,
  exercises,
  locale,
  t,
}: {
  courseId: string;
  /** Null when they couldn't be loaded. */
  exercises: AdminExercise[] | null;
  locale: Locale;
  t: Dictionary["adminExercises"];
}) {
  const n = (value: number) => formatNumber(value, locale);
  const base = `/${locale}/admin/courses/${courseId}/exercises`;
  return (
    <section className="border-stroke mt-12 border-t-2 pt-8" aria-labelledby="course-exercises">
      <h2 id="course-exercises" className="font-display text-2xl font-extrabold">
        {t.title}
      </h2>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.body}</p>
      {!exercises && <p className="text-ink-muted mt-4">{t.unavailable}</p>}
      {exercises?.length === 0 && <p className="text-ink-muted mt-4">{t.none}</p>}
      <ul className="mt-4 flex flex-col gap-2">
        {exercises?.map((e) => (
          <li key={e.id}>
            <Link
              href={`${base}/${e.id}` as "/"}
              className="border-stroke bg-surface hover:border-accent flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-2xl border-2 p-4"
            >
              <span className="font-semibold">{locale === "ar" ? e.title_ar : e.title_en}</span>
              <span className="text-ink-muted flex flex-wrap gap-x-4 text-sm">
                <span className={cn("font-semibold", e.published && "text-teal-ink")}>
                  {e.published ? t.published : t.draft}
                </span>
                {e.after_lecture && (
                  <span>{interpolate(t.lectureShort, { n: n(e.after_lecture) })}</span>
                )}
                <span>{interpolate(t.questionCount, { n: n(e.questions?.length ?? 0) })}</span>
                <span>{interpolate(t.counts, { tried: n(e.tried), solved: n(e.solved) })}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <Link href={`${base}/new` as "/"} className={buttonClass("secondary", "mt-4")}>
        {t.add}
      </Link>
    </section>
  );
}
