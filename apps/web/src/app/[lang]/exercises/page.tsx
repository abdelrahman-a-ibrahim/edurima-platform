/** Every exercise of the student's courses, course by course (#376). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ExerciseList } from "@/components/exercises/exercise-list";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getMyExercises } from "@/lib/exercises";
import { requireUser } from "@/lib/session";

/** Private page: titled, never indexed. */
export async function generateMetadata({
  params,
}: PageProps<"/[lang]/exercises">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).exercises.title, robots: { index: false } };
}

/** The visitor's exercises (request-time data). */
async function Exercises({ locale }: { locale: Locale }) {
  await connection();
  await requireUser(locale, `/${locale}/exercises`);
  const [t, exercises] = await Promise.all([getDictionary(locale), getMyExercises()]);
  if (!exercises) return <p className="text-ink-muted">{t.exercises.unavailable}</p>;
  if (exercises.length === 0) return <p className="text-ink-muted">{t.exercises.none}</p>;
  const courses = [...new Set(exercises.map((e) => e.course_id))];
  return (
    <div className="flex flex-col gap-10">
      {courses.map((id) => {
        const own = exercises.filter((e) => e.course_id === id);
        return (
          <section key={id}>
            <h2 className="font-display mb-3 text-2xl font-bold">
              {locale === "ar" ? own[0]!.course_title_ar : own[0]!.course_title_en}
            </h2>
            <ExerciseList exercises={own} locale={locale} t={t.exercises} />
          </section>
        );
      })}
    </div>
  );
}

export default async function ExercisesPage({ params }: PageProps<"/[lang]/exercises">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-3xl px-4 py-12">
      <Link href={`/${lang}/dashboard`} className="text-accent text-sm font-semibold">
        {t.nav.dashboard}
      </Link>
      <h1 className="font-display mt-2 mb-8 text-4xl font-extrabold">{t.exercises.title}</h1>
      <Suspense fallback={<div className="bg-surface-2 h-64 animate-pulse rounded-3xl" />}>
        <Exercises locale={lang} />
      </Suspense>
    </section>
  );
}
