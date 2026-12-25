/** Write or change an exercise, and see how students did (#376). ``new`` starts an empty one. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ExerciseEditor } from "@/components/admin/exercise-editor";
import { ExerciseResultsView } from "@/components/exercises/results";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getCourse, getExerciseResults, listExercises, listLessons } from "@/lib/admin";

type Params = PageProps<"/[lang]/admin/courses/[id]/exercises/[exerciseId]">["params"];

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminExercises.title };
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
      {results?.ok && <ExerciseResultsView results={results.data} locale={locale} t={a} />}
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
