/**
 * The parts of a class's progress page (#384). Everything is counted by the API;
 * these only show it. Choosing a student is a link (`?student=`), so the page
 * works without JavaScript and can be bookmarked.
 */
import Link from "next/link";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { components } from "@/lib/api/schema";
import { cn } from "@/lib/cn";
import { formatDate, formatNumber, interpolate } from "@/lib/format";

type ClassProgress = components["schemas"]["ClassProgressOut"];
type Student = components["schemas"]["StudentProgressOut"];
type Props = { data: ClassProgress; locale: Locale; t: Dictionary["classProgress"] };

const CELL = "px-4 py-3";
const HEADING = "font-display mb-4 text-2xl font-extrabold";
/** relative: anything hidden inside stays inside, and can't widen the page on a phone. */
const BOX = "border-stroke bg-surface relative overflow-x-auto rounded-2xl border-2";

/** "3 of 12", or a dash when there is nothing to do. */
function outOf(done: number, all: number, locale: Locale, t: Props["t"]) {
  if (all === 0) return "—";
  return interpolate(t.outOf, { n: formatNumber(done, locale), all: formatNumber(all, locale) });
}

/** "75%" in the page's digits, or a dash. */
export function share(value: number | null, locale: Locale): string {
  if (value === null) return "—";
  return new Intl.NumberFormat(locale === "ar" ? "ar-EG" : "en", { style: "percent" }).format(
    value / 100,
  );
}

/** What a student did in all courses of the class together. */
function totals(student: Student) {
  const sum = (key: "lessons_done" | "exercises_done" | "right" | "asked" | "attended" | "held") =>
    student.courses.reduce((n, c) => n + c[key], 0);
  const asked = sum("asked");
  return {
    lessons: sum("lessons_done"),
    exercises: sum("exercises_done"),
    score: asked ? Math.floor((sum("right") * 100) / asked) : null,
    attended: sum("attended"),
    held: sum("held"),
  };
}

/** The whole class in up to five numbers; those without data are left out. */
export function ClassNumbers({ data, locale, t }: Props) {
  const s = data.summary;
  const tiles = [
    { label: t.active, value: outOf(s.active, s.students, locale, t), part: s.active / s.students },
    ...(
      [
        [t.lessons, s.lessons],
        [t.exercises, s.exercises],
        [t.score, s.score],
        [t.attendance, s.attendance],
      ] as const
    ).flatMap(([label, value]) =>
      value === null ? [] : [{ label, value: share(value, locale), part: value / 100 }],
    ),
  ];
  return (
    <dl className="grid grid-cols-2 gap-3 md:grid-cols-5">
      {tiles.map((tile) => (
        <div key={tile.label} className="border-stroke bg-surface rounded-2xl border-2 p-4">
          <dt className="text-ink-muted text-sm">{tile.label}</dt>
          <dd className="font-display mt-1 text-2xl font-extrabold">{tile.value}</dd>
          <dd aria-hidden className="bg-surface-2 mt-3 h-2 overflow-hidden rounded-full">
            <div className="bg-teal h-full" style={{ width: `${tile.part * 100}%` }} />
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** Every student in one line; the name opens the details. */
export function StudentTable({ data, locale, t, chosen }: Props & { chosen?: string }) {
  const lessons = data.courses.reduce((n, c) => n + c.lessons, 0);
  const exercises = data.courses.reduce((n, c) => n + c.exercises, 0);
  const lectures = data.summary.attendance !== null;
  const here = `/${locale}/organisations/${data.organisation_id}/classes/${data.id}/progress`;
  return (
    <section>
      <h2 className={HEADING}>{t.students}</h2>
      <div className={BOX}>
        <table className="w-full min-w-[40rem] text-sm">
          <thead className="bg-surface-2">
            <tr>
              {[
                t.student,
                t.lessons,
                t.exercises,
                t.score,
                ...(lectures ? [t.attendance] : []),
                t.lastActive,
              ].map((h) => (
                <th key={h} scope="col" className={cn(CELL, "text-start font-semibold")}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.students.map((s) => {
              const n = totals(s);
              return (
                <tr
                  key={s.member_id}
                  className={cn("border-stroke border-t", s.member_id === chosen && "bg-accent/10")}
                >
                  <th scope="row" className={cn(CELL, "text-start font-semibold")}>
                    <Link
                      href={`${here}?student=${s.member_id}#student`}
                      className="hover:text-accent underline"
                    >
                      <bdi>{s.full_name}</bdi>
                    </Link>
                  </th>
                  <td className={CELL}>{outOf(n.lessons, lessons, locale, t)}</td>
                  <td className={CELL}>{outOf(n.exercises, exercises, locale, t)}</td>
                  <td className={CELL}>{share(n.score, locale)}</td>
                  {lectures && <td className={CELL}>{outOf(n.attended, n.held, locale, t)}</td>}
                  <td className={CELL}>
                    {s.last_active ? (
                      formatDate(s.last_active, locale, "Africa/Cairo")
                    ) : (
                      <span className="text-ink-muted">{t.never}</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/** One student: each course, and each exercise with their best try. */
export function StudentPanel({ data, student, locale, t }: Props & { student: Student }) {
  const ar = locale === "ar";
  const results = new Map(student.results.map((r) => [r.exercise_id, r]));
  return (
    <section
      id="student"
      className="border-ink bg-surface scroll-mt-24 rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky-sm)]"
    >
      <h2 className="font-display text-2xl font-extrabold">
        <bdi>{student.full_name}</bdi>
      </h2>
      <ul className="mt-4 grid gap-4 md:grid-cols-2">
        {data.courses.map((course) => {
          const n = student.courses.find((c) => c.course_id === course.id);
          if (!n) return null;
          // A live course the school teaches itself, without exercises yet.
          const empty = course.lessons === 0 && n.held === 0 && course.exercises === 0;
          return (
            <li key={course.id} className="border-stroke rounded-2xl border-2 p-4">
              <h3 className="font-semibold">{ar ? course.title_ar : course.title_en}</h3>
              <p className="text-ink-muted mt-1 text-sm">
                {empty && t.nothingYet}
                {[
                  course.lessons > 0 &&
                    `${t.lessons}: ${outOf(n.lessons_done, course.lessons, locale, t)}`,
                  n.held > 0 && `${t.attendance}: ${outOf(n.attended, n.held, locale, t)}`,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              <ul className="mt-3 flex flex-col gap-1 text-sm">
                {data.exercises
                  .filter((e) => e.course_id === course.id)
                  .map((e) => {
                    const r = results.get(e.id);
                    return (
                      <li key={e.id} className="flex justify-between gap-3">
                        <span>{ar ? e.title_ar : e.title_en}</span>
                        <span className={cn("shrink-0", r ? "font-semibold" : "text-ink-muted")}>
                          {r ? outOf(r.right, r.total, locale, t) : t.notTried}
                        </span>
                      </li>
                    );
                  })}
              </ul>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** Each exercise and how the class did, so a teacher sees what to explain again. */
export function ExerciseTable({ data, locale, t }: Props) {
  if (data.exercises.length === 0) return null;
  const ar = locale === "ar";
  const course = new Map(data.courses.map((c) => [c.id, ar ? c.title_ar : c.title_en]));
  return (
    <section>
      <h2 className={HEADING}>{t.byExercise}</h2>
      <div className={BOX}>
        <table className="w-full min-w-[34rem] text-sm">
          <thead className="bg-surface-2">
            <tr>
              {[t.exercise, t.course, t.doneBy, t.score].map((h) => (
                <th key={h} scope="col" className={cn(CELL, "text-start font-semibold")}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.exercises.map((e) => (
              <tr key={e.id} className="border-stroke border-t">
                <th scope="row" className={cn(CELL, "text-start font-semibold")}>
                  {ar ? e.title_ar : e.title_en}
                </th>
                <td className={CELL}>{course.get(e.course_id)}</td>
                <td className={CELL}>{outOf(e.done_by, data.students.length, locale, t)}</td>
                <td className={CELL}>{share(e.score, locale)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-ink-muted mt-3 text-sm">{t.scoreHint}</p>
    </section>
  );
}
