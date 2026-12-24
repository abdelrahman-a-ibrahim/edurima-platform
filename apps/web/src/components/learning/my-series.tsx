/** A series on "My learning" (#328): its progress, the next course, and missing courses. */
import Link from "next/link";

import { ButtonLink } from "@/components/ui/button";
import { isAvailable } from "@/config/features";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { formatNumber, interpolate } from "@/lib/format";
import type { MySeries } from "@/lib/learning";

type Course = MySeries["courses"][number];
type Text = Dictionary["learning"];

/** Whether the course can be bought today; recorded ones only once they are launched. */
const canBuy = (c: Course) =>
  !c.owned && c.on_sale && (c.kind !== "recorded" || isAvailable("recordedCourses"));

/** Name, progress over all courses, and where to go next. */
export function SeriesHeader({ series, locale, t }: { series: MySeries; locale: Locale; t: Text }) {
  const ar = locale === "ar";
  const label = interpolate(t.seriesProgress, { n: formatNumber(series.percent, locale) });
  const next = series.courses.find((c) => c.id === series.next_course_id);
  // A recorded course has its own page; a group is further down this one.
  const nextHref =
    next && (next.cohort_ids[0] ? `#group-${next.cohort_ids[0]}` : `/${locale}/learn/${next.id}`);
  const missing = series.courses.filter((c) => !c.owned);

  return (
    <header className="flex flex-col gap-3">
      <h2 id={`series-${series.id}`} className="font-display text-2xl font-extrabold">
        {ar ? series.title_ar : series.title_en}
      </h2>
      <div>
        <div
          role="progressbar"
          aria-label={label}
          aria-valuenow={series.percent}
          aria-valuemin={0}
          aria-valuemax={100}
          className="border-ink bg-page h-4 overflow-hidden rounded-full border-2"
        >
          <div className="bg-teal h-full" style={{ width: `${series.percent}%` }} />
        </div>
        <p className="text-ink-muted mt-1 text-sm" aria-hidden>
          {label}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        {next && nextHref ? (
          <Link href={nextHref} className="text-accent font-semibold">
            {interpolate(t.seriesNext, { title: ar ? next.title_ar : next.title_en })}
          </Link>
        ) : (
          <p className="text-ink-muted text-sm">{t.seriesDone}</p>
        )}
        {/* Only when every missing course can be bought now. */}
        {series.on_sale && missing.length > 0 && missing.every(canBuy) && (
          <ButtonLink href={`/${locale}/checkout/series/${series.slug}`} variant="pill">
            {t.seriesComplete}
          </ButtonLink>
        )}
      </div>
    </header>
  );
}

/** A course of the series the student doesn't have. */
export function MissingCourse({
  course: c,
  locale,
  t,
}: {
  course: Course;
  locale: Locale;
  t: Text;
}) {
  const href = c.kind === "recorded" ? `recorded/${c.slug}` : `live/${c.group_slug}`;
  return (
    <article className="border-stroke flex flex-wrap items-center justify-between gap-3 rounded-3xl border-2 border-dashed p-6">
      <div>
        <h3 className="font-display text-lg font-bold">
          {locale === "ar" ? c.title_ar : c.title_en}
        </h3>
        <p className="text-ink-muted text-sm">{canBuy(c) ? t.seriesMissing : t.seriesClosed}</p>
      </div>
      {canBuy(c) && (
        <ButtonLink href={`/${locale}/courses/${href}`} variant="secondary">
          {t.seriesBuy}
        </ButtonLink>
      )}
    </article>
  );
}
