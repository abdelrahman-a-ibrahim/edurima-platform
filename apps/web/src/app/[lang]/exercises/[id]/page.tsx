/** One exercise: its questions, and the result of each try (#376). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ExerciseForm } from "@/components/exercises/exercise-form";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getExercise } from "@/lib/exercises";
import { requireUser } from "@/lib/session";

type Params = PageProps<"/[lang]/exercises/[id]">["params"];

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).exercises.one, robots: { index: false } };
}

/** The exercise as the visitor may see it (request-time data). */
async function Exercise({ params }: { params: Params }) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  await requireUser(locale, `/${locale}/exercises/${id}`);
  const [t, exercise] = await Promise.all([getDictionary(locale), getExercise(id)]);
  if (exercise === "missing") notFound();
  const back = (
    <Link href={`/${locale}/exercises`} className="text-accent text-sm font-semibold">
      {t.exercises.all}
    </Link>
  );
  if (typeof exercise === "string") {
    return (
      <>
        {back}
        <p className="mt-4 text-lg">
          {exercise === "closed" ? t.errors.conflict_exercise_closed : t.exercises.unavailable}
        </p>
      </>
    );
  }
  const ar = locale === "ar";
  return (
    <>
      {back}
      <p className="text-ink-muted mt-4 text-sm">
        {ar ? exercise.course_title_ar : exercise.course_title_en}
      </p>
      <h1 className="font-display mb-6 text-3xl font-extrabold sm:text-4xl">
        {ar ? exercise.title_ar : exercise.title_en}
      </h1>
      <ExerciseForm
        initial={exercise}
        locale={locale}
        t={{ exercises: t.exercises, errors: t.errors }}
      />
    </>
  );
}

export default function ExercisePage({ params }: PageProps<"/[lang]/exercises/[id]">) {
  return (
    <section className="mx-auto w-full max-w-3xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Exercise params={params} />
      </Suspense>
    </section>
  );
}
