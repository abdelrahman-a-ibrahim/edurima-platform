/**
 * The price of a place in a group: what it costs now and, while an early price
 * counts, the normal price struck through and until when (#485).
 */
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { CohortSummary } from "@/lib/catalog";
import { cn } from "@/lib/cn";
import { formatDateTime, formatMoney, interpolate } from "@/lib/format";

type Props = {
  /** A group, or a course with the price of its cheapest open group. */
  of: Pick<CohortSummary, "price" | "early">;
  timeZone: string;
  locale: Locale;
  /** Also in dollars, on the pages of one course. */
  dollars?: boolean;
  /** Size of the price itself. */
  className?: string;
  t: Dictionary["cohort"];
};

export function GroupPrice({ of, timeZone, locale, dollars, className, t }: Props) {
  const { price, early } = of;
  return (
    <div>
      <p className="flex flex-wrap items-baseline gap-x-2">
        <span className={cn("font-display text-2xl font-extrabold", className)}>
          {formatMoney(price.egp_minor, "EGP", locale)}
        </span>
        {early && (
          <s className="text-ink-muted text-sm">
            {/* A screen reader doesn't say that a text is struck through. */}
            <span className="sr-only">{t.normalPrice} </span>
            {formatMoney(early.regular.egp_minor, "EGP", locale)}
          </s>
        )}
      </p>
      {dollars && (
        <p className="text-ink-muted text-sm">{formatMoney(price.usd_minor, "USD", locale)}</p>
      )}
      {early && (
        <p className="text-teal-ink mt-1 text-sm font-semibold">
          {interpolate(t.earlyUntil, { when: formatDateTime(early.until, locale, timeZone) })}
        </p>
      )}
    </div>
  );
}
