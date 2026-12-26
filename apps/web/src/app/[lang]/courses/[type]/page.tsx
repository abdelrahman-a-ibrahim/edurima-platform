/**
 * Courses page, "Recorded courses" and "Workshops" tabs. While a type is not
 * launched (see config/features.ts) it shows the under-construction view;
 * launched workshops list their open cohorts like the live-courses tab, and
 * launched recorded courses list the courses on sale (#30).
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { CohortList, CohortListSkeleton } from "@/components/catalog/cohort-list";
import { CourseTabs, type CourseTab } from "@/components/catalog/course-tabs";
import { RecordedList } from "@/components/catalog/recorded-list";
import { UnderConstruction } from "@/components/catalog/under-construction";
import { isAvailable } from "@/config/features";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { pageMetadata } from "@/lib/page-info";

// URL segment -> feature key.
const TYPES: Record<string, Exclude<CourseTab, "liveCourses">> = {
  recorded: "recordedCourses",
  workshops: "workshops",
};

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/courses/[type]">): Promise<Metadata> {
  const { lang, type } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata(`/courses/${type}`, lang);
}

export default async function CourseTypePage({ params }: PageProps<"/[lang]/courses/[type]">) {
  const { lang, type } = await params;
  // Only the listed types exist (own keys only, so "constructor" etc. 404).
  const key = Object.hasOwn(TYPES, type) ? TYPES[type] : undefined;
  if (!isLocale(lang) || !key) notFound();
  const t = await getDictionary(lang);

  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-14">
      <h1 className="font-display text-4xl font-extrabold">{t.courses.title}</h1>
      <p className="text-ink-muted mt-2 max-w-2xl">{t.courses.body}</p>
      <div className="mt-8">
        <CourseTabs locale={lang} t={t} active={key} />
      </div>
      <div className="mt-8">
        {/* Workshops run as cohorts, so they share the live-courses grid. */}
        {key === "workshops" && isAvailable(key) && (
          <Suspense fallback={<CohortListSkeleton />}>
            <CohortList kind="workshop" locale={lang} t={t} />
          </Suspense>
        )}
        {key === "recordedCourses" && isAvailable(key) && (
          <Suspense fallback={<CohortListSkeleton />}>
            <RecordedList locale={lang} t={t} />
          </Suspense>
        )}
        {!isAvailable(key) && (
          <UnderConstruction
            locale={lang}
            t={t}
            name={t.products[key].name}
            description={t.products[key].body}
            product={key === "workshops" ? "workshop" : "recorded"}
            path={`/${lang}/courses/${type}`}
          />
        )}
      </div>
    </section>
  );
}
