/**
 * Page of a course for ages 9 to 17 (#371): the full curriculum, what is needed
 * and built, and the groups to book. Without an open group, visitors can ask to
 * be told when one opens. A recorded course shows its lessons and a buy button
 * instead (#403). Request-time data, so it renders inside <Suspense>.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CohortStatus } from "@/components/catalog/cohort-status";
import { LessonOutline, totalSeconds } from "@/components/catalog/lesson-outline";
import { ArrowForwardIcon } from "@/components/icons";
import { CourseReviews } from "@/components/reviews/course-reviews";
import { agesText } from "@/components/nextgen/ages";
import { GroupAlert } from "@/components/nextgen/group-alert";
import { ButtonLink } from "@/components/ui/button";
import { isAvailable } from "@/config/features";
import { AGE_GROUPS, listedOn, SECONDARY } from "@/config/nextgen";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { bookingState } from "@/lib/booking";
import { getYoungCourse, type YoungCourseDetail } from "@/lib/catalog";
import { formatDate, formatDuration, formatMoney, formatNumber, interpolate } from "@/lib/format";
import { pageMetadata } from "@/lib/page-info";
import { JsonLd } from "@/components/json-ld";
import { getCourseReviews } from "@/lib/reviews";
import { siteUrl } from "@/lib/runtime-config";
import { breadcrumbs, youngCourse, ratings } from "@/lib/structured-data";

type Params = PageProps<"/[lang]/nextgen/courses/[slug]">["params"];

/** Per-course title, description and social preview. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang, slug } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata(`/nextgen/courses/${slug}`, lang);
}

/** The groups to choose from, first to start first. */
function Groups({
  groups,
  locale,
  t,
}: {
  groups: YoungCourseDetail["groups"];
  locale: Locale;
  t: Dictionary;
}) {
  const ar = locale === "ar";
  return (
    <ul className="flex flex-col gap-3">
      {groups.map((g) => {
        const state = bookingState(g);
        return (
          <li key={g.id} className="border-stroke flex flex-col gap-2 rounded-xl border-2 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold">{ar ? g.name_ar : g.name_en}</span>
              <CohortStatus status={state} t={t} />
            </div>
            <span className="text-ink-muted text-sm">
              {t.cohort.startsOn} {formatDate(g.starts_on, locale, g.timezone)}
            </span>
            {state === "open" && (
              <span className="text-ink-muted text-sm">
                {interpolate(t.cohort.seatsLeft, { n: formatNumber(g.seats_left, locale) })}
              </span>
            )}
            {/* The group's page has the lecture times, and the waitlist when it is full. */}
            {state !== "running" && (
              <ButtonLink
                href={`/${locale}/courses/live/${g.slug}`}
                variant={state === "open" ? "primary" : "secondary"}
              >
                {state === "open" ? t.nextgen.timesAndBooking : t.cohort.viewDetails}
              </ButtonLink>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** The page body (request-time data). */
async function CourseView({ params }: { params: Params }) {
  await connection();
  const { lang, slug } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  const [t, result, reviews] = await Promise.all([
    getDictionary(locale),
    getYoungCourse(slug),
    getCourseReviews(slug),
  ]);
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) {
    return (
      <div className="border-stroke rounded-3xl border-2 border-dashed p-8">
        <h1 className="font-display text-xl font-bold">{t.cohort.unavailableTitle}</h1>
        <p className="text-ink-muted mt-2">{t.cohort.unavailableBody}</p>
      </div>
    );
  }
  const c = result.data;
  const n = t.nextgen;
  const ar = locale === "ar";
  const paragraphs = (ar ? c.description_ar : c.description_en).split(/\n\s*\n/).filter(Boolean);
  const needs = ar ? c.needs_ar : c.needs_en;
  const project = ar ? c.project_ar : c.project_en;
  const language = { ar: t.cohort.langAr, en: t.cohort.langEn }[c.teaching_language];
  const recorded = c.kind === "recorded";
  const lessons = c.lessons ?? [];
  const total = totalSeconds(lessons);
  // Back to the list this course is on.
  const list = AGE_GROUPS.find((g) => listedOn(c, g.slug))?.slug ?? SECONDARY;

  const place = { site: siteUrl(), path: `/nextgen/courses/${c.slug}`, locale };

  return (
    <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,1fr)_360px]">
      {/* For search engines: the course, and where the page sits. */}
      <JsonLd data={{ ...youngCourse(place, c, total), ...ratings(reviews) }} />
      <JsonLd
        data={breadcrumbs(place, [
          { name: t.brand.name, path: "" },
          { name: t.nextgen.name, path: "/nextgen" },
          { name: ar ? c.title_ar : c.title_en, path: place.path },
        ])}
      />
      <div className="flex min-w-0 flex-col gap-12">
        <header className="flex flex-col items-start gap-3">
          <Link href={`/${locale}/nextgen/${list}`} className="text-accent text-sm font-semibold">
            {n.backToCourses}
          </Link>
          <p className="text-teal-ink font-semibold">
            {recorded ? n.recorded : n.live} · {n[c.subject]} ·{" "}
            {agesText(c.age_min, c.age_max, locale, t)}
          </p>
          <h1 className="font-display text-4xl font-extrabold sm:text-5xl">
            {ar ? c.title_ar : c.title_en}
          </h1>
          <p className="text-ink-muted max-w-2xl text-lg">{ar ? c.summary_ar : c.summary_en}</p>
        </header>

        {/* Built by the end, and needed before: the two questions that decide. */}
        {(project || needs) && (
          <dl className="grid gap-5 sm:grid-cols-2">
            {project && (
              <div className="border-ink bg-sun/20 rounded-2xl border-2 p-5">
                <dt className="font-display font-bold">{n.projectTitle}</dt>
                <dd className="mt-1">{project}</dd>
              </div>
            )}
            {needs && (
              <div className="border-stroke bg-surface rounded-2xl border-2 p-5">
                <dt className="font-display font-bold">{n.needsTitle}</dt>
                <dd className="mt-1">{needs}</dd>
              </div>
            )}
          </dl>
        )}

        {paragraphs.length > 0 && (
          <section>
            <h2 className="font-display text-2xl font-bold">{t.cohort.aboutTitle}</h2>
            {paragraphs.map((p) => (
              <p key={p.slice(0, 40)} className="text-ink-muted mt-3 max-w-2xl">
                {p}
              </p>
            ))}
          </section>
        )}

        {/* The curriculum, numbered because units are taught in this order. */}
        <section>
          <h2 className="font-display text-2xl font-bold">{n.curriculumTitle}</h2>
          <p className="text-ink-muted mt-1">
            {interpolate(n.unitCount, { n: formatNumber(c.units.length, locale) })}
          </p>
          <ol className="mt-6 flex flex-col">
            {c.units.map((unit, i) => (
              <li key={i} className="group flex gap-4">
                {/* A line joins the numbers down the page. */}
                <div className="flex flex-col items-center">
                  <span className="border-ink bg-surface font-display grid size-10 shrink-0 place-items-center rounded-lg border-2 font-bold">
                    {formatNumber(i + 1, locale)}
                  </span>
                  {i < c.units.length - 1 && <span className="bg-stroke w-0.5 flex-1" />}
                </div>
                <div className="min-w-0 pt-1.5 pb-6 group-last:pb-0">
                  <h3 className="font-semibold">{ar ? unit.title_ar : unit.title_en}</h3>
                  <p className="text-ink-muted mt-1 max-w-2xl">
                    {ar ? unit.body_ar : unit.body_en}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </section>

        {/* What the buyer gets: the recorded lessons with their lengths. */}
        {lessons.length > 0 && (
          <section>
            <h2 className="font-display text-2xl font-bold">{n.lessonsTitle}</h2>
            <LessonOutline lessons={lessons} now={new Date().toISOString()} locale={locale} t={t} />
          </section>
        )}

        <CourseReviews reviews={reviews} locale={locale} t={t.reviews} />
      </div>

      {/* Side column: price and groups (sticky on large screens). */}
      <aside className="lg:sticky lg:top-28 lg:self-start">
        <div className="border-ink bg-surface flex flex-col gap-5 rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)]">
          <div>
            <p className="text-ink-muted text-sm">{t.cohort.price}</p>
            {/* Shown before the price is set: say so instead of "EGP 0". */}
            {c.price.egp_minor > 0 ? (
              <>
                <p className="font-display text-3xl font-extrabold">
                  {formatMoney(c.price.egp_minor, "EGP", locale)}
                </p>
                <p className="text-ink-muted text-sm">
                  {formatMoney(c.price.usd_minor, "USD", locale)}
                </p>
              </>
            ) : (
              <p className="font-semibold">{recorded ? n.priceSoon : n.priceLater}</p>
            )}
          </div>
          <p className="text-sm">
            <span className="text-ink-muted">{t.cohort.language}: </span>
            <span className="font-semibold">{language ?? t.cohort.langMixed}</span>
          </p>
          {c.groups.length > 0 && <Groups groups={c.groups} locale={locale} t={t} />}
          {recorded && lessons.length > 0 && (
            <p className="text-sm">
              {interpolate(t.recordedCourse.lessons, { n: formatNumber(lessons.length, locale) })}
              {total !== null && (
                <>
                  <br />
                  {interpolate(t.recordedCourse.total, { time: formatDuration(total) })}
                </>
              )}
            </p>
          )}
          {recorded && c.available && (
            <>
              <p className="text-ink-muted text-sm">{t.recordedCourse.anytime}</p>
              {isAvailable("booking") && (
                <ButtonLink href={`/${locale}/checkout/course/${c.slug}`}>
                  {t.recordedCourse.buy}
                  <ArrowForwardIcon />
                </ButtonLink>
              )}
            </>
          )}
          {recorded && !c.available && (
            <div>
              <p className="font-display font-bold">{n.recordedSoonTitle}</p>
              <p className="text-ink-muted mt-1 text-sm">{n.recordedSoonBody}</p>
            </div>
          )}
          {!recorded && !c.available && (
            <GroupAlert
              courseId={c.id}
              path={`/${locale}/nextgen/courses/${c.slug}`}
              locale={locale}
              t={{ nextgen: n, errors: t.errors }}
            />
          )}
        </div>
      </aside>
    </div>
  );
}

export default function YoungCoursePage({ params }: PageProps<"/[lang]/nextgen/courses/[slug]">) {
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <CourseView params={params} />
      </Suspense>
    </section>
  );
}
