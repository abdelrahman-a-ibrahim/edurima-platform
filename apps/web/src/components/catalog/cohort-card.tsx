/**
 * Catalog card for one cohort (live course or workshop), styled like a boarding pass: course
 * and group name on top, start date like a departure time, seats meter and
 * price, separated by a dashed "tear line".
 */
import Link from "next/link";

import { CohortStatus } from "@/components/catalog/cohort-status";
import { GroupPrice } from "@/components/catalog/group-price";
import { SeriesBadge } from "@/components/catalog/series-badge";
import { SeatsMeter } from "@/components/catalog/seats-meter";
import { ArrowForwardIcon } from "@/components/icons";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { bookingState } from "@/lib/booking";
import type { CohortSummary } from "@/lib/catalog";
import { formatDate, formatNumber, interpolate } from "@/lib/format";

export function CohortCard({
  cohort,
  locale,
  t,
}: {
  cohort: CohortSummary;
  locale: Locale;
  t: Pick<Dictionary, "cohort" | "series">;
}) {
  const ar = locale === "ar";
  return (
    <Link
      href={`/${locale}/courses/live/${cohort.slug}`}
      className="group border-ink bg-surface flex flex-col rounded-2xl border-2 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-1 hover:shadow-[var(--shadow-chunky)]"
    >
      {/* Top: course, group and status. */}
      <div className="flex flex-col gap-2 p-6">
        <div className="flex flex-wrap items-center gap-2">
          <CohortStatus status={bookingState(cohort)} t={t} />
          {/* Workshops are labelled, so they stand out where both kinds appear. */}
          {cohort.kind === "workshop" && (
            <span className="border-ink bg-teal/15 text-teal-ink rounded-full border px-2 py-0.5 text-xs font-semibold">
              {t.cohort.kindWorkshop}
            </span>
          )}
        </div>
        <h3 className="font-display text-xl font-bold">
          {ar ? cohort.course_title_ar : cohort.course_title_en}
        </h3>
        <SeriesBadge badge={cohort.series} locale={locale} t={t} />
        <p className="text-ink-muted text-sm">{ar ? cohort.summary_ar : cohort.summary_en}</p>
        <p className="text-teal-ink text-xs font-semibold">
          {t.cohort.groupLabel}: {ar ? cohort.name_ar : cohort.name_en}
        </p>
      </div>

      {/* Dashed tear line, like a ticket. */}
      <div className="border-stroke border-t-2 border-dashed" aria-hidden="true" />

      {/* Bottom: start date, seats and price. */}
      <div className="flex flex-col gap-3 p-6">
        <p className="text-sm">
          <span className="text-ink-muted">{t.cohort.startsOn}: </span>
          <span className="font-semibold">
            {formatDate(cohort.starts_on, locale, cohort.timezone)}
          </span>
        </p>
        <SeatsMeter
          total={cohort.seat_limit}
          left={cohort.seats_left}
          label={interpolate(t.cohort.seatsLeft, { n: formatNumber(cohort.seats_left, locale) })}
        />
        <div className="mt-1 flex items-center justify-between gap-3">
          <GroupPrice of={cohort} timeZone={cohort.timezone} locale={locale} t={t.cohort} />
          <span className="text-accent inline-flex shrink-0 items-center gap-1 text-sm font-semibold">
            {t.cohort.viewDetails}
            <ArrowForwardIcon />
          </span>
        </div>
      </div>
    </Link>
  );
}
