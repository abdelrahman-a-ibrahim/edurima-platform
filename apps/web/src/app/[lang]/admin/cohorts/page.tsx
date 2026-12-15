/**
 * Admin cohorts list (#113): every group with its course, status, start date,
 * seats and lecture count; a button to create a new one.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CohortStatusBadge } from "@/components/admin/cohort-status-badge";
import { ButtonLink } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listCohorts } from "@/lib/admin";
import { formatDate, formatNumber, interpolate } from "@/lib/format";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/cohorts">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminCohorts.title };
}

/** The list (request-time data). */
async function CohortList({ locale }: { locale: Locale }) {
  await connection();
  const [t, result] = await Promise.all([getDictionary(locale), listCohorts()]);
  const a = t.adminCohorts;
  if (!result.ok) return <p className="text-ink-muted mt-8">{a.unavailable}</p>;
  if (result.data.length === 0) {
    return (
      <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
        {a.empty}
      </p>
    );
  }
  const ar = locale === "ar";
  return (
    <ul className="mt-6 flex flex-col gap-3">
      {result.data.map((c) => (
        <li key={c.id}>
          <Link
            href={`/${locale}/admin/cohorts/${c.id}`}
            className="border-stroke bg-surface hover:border-ink flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 p-4 transition"
          >
            <div>
              <p className="font-semibold">{ar ? c.name_ar : c.name_en}</p>
              <p className="text-ink-muted text-sm">
                {ar ? c.course_title_ar : c.course_title_en} ·{" "}
                {formatDate(c.starts_on, locale, c.timezone)}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <span className="text-ink-muted">
                {interpolate(a.lecturesCount, { n: formatNumber(c.session_count, locale) })}
              </span>
              <span className="text-ink-muted">
                {interpolate(a.seats, {
                  taken: formatNumber(c.seats_taken, locale),
                  limit: formatNumber(c.seat_limit, locale),
                })}
              </span>
              <CohortStatusBadge status={c.status} t={t} />
            </div>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export default async function AdminCohortsPage({ params }: PageProps<"/[lang]/admin/cohorts">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-extrabold">{t.adminCohorts.title}</h1>
          <p className="text-ink-muted mt-1 max-w-2xl">{t.adminCohorts.body}</p>
        </div>
        <ButtonLink href={`/${lang}/admin/cohorts/new`}>{t.adminCohorts.new}</ButtonLink>
      </div>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <CohortList locale={lang} />
      </Suspense>
    </div>
  );
}
