/**
 * "Level 1 of Kubernetes": shows that a course belongs to a series (#325).
 * Renders nothing for a standalone course, or while series are not launched.
 */
import Link from "next/link";

import { LayersIcon } from "@/components/icons";
import { isAvailable } from "@/config/features";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { SeriesBadge as Badge } from "@/lib/catalog";
import { interpolate } from "@/lib/format";

export function SeriesBadge({
  badge,
  locale,
  t,
  link = false,
}: {
  badge: Badge | null;
  locale: Locale;
  t: Pick<Dictionary, "series">;
  /** Link to the series; off on cards, which are links themselves. */
  link?: boolean;
}) {
  if (!badge || !isAvailable("series")) return null;
  const ar = locale === "ar";
  const level = ar ? badge.level_ar : badge.level_en;
  const series = ar ? badge.title_ar : badge.title_en;
  const content = (
    <>
      <LayersIcon width={14} height={14} className="shrink-0" />
      {interpolate(level ? t.series.level : t.series.partOf, { level, series })}
    </>
  );
  const style =
    "border-stroke bg-surface-2 inline-flex w-fit items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold";
  return link ? (
    <Link
      href={`/${locale}/courses/series/${badge.slug}`}
      className={`${style} hover:border-ink transition`}
    >
      {content}
    </Link>
  ) : (
    <span className={style}>{content}</span>
  );
}
