/** Edit a course (#213). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CourseForm } from "@/components/admin/course-form";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getCourse } from "@/lib/admin";
import { formatNumber, interpolate } from "@/lib/format";

type Params = PageProps<"/[lang]/admin/courses/[id]">["params"];

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminCourses.edit };
}

/** The form for one course (request-time data). */
async function EditCourse({ params }: { params: Params }) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  const [t, result] = await Promise.all([getDictionary(locale), getCourse(id)]);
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
      </p>
      <CourseForm locale={locale} course={course} t={{ adminCourses: c, errors: t.errors }} />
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
