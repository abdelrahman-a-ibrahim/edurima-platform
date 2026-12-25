/** /learn/[courseId] (#15): a recorded course, its lessons and the progress. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ExerciseList } from "@/components/exercises/exercise-list";
import { ContinueButton, CourseProgress } from "@/components/learning/course-progress";
import { LessonList } from "@/components/learning/lesson-list";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getMyExercises } from "@/lib/exercises";
import { getMyCourse } from "@/lib/learning";
import { requireUser } from "@/lib/session";

type Params = PageProps<"/[lang]/learn/[courseId]">["params"];

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).learn.recorded, robots: { index: false } };
}

/** The visitor's own view of the course (request-time data). */
async function Course({ params }: { params: Params }) {
  await connection();
  const { lang, courseId } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  await requireUser(locale, `/${locale}/learn/${courseId}`);
  const [t, result, all] = await Promise.all([
    getDictionary(locale),
    getMyCourse(courseId),
    getMyExercises(),
  ]);
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{t.learn.unavailable}</p>;
  const course = result.data;
  const exercises = (all ?? []).filter((e) => e.course_id === course.id);
  const finished = course.lessons_total > 0 && course.lessons_done === course.lessons_total;

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-4">
        <Link href={`/${locale}/dashboard`} className="text-accent text-sm font-semibold">
          {t.learn.back}
        </Link>
        <h1 className="font-display text-4xl font-extrabold">
          {locale === "ar" ? course.title_ar : course.title_en}
        </h1>
        {course.lessons_total > 0 && <CourseProgress course={course} locale={locale} t={t.learn} />}
        {finished ? (
          <p className="text-teal font-semibold">{t.learn.courseDone}</p>
        ) : (
          <div>
            <ContinueButton course={course} locale={locale} t={t.learn} />
          </div>
        )}
      </header>
      <section>
        <h2 className="font-display mb-3 text-2xl font-extrabold">{t.learn.lessons}</h2>
        {course.lessons.length === 0 && <p className="text-ink-muted">{t.learn.empty}</p>}
        <LessonList courseId={course.id} lessons={course.lessons} locale={locale} t={t.learn} />
      </section>
      {exercises.length > 0 && (
        <section>
          <h2 className="font-display mb-3 text-2xl font-extrabold">{t.exercises.title}</h2>
          <ExerciseList exercises={exercises} locale={locale} t={t.exercises} />
        </section>
      )}
    </div>
  );
}

export default function CoursePage({ params }: PageProps<"/[lang]/learn/[courseId]">) {
  return (
    <section className="mx-auto w-full max-w-4xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Course params={params} />
      </Suspense>
    </section>
  );
}
