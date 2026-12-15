/**
 * Create a cohort (#113). Created as a draft; the next page adds lectures.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CohortForm } from "@/components/admin/cohort-form";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listCourses } from "@/lib/admin";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/cohorts/new">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminCohorts.newTitle };
}

/** The form, once the course list is loaded (request-time data). */
async function NewCohort({ locale }: { locale: Locale }) {
  await connection();
  const [t, courses] = await Promise.all([getDictionary(locale), listCourses()]);
  if (!courses.ok) return <p className="text-ink-muted">{t.adminCohorts.unavailable}</p>;
  return (
    <CohortForm
      locale={locale}
      courses={courses.data}
      t={{ adminCohorts: t.adminCohorts, errors: t.errors }}
    />
  );
}

export default async function NewCohortPage({ params }: PageProps<"/[lang]/admin/cohorts/new">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div className="max-w-3xl">
      <Link href={`/${lang}/admin/cohorts`} className="text-accent text-sm font-semibold">
        {t.adminCohorts.back}
      </Link>
      <h1 className="font-display mt-2 text-3xl font-extrabold">{t.adminCohorts.newTitle}</h1>
      {/* Cohorts need a course: link to creating one (#213). */}
      <p className="text-ink-muted mt-1 text-sm">
        {t.adminCohorts.noCourse}{" "}
        <Link href={`/${lang}/admin/courses/new`} className="text-accent font-semibold">
          {t.adminCourses.newCourseLink}
        </Link>
      </p>
      <div className="mt-6">
        <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-2xl" />}>
          <NewCohort locale={lang} />
        </Suspense>
      </div>
    </div>
  );
}
