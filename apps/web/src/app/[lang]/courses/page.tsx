/**
 * Courses page, "Live courses" tab (the default).
 *
 * The page shell (title, tabs) is static; the list of open cohorts is read from
 * the API at request time inside <Suspense>, so it is always fresh and the
 * build never depends on the API. Empty and "API unavailable" states included.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { CohortList, CohortListSkeleton } from "@/components/catalog/cohort-list";
import { CourseTabs } from "@/components/catalog/course-tabs";
import { SeriesList } from "@/components/catalog/series-list";
import { isAvailable } from "@/config/features";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { pageMetadata } from "@/lib/page-info";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/courses">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata("/courses", lang);
}

export default async function CoursesPage({ params }: PageProps<"/[lang]/courses">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);

  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-14">
      <h1 className="font-display text-4xl font-extrabold">{t.courses.title}</h1>
      <p className="text-ink-muted mt-2 max-w-2xl">{t.courses.body}</p>
      <div className="mt-8">
        <CourseTabs locale={lang} t={t} active="liveCourses" />
      </div>
      <div className="mt-8">
        <Suspense fallback={<CohortListSkeleton />}>
          <CohortList kind="live" locale={lang} t={t} />
        </Suspense>
      </div>
      {/* Series of any kind of course; nothing appears while there are none. */}
      {isAvailable("series") && (
        <Suspense>
          <SeriesList locale={lang} t={t} />
        </Suspense>
      )}
    </section>
  );
}
