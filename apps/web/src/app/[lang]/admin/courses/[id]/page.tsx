/** Edit a course (#213), its lessons if recorded (#14), its exercises (#376) and its NextGen side (#370). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CourseForm } from "@/components/admin/course-form";
import { Exercises } from "@/components/admin/exercises";
import { Lessons } from "@/components/admin/lessons";
import { RecordedCopy } from "@/components/admin/recorded-copy";
import { YoungCourse } from "@/components/admin/young-course";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import {
  getCourse,
  getYoung,
  listCohorts,
  listExercises,
  listLessons,
  listVideos,
} from "@/lib/admin";
import { formatNumber, interpolate } from "@/lib/format";

type Params = PageProps<"/[lang]/admin/courses/[id]">["params"];

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminCourses.edit };
}

/** The lessons of a recorded course, with the video library to pick from. */
async function CourseLessons({ courseId, locale }: { courseId: string; locale: Locale }) {
  const [t, lessons, videos, cohorts] = await Promise.all([
    getDictionary(locale),
    listLessons(courseId),
    listVideos({ limit: 200 }),
    listCohorts(),
  ]);
  if (!lessons.ok || !videos.ok) {
    return <p className="text-ink-muted mt-10">{t.adminCourses.unavailable}</p>;
  }
  return (
    <Lessons
      courseId={courseId}
      initial={lessons.data}
      videos={videos.data}
      groups={(cohorts.ok ? cohorts.data : []).map((g) => ({
        id: g.id,
        name: locale === "ar" ? g.name_ar : g.name_en,
      }))}
      locale={locale}
      t={{
        adminLessons: t.adminLessons,
        adminVideos: t.adminVideos,
        adminFiles: t.adminFiles,
        errors: t.errors,
      }}
    />
  );
}

/** The form for one course (request-time data). */
async function EditCourse({ params }: { params: Params }) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  const [t, result, young, exercises] = await Promise.all([
    getDictionary(locale),
    getCourse(id),
    getYoung(id),
    listExercises(id),
  ]);
  const c = t.adminCourses;
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{c.unavailable}</p>;
  const course = result.data;
  return (
    <div className="max-w-4xl">
      <Link href={`/${locale}/admin/courses`} className="text-accent text-sm font-semibold">
        {c.back}
      </Link>
      <h1 className="font-display mt-2 text-3xl font-extrabold">
        {locale === "ar" ? course.title_ar : course.title_en}
      </h1>
      <p className="text-ink-muted mt-1 mb-6 text-sm">
        {interpolate(c.cohorts, { n: formatNumber(course.cohort_count, locale) })} ·{" "}
        <Link href={`/${locale}/admin/cohorts`} className="text-accent font-semibold">
          {c.manageCohorts}
        </Link>
        {/* Students of a live course get theirs on their group's page (#425). */}
        {course.kind === "recorded" && (
          <>
            {" · "}
            <Link
              href={`/${locale}/admin/courses/${course.id}/certificates`}
              className="text-accent font-semibold"
            >
              {t.adminCertificates.manage}
            </Link>
          </>
        )}
      </p>
      {/* Changing section makes the course a draft, so the form starts again. */}
      <CourseForm
        key={course.audience}
        locale={locale}
        course={course}
        t={{ adminCourses: c, errors: t.errors }}
      />
      {course.kind === "recorded" && <CourseLessons courseId={course.id} locale={locale} />}
      <Exercises
        courseId={course.id}
        exercises={exercises.ok ? exercises.data : null}
        locale={locale}
        t={t.adminExercises}
      />
      {young.ok ? (
        <YoungCourse
          courseId={course.id}
          young={young.data}
          locale={locale}
          t={{ adminYoung: t.adminYoung, adminCourses: c, errors: t.errors }}
        />
      ) : (
        <p className="text-ink-muted mt-10">{c.unavailable}</p>
      )}
      {course.kind !== "recorded" && (
        <RecordedCopy
          courseId={course.id}
          locale={locale}
          t={{ adminCourses: c, errors: t.errors }}
        />
      )}
    </div>
  );
}

export default function EditCoursePage({ params }: PageProps<"/[lang]/admin/courses/[id]">) {
  return (
    <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-2xl" />}>
      <EditCourse params={params} />
    </Suspense>
  );
}
