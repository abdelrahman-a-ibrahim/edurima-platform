/**
 * Live course page for one cohort (#94): what you'll learn, the lecture
 * schedule (times in the cohort's time zone), seats left, price, and the
 * booking button. Booking itself opens with #104 (see config/features.ts).
 * A full cohort shows its waitlist instead (#130).
 *
 * The cohort slug is only known at request time, so the content renders inside
 * <Suspense>; metadata (title, description, Open Graph) is generated per cohort (#95).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CohortStatus } from "@/components/catalog/cohort-status";
import { SeriesBadge } from "@/components/catalog/series-badge";
import { SeatsMeter } from "@/components/catalog/seats-meter";
import { WaitlistPanel } from "@/components/catalog/waitlist-panel";
import { YoungWaitlist } from "@/components/catalog/young-waitlist";
import { ArrowForwardIcon } from "@/components/icons";
import { GroupInstructors } from "@/components/instructors/group-instructors";
import { CourseReviews } from "@/components/reviews/course-reviews";
import { ButtonLink } from "@/components/ui/button";
import { isAvailable } from "@/config/features";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { bookingState } from "@/lib/booking";
import { getCohort } from "@/lib/catalog";
import { cn } from "@/lib/cn";
import {
  formatDate,
  formatDateTime,
  formatMoney,
  formatNumber,
  formatTime,
  interpolate,
} from "@/lib/format";
import { getGroupInstructors } from "@/lib/instructors";
import { pageMetadata } from "@/lib/page-info";
import { JsonLd } from "@/components/json-ld";
import { getCourseReviews } from "@/lib/reviews";
import { siteUrl } from "@/lib/runtime-config";
import { breadcrumbs, liveCourse, ratings } from "@/lib/structured-data";

type Params = PageProps<"/[lang]/courses/live/[slug]">["params"];

/** Per-cohort title, description and social preview. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang, slug } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata(`/courses/live/${slug}`, lang);
}

/** Name of a language a course is taught in. */
function languageName(code: string, t: Dictionary): string {
  return code === "ar" ? t.cohort.langAr : code === "en" ? t.cohort.langEn : t.cohort.langMixed;
}

/** The page body (request-time data). */
async function CohortView({ params }: { params: Params }) {
  await connection();
  const { lang, slug } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  const t = await getDictionary(locale);
  const result = await getCohort(slug);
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
  // Reviews belong to the course, so every group shows the same ones (#458).
  const [reviews, instructors] = await Promise.all([
    getCourseReviews(c.course_slug),
    getGroupInstructors(c.slug),
  ]);
  const ar = locale === "ar";
  const tz = c.timezone;
  const tzName = (t.timezones as Record<string, string>)[tz] ?? tz;
  // Description paragraphs (blank-line separated plain text).
  const paragraphs = (ar ? c.description_ar : c.description_en).split(/\n\s*\n/).filter(Boolean);
  // Open, full, running, or closed (an hour before the first lecture).
  const state = bookingState(c);
  // A NextGen course has its own page, with the curriculum (#371).
  const back =
    c.audience === "young"
      ? { href: `/${locale}/nextgen/courses/${c.course_slug}`, label: t.nextgen.curriculumTitle }
      : { href: `/${locale}/courses`, label: t.cohort.backToCourses };
  const bookingOpen = isAvailable("booking") && state === "open";

  const place = { site: siteUrl(), path: `/courses/live/${c.slug}`, locale };
  const young = c.audience === "young";

  return (
    <div className="grid gap-10 lg:grid-cols-[1fr_360px]">
      {/* For search engines: the course with this group, and where the page sits. */}
      <JsonLd data={{ ...liveCourse(place, c, instructors), ...ratings(reviews) }} />
      <JsonLd
        data={breadcrumbs(place, [
          { name: t.brand.name, path: "" },
          young
            ? { name: t.nextgen.name, path: "/nextgen" }
            : { name: t.courses.title, path: "/courses" },
          { name: ar ? c.course_title_ar : c.course_title_en, path: place.path },
        ])}
      />
      {/* Main column: title, about, schedule. */}
      <div className="flex flex-col gap-10">
        <header className="flex flex-col gap-3">
          <Link href={back.href} className="text-accent text-sm font-semibold">
            {back.label}
          </Link>
          <div className="flex flex-wrap items-center gap-2">
            <span className="bg-ink text-page rounded-full px-2.5 py-0.5 text-xs font-bold">
              {t.cohort.liveCourse}
            </span>
            <CohortStatus status={state} t={t} />
          </div>
          <h1 className="font-display text-4xl font-extrabold sm:text-5xl">
            {ar ? c.course_title_ar : c.course_title_en}
          </h1>
          <SeriesBadge badge={c.series} locale={locale} t={t} link />
          <p className="text-ink-muted max-w-2xl text-lg">{ar ? c.summary_ar : c.summary_en}</p>
          <p className="text-sm">
            <span className="text-ink-muted">{t.cohort.language}: </span>
            <span className="font-semibold">{languageName(c.teaching_language, t)}</span>
          </p>
        </header>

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

        {/* Schedule: numbered lecture blocks with date and time. */}
        <section>
          <h2 className="font-display text-2xl font-bold">{t.cohort.schedule}</h2>
          <p className="text-ink-muted mt-1 text-sm">
            {interpolate(t.cohort.timezoneNote, { tz: tzName })}
          </p>
          {/* Booking deadline, highlighted above the lectures. */}
          {c.booking_closes_at && (state === "open" || state === "closed") && (
            <p
              className={cn(
                "mt-4 rounded-2xl border-2 px-4 py-3 text-sm font-semibold",
                state === "open" ? "border-sun bg-sun/15" : "border-stroke bg-surface-2",
              )}
            >
              {state === "open"
                ? interpolate(t.cohort.closesNote, {
                    time: formatDateTime(c.booking_closes_at, locale, tz),
                  })
                : t.cohort.closedNote}
            </p>
          )}
          <ol className="mt-5 flex flex-col gap-3">
            {c.sessions.map((s) => (
              <li
                key={s.position}
                className="border-stroke bg-surface flex items-center gap-4 rounded-2xl border-2 p-4"
              >
                <span className="border-ink bg-accent font-display grid size-10 shrink-0 place-items-center rounded-lg border-2 font-bold text-white">
                  {s.position}
                </span>
                <div className="flex flex-col">
                  <span className="font-semibold">{ar ? s.title_ar : s.title_en}</span>
                  {/* Each part isolated with <bdi> so RTL text and digits don't reorder. */}
                  <span className="text-ink-muted flex flex-wrap gap-x-2 text-sm">
                    <bdi>{formatDate(s.starts_at, locale, tz)}</bdi>
                    <span aria-hidden>·</span>
                    <bdi>{formatTime(s.starts_at, locale, tz)}</bdi>
                    <span aria-hidden>·</span>
                    <bdi>
                      {interpolate(t.cohort.minutes, {
                        n: formatNumber(s.duration_minutes, locale),
                      })}
                    </bdi>
                  </span>
                </div>
              </li>
            ))}
          </ol>
        </section>

        <GroupInstructors instructors={instructors} locale={locale} t={t.instructors} />

        <CourseReviews reviews={reviews} locale={locale} t={t.reviews} />
      </div>

      {/* Side column: booking card (sticky on large screens). */}
      <aside className="lg:sticky lg:top-28 lg:self-start">
        <div className="border-ink bg-surface flex flex-col gap-4 rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)]">
          <p className="text-ink-muted text-sm">
            {t.cohort.groupLabel}:{" "}
            <span className="text-ink font-semibold">{ar ? c.name_ar : c.name_en}</span>
          </p>
          <p className="text-sm">
            <span className="text-ink-muted">{t.cohort.startsOn}: </span>
            <span className="font-semibold">{formatDate(c.starts_on, locale, tz)}</span>
          </p>
          <p className="text-ink-muted text-sm">
            {interpolate(t.cohort.lectures, { n: formatNumber(c.sessions.length, locale) })}
          </p>
          <SeatsMeter
            total={c.seat_limit}
            left={c.seats_left}
            label={interpolate(t.cohort.seatsLeft, { n: formatNumber(c.seats_left, locale) })}
          />
          <div>
            <p className="text-ink-muted text-sm">{t.cohort.price}</p>
            <p className="font-display text-3xl font-extrabold">
              {formatMoney(c.price.egp_minor, "EGP", locale)}
            </p>
            <p className="text-ink-muted text-sm">
              {formatMoney(c.price.usd_minor, "USD", locale)}
            </p>
          </div>
          {bookingOpen ? (
            <ButtonLink href={`/${locale}/checkout/${c.slug}`}>
              {t.cohort.book}
              <ArrowForwardIcon />
            </ButtonLink>
          ) : isAvailable("booking") && state === "full" ? (
            // Full: join the waitlist (or book a seat held for you).
            c.audience === "young" ? (
              <YoungWaitlist
                locale={locale}
                cohortId={c.id}
                slug={c.slug}
                timezone={tz}
                t={{ waitlist: t.waitlist, errors: t.errors }}
                studentText={t.checkout.student}
              />
            ) : (
              <WaitlistPanel
                locale={locale}
                cohortId={c.id}
                slug={c.slug}
                timezone={tz}
                t={{ waitlist: t.waitlist, errors: t.errors }}
              />
            )
          ) : isAvailable("booking") ? (
            <>
              {/* Closed or already running: point to the other groups. */}
              <p className="border-stroke bg-surface-2 rounded-xl border-2 px-4 py-2.5 text-center text-sm font-bold">
                {t.checkout.notOpenTitle}
              </p>
              <ButtonLink href={back.href} variant="secondary">
                {back.label}
              </ButtonLink>
            </>
          ) : (
            <>
              {/* Booking not open yet: collect interest instead. */}
              <span className="border-sun bg-sun/15 rounded-xl border-2 border-dashed px-4 py-2.5 text-center text-sm font-bold">
                {t.cohort.bookingSoon}
              </span>
              <p className="text-ink-muted text-sm">{t.cohort.bookingSoonBody}</p>
              <ButtonLink href={`/${locale}/signup`} variant="secondary">
                {t.nav.signup}
              </ButtonLink>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}

export default function CohortPage({ params }: PageProps<"/[lang]/courses/live/[slug]">) {
  // The slug is request-time data, so even reading params happens inside Suspense.
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <CohortView params={params} />
      </Suspense>
    </section>
  );
}
