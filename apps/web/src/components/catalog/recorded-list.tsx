/** Recorded courses on sale (#30), for the catalog tab. Belongs inside <Suspense>. */
import Link from "next/link";
import { connection } from "next/server";

import { LaunchAlert } from "@/components/catalog/launch-alert";
import { SeriesBadge } from "@/components/catalog/series-badge";
import { ArrowForwardIcon } from "@/components/icons";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { listRecordedCourses } from "@/lib/catalog";
import { formatMoney, formatNumber, interpolate } from "@/lib/format";

export async function RecordedList({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const result = await listRecordedCourses();
  const ar = locale === "ar";

  // API down: say so plainly instead of showing an empty catalogue.
  if (!result.ok) {
    return (
      <div className="border-stroke rounded-3xl border-2 border-dashed p-8">
        <h2 className="font-display text-xl font-bold">{t.cohort.unavailableTitle}</h2>
        <p className="text-ink-muted mt-2">{t.cohort.unavailableBody}</p>
      </div>
    );
  }
  if (result.data.length === 0) {
    return (
      <div className="border-ink bg-surface flex flex-col items-start gap-4 rounded-3xl border-2 p-8 shadow-[var(--shadow-chunky)]">
        <h2 className="font-display text-2xl font-bold">{t.courses.recordedEmptyTitle}</h2>
        <p className="text-ink-muted max-w-xl">{t.courses.recordedEmptyBody}</p>
        <LaunchAlert
          product="recorded"
          path={`/${locale}/courses/recorded`}
          locale={locale}
          t={{ launch: t.launch, errors: t.errors }}
        />
      </div>
    );
  }

  return (
    <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
      {result.data.map((c) => (
        <Link
          key={c.id}
          href={`/${locale}/courses/recorded/${c.slug}`}
          className="border-ink bg-surface flex flex-col gap-2 rounded-2xl border-2 p-6 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-1 hover:shadow-[var(--shadow-chunky)]"
        >
          <h3 className="font-display text-xl font-bold">{ar ? c.title_ar : c.title_en}</h3>
          <SeriesBadge badge={c.series} locale={locale} t={t} />
          <p className="text-ink-muted text-sm">{ar ? c.summary_ar : c.summary_en}</p>
          <p className="text-teal-ink text-xs font-semibold">
            {interpolate(t.recordedCourse.lessons, { n: formatNumber(c.lesson_count, locale) })}
          </p>
          <div className="mt-auto flex items-center justify-between pt-4">
            <span className="font-display text-2xl font-extrabold">
              {formatMoney(c.price_egp_minor, "EGP", locale)}
            </span>
            <span className="text-accent inline-flex items-center gap-1 text-sm font-semibold">
              {t.cohort.viewDetails}
              <ArrowForwardIcon />
            </span>
          </div>
        </Link>
      ))}
    </div>
  );
}
