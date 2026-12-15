/**
 * Courses page, "Live courses" tab (the default).
 *
 * The page shell (title, tabs) is static; the list of open cohorts is read from
 * the API at request time inside <Suspense>, so it is always fresh and the
 * build never depends on the API. Empty and "API unavailable" states included.
 */
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CohortCard } from "@/components/catalog/cohort-card";
import { CourseTabs } from "@/components/catalog/course-tabs";
import { ButtonLink } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { listCohorts } from "@/lib/catalog";

/** The cohort grid (request-time data). */
async function CohortList({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const result = await listCohorts();

  // API down: say so plainly instead of showing an empty catalogue.
  if (!result.ok) {
    return (
      <div className="border-stroke rounded-3xl border-2 border-dashed p-8">
        <h2 className="font-display text-xl font-bold">{t.cohort.unavailableTitle}</h2>
        <p className="text-ink-muted mt-2">{t.cohort.unavailableBody}</p>
      </div>
    );
  }

  // No cohort published yet: invite people to sign up.
  if (result.data.length === 0) {
    return (
      <div className="border-ink bg-surface flex flex-col items-start gap-4 rounded-3xl border-2 p-8 shadow-[var(--shadow-chunky)]">
        <h2 className="font-display text-2xl font-bold">{t.courses.liveEmptyTitle}</h2>
        <p className="text-ink-muted max-w-xl">{t.courses.liveEmptyBody}</p>
        <ButtonLink href={`/${locale}/signup`}>{t.nav.signup}</ButtonLink>
      </div>
    );
  }

  return (
    <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
      {result.data.map((cohort) => (
        <CohortCard key={cohort.slug} cohort={cohort} locale={locale} t={t} />
      ))}
    </div>
  );
}

/** Placeholder cards while the list loads. */
function CohortListSkeleton() {
  return (
    <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3" aria-hidden="true">
      {[0, 1, 2].map((n) => (
        <div
          key={n}
          className="border-stroke bg-surface-2 h-80 animate-pulse rounded-2xl border-2"
        />
      ))}
    </div>
  );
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
          <CohortList locale={lang} t={t} />
        </Suspense>
      </div>
    </section>
  );
}
