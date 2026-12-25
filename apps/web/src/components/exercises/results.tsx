/** Results of one exercise, for admins (#376) and for the group's instructor (#405). */
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { ExerciseResults } from "@/lib/admin";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";

/** Each student's best try, and how many had each question right at first. */
export function ExerciseResultsView({
  results,
  locale,
  t,
}: {
  results: ExerciseResults;
  locale: Locale;
  t: Pick<
    Dictionary["adminExercises"],
    | "resultsTitle"
    | "noResults"
    | "student"
    | "bestTry"
    | "tries"
    | "lastTry"
    | "outOf"
    | "byQuestion"
    | "rightFirst"
  >;
}) {
  const n = (value: number) => formatNumber(value, locale);
  const students = results.students.length;
  return (
    <section className="border-stroke mt-12 border-t-2 pt-8">
      <h2 className="font-display text-2xl font-extrabold">{t.resultsTitle}</h2>
      {students === 0 && <p className="text-ink-muted mt-2">{t.noResults}</p>}
      {students > 0 && (
        <>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-start text-sm">
              <thead>
                <tr className="border-stroke border-b-2 text-start">
                  {[t.student, t.bestTry, t.tries, t.lastTry].map((head) => (
                    <th key={head} scope="col" className="px-3 py-2 text-start font-semibold">
                      {head}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {results.students.map((s) => (
                  <tr key={s.user_id} className="border-stroke border-b">
                    <td className="px-3 py-2">
                      <bdi>{s.name}</bdi>
                    </td>
                    <td className="px-3 py-2">
                      {interpolate(t.outOf, { n: n(s.best), total: n(s.total) })}
                    </td>
                    <td className="px-3 py-2">{n(s.tries)}</td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {formatDateTime(s.last_at, locale, "Africa/Cairo")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h3 className="font-display mt-8 text-xl font-bold">{t.byQuestion}</h3>
          <ol className="mt-3 flex flex-col gap-2">
            {results.questions.map((q, i) => (
              <li key={q.question_id} className="flex flex-wrap justify-between gap-x-6 text-sm">
                <span className="min-w-0">
                  {n(i + 1)}. {locale === "ar" ? q.prompt_ar : q.prompt_en}
                </span>
                <span className="text-ink-muted">
                  {interpolate(t.rightFirst, { n: n(q.right_first), total: n(students) })}
                </span>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}
