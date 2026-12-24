/**
 * Page of a recorded course (#30): what it is, its lessons, and the price.
 * Exists once recorded courses are launched (config/features.ts).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { SeriesBadge } from "@/components/catalog/series-badge";
import { ArrowForwardIcon } from "@/components/icons";
import { ButtonLink } from "@/components/ui/button";
import { isAvailable } from "@/config/features";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getRecordedCourse } from "@/lib/catalog";
import {
  formatDateTime,
  formatDuration,
  formatMoney,
  formatNumber,
  interpolate,
} from "@/lib/format";

type Params = PageProps<"/[lang]/courses/recorded/[slug]">["params"];

/** Per-course title, description and social preview. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang, slug } = await params;
  if (!isLocale(lang) || !isAvailable("recordedCourses")) return {};
  const result = await getRecordedCourse(slug);
  if (!result.ok) return {};
  const c = result.data;
  const title = lang === "ar" ? c.title_ar : c.title_en;
  const description = lang === "ar" ? c.summary_ar : c.summary_en;
  const path = `/courses/recorded/${slug}`;
  return {
    title,
    description,
    alternates: { languages: { ar: `/ar${path}`, en: `/en${path}` } },
    openGraph: { title, description, type: "website", locale: lang === "ar" ? "ar_EG" : "en_US" },
  };
}

/** The page body (request-time data). */
async function CourseView({ params }: { params: Params }) {
  await connection();
  const { lang, slug } = await params;
  if (!isLocale(lang) || !isAvailable("recordedCourses")) notFound();
  const locale: Locale = lang;
  const [t, result] = await Promise.all([getDictionary(locale), getRecordedCourse(slug)]);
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
  const r = t.recordedCourse;
  const ar = locale === "ar";
  const paragraphs = (ar ? c.description_ar : c.description_en).split(/\n\s*\n/).filter(Boolean);
  const total = c.lessons.reduce((sum, l) => sum + (l.duration_seconds ?? 0), 0);
  // The total is honest only when every video is ready.
  const complete = c.lessons.every((l) => l.duration_seconds);
  const now = new Date().toISOString();
  const language =
    c.teaching_language === "ar"
      ? t.cohort.langAr
      : c.teaching_language === "en"
        ? t.cohort.langEn
        : t.cohort.langMixed;

  return (
    <div className="grid gap-10 lg:grid-cols-[1fr_360px]">
      {/* Main column: title, about, lessons. */}
      <div className="flex flex-col gap-10">
        <header className="flex flex-col gap-3">
          <Link href={`/${locale}/courses/recorded`} className="text-accent text-sm font-semibold">
            {t.cohort.backToCourses}
          </Link>
          <span className="bg-ink text-page w-fit rounded-full px-2.5 py-0.5 text-xs font-bold">
            {r.badge}
          </span>
          <h1 className="font-display text-4xl font-extrabold sm:text-5xl">
            {ar ? c.title_ar : c.title_en}
          </h1>
          <SeriesBadge badge={c.series} locale={locale} t={t} link />
          <p className="text-ink-muted max-w-2xl text-lg">{ar ? c.summary_ar : c.summary_en}</p>
          <p className="text-sm">
            <span className="text-ink-muted">{t.cohort.language}: </span>
            <span className="font-semibold">{language}</span>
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

        <section>
          <h2 className="font-display text-2xl font-bold">{r.outline}</h2>
          <ol className="mt-5 flex flex-col gap-3">
            {c.lessons.map((l) => (
              <li
                key={l.position}
                className="border-stroke bg-surface flex items-center gap-4 rounded-2xl border-2 p-4"
              >
                <span className="border-ink bg-accent font-display grid size-10 shrink-0 place-items-center rounded-lg border-2 font-bold text-white">
                  {formatNumber(l.position, locale)}
                </span>
                <div className="flex flex-col">
                  <span className="font-semibold">{ar ? l.title_ar : l.title_en}</span>
                  <span className="text-ink-muted text-sm">
                    {l.release_at && l.release_at > now
                      ? interpolate(r.opensAt, {
                          time: formatDateTime(l.release_at, locale, "Africa/Cairo"),
                        })
                      : l.duration_seconds
                        ? formatDuration(l.duration_seconds)
                        : r.preparing}
                    {l.app_only && ` · ${r.inApp}`}
                  </span>
                </div>
              </li>
            ))}
          </ol>
        </section>
      </div>

      {/* Side column: price and the buy button (sticky on large screens). */}
      <aside className="lg:sticky lg:top-28 lg:self-start">
        <div className="border-ink bg-surface flex flex-col gap-4 rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)]">
          <p className="text-sm font-semibold">
            {interpolate(r.lessons, { n: formatNumber(c.lesson_count, locale) })}
          </p>
          {complete && (
            <p className="text-sm">{interpolate(r.total, { time: formatDuration(total) })}</p>
          )}
          <p className="text-ink-muted text-sm">{r.anytime}</p>
          <div>
            <p className="text-ink-muted text-sm">{t.cohort.price}</p>
            <p className="font-display text-3xl font-extrabold">
              {formatMoney(c.price_egp_minor, "EGP", locale)}
            </p>
            <p className="text-ink-muted text-sm">
              {formatMoney(c.price_usd_minor, "USD", locale)}
            </p>
          </div>
          <ButtonLink href={`/${locale}/checkout/course/${c.slug}`}>
            {r.buy}
            <ArrowForwardIcon />
          </ButtonLink>
        </div>
      </aside>
    </div>
  );
}

export default function RecordedCoursePage({
  params,
}: PageProps<"/[lang]/courses/recorded/[slug]">) {
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <CourseView params={params} />
      </Suspense>
    </section>
  );
}
