/** Write or change an exercise, and see how students did (#376). ``new`` starts an empty one. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ExerciseEditor } from "@/components/admin/exercise-editor";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import {
  type ExerciseResults,
  getCourse,
  getExerciseResults,
  listExercises,
  listLessons,
} from "@/lib/admin";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";

type Params = PageProps<"/[lang]/admin/courses/[id]/exercises/[exerciseId]">["params"];

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminExercises.title };
}

/** Each student's best try, and how many had each question right at first. */
function Results({
  results,
  locale,
  t,
}: {
  results: ExerciseResults;
  locale: Locale;
  t: Dictionary["adminExercises"];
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

/** The editor with what is stored now (request-time data). */
async function EditExercise({ params }: { params: Params }) {
  await connection();
  const { lang, id, exerciseId } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  const isNew = exerciseId === "new";
  const [t, course, exercises, results] = await Promise.all([
    getDictionary(locale),
    getCourse(id),
    listExercises(id),
    isNew ? null : getExerciseResults(exerciseId),
  ]);
  const a = t.adminExercises;
  if (!course.ok && course.reason === "missing") notFound();
  if (!course.ok || !exercises.ok) return <p className="text-ink-muted">{a.unavailable}</p>;
  const exercise = exercises.data.find((e) => e.id === exerciseId) ?? null;
  if (!exercise && !isNew) notFound();
  const live = course.data.kind !== "recorded";
  const lessons = live ? null : await listLessons(id);
  const ar = locale === "ar";
  return (
    <div className="max-w-4xl">
      <Link href={`/${locale}/admin/courses/${id}`} className="text-accent text-sm font-semibold">
        {ar ? course.data.title_ar : course.data.title_en}
      </Link>
      <h1 className="font-display mt-2 mb-6 text-3xl font-extrabold">
        {exercise ? (ar ? exercise.title_ar : exercise.title_en) : a.add}
      </h1>
      <ExerciseEditor
        key={exerciseId}
        courseId={id}
        exercise={exercise}
        lessons={(lessons?.ok ? lessons.data : []).map((x) => ({
          id: x.id,
          title: ar ? x.title_ar : x.title_en,
        }))}
        live={live}
        locale={locale}
        t={{ adminExercises: a, errors: t.errors }}
      />
      {results?.ok && <Results results={results.data} locale={locale} t={a} />}
    </div>
  );
}

export default function EditExercisePage({
  params,
}: PageProps<"/[lang]/admin/courses/[id]/exercises/[exerciseId]">) {
  return (
    <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-2xl" />}>
      <EditExercise params={params} />
    </Suspense>
  );
}
