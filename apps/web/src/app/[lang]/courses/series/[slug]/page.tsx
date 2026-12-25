/**
 * Page of a series (#325): its courses in order, each with its level, type and
 * price, and two choices: buy the full series, or open one course.
 * Exists once series are launched (config/features.ts).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ArrowForwardIcon } from "@/components/icons";
import { ButtonLink } from "@/components/ui/button";
import { isAvailable } from "@/config/features";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { bookingState } from "@/lib/booking";
import { getSeries, type SeriesDetail } from "@/lib/catalog";
import { formatDate, formatMoney, formatNumber, interpolate } from "@/lib/format";
import { pageMetadata } from "@/lib/page-info";
import { JsonLd } from "@/components/json-ld";
import { siteUrl } from "@/lib/runtime-config";
import { breadcrumbs, seriesCourse } from "@/lib/structured-data";

type Params = PageProps<"/[lang]/courses/series/[slug]">["params"];
type SeriesCourse = SeriesDetail["courses"][number];

/** Per-series title, description and social preview. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang, slug } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata(`/courses/series/${slug}`, lang);
}

/** One course: its place, level, type, next group, price and link. */
function CourseRow({
  course: c,
  position,
  locale,
  t,
}: {
  course: SeriesCourse;
  position: number;
  locale: Locale;
  t: Dictionary;
}) {
  const ar = locale === "ar";
  const recorded = c.kind === "recorded";
  // The next group with a free seat, or else any listed one (its page has the waitlist).
  const open = c.groups.find((g) => bookingState(g) === "open");
  const group = open ?? c.groups[0];
  const href = recorded
    ? isAvailable("recordedCourses") && c.available
      ? `/courses/recorded/${c.slug}`
      : undefined
    : group && `/courses/live/${group.slug}`;
  const kind = recorded
    ? t.recordedCourse.badge
    : c.kind === "workshop"
      ? t.cohort.kindWorkshop
      : t.cohort.liveCourse;
  const level = ar ? c.level_ar : c.level_en;

  return (
    <li className="border-stroke bg-surface flex gap-4 rounded-2xl border-2 p-5">
      <span className="border-ink bg-accent font-display grid size-10 shrink-0 place-items-center rounded-lg border-2 font-bold text-white">
        {formatNumber(position, locale)}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <p className="text-teal-ink text-xs font-semibold">
          {level && <>{level} · </>}
          {kind}
        </p>
        <h3 className="font-display text-xl font-bold">{ar ? c.title_ar : c.title_en}</h3>
        <p className="text-ink-muted text-sm">{ar ? c.summary_ar : c.summary_en}</p>
        <p className="text-sm">
          {recorded
            ? href
              ? t.recordedCourse.anytime
              : t.series.soon
            : open
              ? interpolate(t.series.startsOn, {
                  date: formatDate(open.starts_on, locale, open.timezone),
                })
              : t.series.noGroup}
        </p>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
          <span className="font-semibold">{formatMoney(c.price.egp_minor, "EGP", locale)}</span>
          {href && (
            <Link
              href={`/${locale}${href}`}
              className="text-accent inline-flex items-center gap-1 text-sm font-semibold"
            >
              {t.series.openCourse}
              <ArrowForwardIcon />
            </Link>
          )}
        </div>
      </div>
    </li>
  );
}

/** The page body (request-time data). */
async function SeriesView({ params }: { params: Params }) {
  await connection();
  const { lang, slug } = await params;
  if (!isLocale(lang) || !isAvailable("series")) notFound();
  const locale: Locale = lang;
  const [t, result] = await Promise.all([getDictionary(locale), getSeries(slug)]);
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) {
    return (
      <div className="border-stroke rounded-3xl border-2 border-dashed p-8">
        <h1 className="font-display text-xl font-bold">{t.cohort.unavailableTitle}</h1>
        <p className="text-ink-muted mt-2">{t.cohort.unavailableBody}</p>
      </div>
    );
  }
  const x = result.data;
  const s = t.series;
  const ar = locale === "ar";
  const paragraphs = (ar ? x.description_ar : x.description_en).split(/\n\s*\n/).filter(Boolean);
  const saving = x.separate_price.egp_minor - x.price.egp_minor;
  // Recorded courses can't be bought before they are launched, in a series either.
  const buyable =
    x.available &&
    isAvailable("booking") &&
    (isAvailable("recordedCourses") || x.courses.every((c) => c.kind !== "recorded"));

  const place = { site: siteUrl(), path: `/courses/series/${x.slug}`, locale };

  return (
    <div className="grid gap-10 lg:grid-cols-[1fr_360px]">
      {/* For search engines: the course, and where the page sits. */}
      <JsonLd data={seriesCourse(place, { ...x, available: buyable })} />
      <JsonLd
        data={breadcrumbs(place, [
          { name: t.brand.name, path: "" },
          { name: t.courses.title, path: "/courses" },
          { name: ar ? x.title_ar : x.title_en, path: place.path },
        ])}
      />
      {/* Main column: title, about, courses. */}
      <div className="flex min-w-0 flex-col gap-10">
        <header className="flex flex-col gap-3">
          <Link href={`/${locale}/courses`} className="text-accent text-sm font-semibold">
            {t.cohort.backToCourses}
          </Link>
          <span className="bg-ink text-page w-fit rounded-full px-2.5 py-0.5 text-xs font-bold">
            {s.badge}
          </span>
          <h1 className="font-display text-4xl font-extrabold sm:text-5xl">
            {ar ? x.title_ar : x.title_en}
          </h1>
          <p className="text-ink-muted max-w-2xl text-lg">{ar ? x.summary_ar : x.summary_en}</p>
        </header>

        {paragraphs.length > 0 && (
          <section>
            {paragraphs.map((p) => (
              <p key={p.slice(0, 40)} className="text-ink-muted mt-3 max-w-2xl first:mt-0">
                {p}
              </p>
            ))}
          </section>
        )}

        <section>
          <h2 className="font-display text-2xl font-bold">{s.coursesTitle}</h2>
          <p className="text-ink-muted mt-1">{s.coursesBody}</p>
          <ol className="mt-5 flex flex-col gap-3">
            {x.courses.map((c, i) => (
              <CourseRow key={c.id} course={c} position={i + 1} locale={locale} t={t} />
            ))}
          </ol>
        </section>
      </div>

      {/* Side column: the price of the full series (sticky on large screens). */}
      <aside className="lg:sticky lg:top-28 lg:self-start">
        <div className="border-ink bg-surface flex flex-col gap-4 rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)]">
          <div>
            <p className="text-ink-muted text-sm">{s.together}</p>
            <p className="font-display text-3xl font-extrabold">
              {formatMoney(x.price.egp_minor, "EGP", locale)}
            </p>
            <p className="text-ink-muted text-sm">
              {formatMoney(x.price.usd_minor, "USD", locale)}
            </p>
          </div>
          {saving > 0 && (
            <div className="text-sm">
              <p className="text-ink-muted">
                {interpolate(s.separate, {
                  price: formatMoney(x.separate_price.egp_minor, "EGP", locale),
                })}
              </p>
              <p className="text-success font-semibold">
                {interpolate(s.saving, { price: formatMoney(saving, "EGP", locale) })}
              </p>
            </div>
          )}
          {buyable ? (
            <>
              <ButtonLink href={`/${locale}/checkout/series/${x.slug}`}>
                {s.buy}
                <ArrowForwardIcon />
              </ButtonLink>
              <p className="text-ink-muted text-sm">{s.orOne}</p>
            </>
          ) : (
            <div className="border-stroke bg-surface-2 rounded-xl border-2 px-4 py-3 text-sm">
              <p className="font-bold">{s.notAvailableTitle}</p>
              <p className="text-ink-muted mt-1">{s.notAvailableBody}</p>
            </div>
          )}
          {/* Owners pay less, and need a group only for the courses they miss (#327). */}
          {isAvailable("booking") && (
            <p className="text-ink-muted text-sm">
              {s.ownSome}{" "}
              <Link
                href={`/${locale}/checkout/series/${x.slug}`}
                className="text-accent font-semibold"
              >
                {s.yourPrice}
              </Link>
            </p>
          )}
        </div>
      </aside>
    </div>
  );
}

export default function SeriesPage({ params }: PageProps<"/[lang]/courses/series/[slug]">) {
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <SeriesView params={params} />
      </Suspense>
    </section>
  );
}
