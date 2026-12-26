/** A rating as five stars (#458); the words are there for people who only hear the page. */
import { StarIcon } from "@/components/icons";
import type { Locale } from "@/i18n/config";
import { cn } from "@/lib/cn";
import { formatNumber, interpolate } from "@/lib/format";

export function Stars({
  rating,
  label,
  locale,
}: {
  rating: number;
  /** "{n} of 5 stars" */
  label: string;
  locale: Locale;
}) {
  return (
    <span
      role="img"
      aria-label={interpolate(label, { n: formatNumber(rating, locale) })}
      className="inline-flex gap-0.5"
    >
      {[1, 2, 3, 4, 5].map((n) => (
        <StarIcon
          key={n}
          width={18}
          height={18}
          className={cn(n <= Math.round(rating) ? "fill-sun" : "text-ink-muted")}
        />
      ))}
    </span>
  );
}
