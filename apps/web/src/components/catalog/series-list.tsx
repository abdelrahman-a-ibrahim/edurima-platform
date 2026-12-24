/**
 * Series on sale (#325), under the course list. Belongs inside <Suspense>.
 * Renders nothing when there are none or the API is down: the list above it
 * already explains an outage.
 */
import Link from "next/link";
import { connection } from "next/server";

import { ArrowForwardIcon } from "@/components/icons";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { listSeries } from "@/lib/catalog";
import { formatMoney, formatNumber, interpolate } from "@/lib/format";

export async function SeriesList({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const result = await listSeries();
  if (!result.ok || result.data.length === 0) return null;
  const ar = locale === "ar";
  const s = t.series;

  return (
    <section className="mt-14" aria-labelledby="series-title">
      <h2 id="series-title" className="font-display text-2xl font-extrabold">
        {s.sectionTitle}
      </h2>
      <p className="text-ink-muted mt-1">{s.sectionBody}</p>
      <div className="mt-6 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {result.data.map((x) => {
          const saving = x.separate_price.egp_minor - x.price.egp_minor;
          return (
            <Link
              key={x.id}
              href={`/${locale}/courses/series/${x.slug}`}
              className="border-ink bg-surface flex flex-col gap-2 rounded-2xl border-2 p-6 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-1 hover:shadow-[var(--shadow-chunky)]"
            >
              <h3 className="font-display text-xl font-bold">{ar ? x.title_ar : x.title_en}</h3>
              <p className="text-ink-muted text-sm">{ar ? x.summary_ar : x.summary_en}</p>
              <p className="text-teal-ink text-xs font-semibold">
                {interpolate(s.courses, { n: formatNumber(x.course_count, locale) })}
              </p>
              <div className="mt-auto pt-4">
                {saving > 0 && (
                  <p className="text-success text-sm font-semibold">
                    {interpolate(s.saving, { price: formatMoney(saving, "EGP", locale) })}
                  </p>
                )}
                <div className="flex items-center justify-between">
                  <span className="font-display text-2xl font-extrabold">
                    {formatMoney(x.price.egp_minor, "EGP", locale)}
                  </span>
                  <span className="text-accent inline-flex items-center gap-1 text-sm font-semibold">
                    {s.viewSeries}
                    <ArrowForwardIcon />
                  </span>
                </div>
              </div>
            </Link>
          );
        })}
      </div>
    </section>
  );
}
