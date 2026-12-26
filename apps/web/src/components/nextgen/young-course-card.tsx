/**
 * Card of a course for ages 9 to 17 (#371): ages, title, how much it covers,
 * the price, whether it is live or recorded, and whether it can be bought now.
 */
import Link from "next/link";

import { GroupPrice } from "@/components/catalog/group-price";
import { ArrowForwardIcon, BookIcon } from "@/components/icons";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { YoungCourse } from "@/lib/catalog";
import { cn } from "@/lib/cn";
import { formatNumber, interpolate } from "@/lib/format";

import { agesText } from "./ages";

export function YoungCourseCard({
  course: c,
  locale,
  t,
}: {
  course: YoungCourse;
  locale: Locale;
  t: Pick<Dictionary, "nextgen" | "cohort">;
}) {
  const ar = locale === "ar";
  const n = t.nextgen;
  const recorded = c.kind === "recorded";
  const state = recorded
    ? c.available
      ? n.recordedOpen
      : n.recordedSoon
    : c.available
      ? n.groupOpen
      : n.groupSoon;
  return (
    <Link
      href={`/${locale}/nextgen/courses/${c.slug}`}
      className="group border-ink bg-surface flex flex-col rounded-2xl border-2 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-1 hover:shadow-[var(--shadow-chunky)]"
    >
      <div className="flex flex-1 flex-col gap-2 p-6">
        <div className="flex flex-wrap gap-2">
          <span className="bg-ink text-page rounded-full px-2.5 py-0.5 text-xs font-bold">
            {recorded ? n.recorded : n.live}
          </span>
          <span
            className={cn(
              "rounded-full border px-2.5 py-0.5 text-xs font-semibold",
              c.available
                ? "border-success/40 bg-success/10 text-success"
                : "border-stroke bg-surface-2 text-ink-muted",
            )}
          >
            {state}
          </span>
        </div>
        <h3 className="font-display text-xl font-bold">{ar ? c.title_ar : c.title_en}</h3>
        <p className="text-ink-muted text-sm">{ar ? c.summary_ar : c.summary_en}</p>
        <p className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-1 pt-2 text-sm font-semibold">
          <span>{agesText(c.age_min, c.age_max, locale, t)}</span>
          <span className="text-teal-ink inline-flex items-center gap-1.5">
            <BookIcon width={16} height={16} />
            {interpolate(n.unitCount, { n: formatNumber(c.unit_count, locale) })}
          </span>
        </p>
      </div>
      {/* Dashed tear line, like the other course cards. */}
      <div className="border-stroke border-t-2 border-dashed" aria-hidden="true" />
      <div className="flex items-center justify-between gap-3 p-6">
        {/* A course can be shown before its price is set; its groups can't open until then. */}
        {c.price.egp_minor > 0 ? (
          // The section is for Egypt's school years: Cairo's time.
          <GroupPrice of={c} timeZone="Africa/Cairo" locale={locale} t={t.cohort} />
        ) : (
          <span className="text-ink-muted text-sm">{recorded ? n.priceSoon : n.priceLater}</span>
        )}
        <span className="text-accent inline-flex items-center gap-1 text-sm font-semibold">
          {n.seeCurriculum}
          <ArrowForwardIcon />
        </span>
      </div>
    </Link>
  );
}
