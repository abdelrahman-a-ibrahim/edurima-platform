/**
 * What students say, on a course page (#458): the average of every published
 * review, the newest ones, and how many are not shown. A course nobody reviewed
 * has no such section.
 */
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { formatMonth, formatNumber, interpolate } from "@/lib/format";
import type { CourseReviews as Reviews } from "@/lib/reviews";

import { Stars } from "./stars";

export function CourseReviews({
  reviews,
  locale,
  t,
}: {
  reviews: Reviews | null;
  locale: Locale;
  t: Dictionary["reviews"];
}) {
  if (!reviews || reviews.published + reviews.hidden + reviews.waiting === 0) return null;
  const n = (value: number) => formatNumber(value, locale);
  return (
    <section id="reviews" className="scroll-mt-24">
      <h2 className="font-display text-2xl font-bold">{t.section}</h2>
      {reviews.average !== null ? (
        <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
          <Stars rating={reviews.average} label={t.stars} locale={locale} />
          <span className="font-semibold">
            {interpolate(t.average, { n: n(reviews.average), count: n(reviews.published) })}
          </span>
        </p>
      ) : (
        <p className="text-ink-muted mt-2">
          {interpolate(t.tooFew, { n: n(reviews.published), needed: n(reviews.needed) })}
        </p>
      )}
      {/* Said openly, so nobody has to wonder whether only the good ones are here. */}
      <p className="text-ink-muted mt-1 text-sm">
        {t.how}
        {reviews.waiting > 0 && ` ${interpolate(t.waitingCount, { n: n(reviews.waiting) })}`}
        {reviews.hidden > 0 && ` ${interpolate(t.hiddenCount, { n: n(reviews.hidden) })}`}
      </p>
      {reviews.reviews.length > 0 && (
        <ul className="mt-5 flex flex-col gap-3">
          {reviews.reviews.map((r) => (
            <li key={r.id} className="border-stroke bg-surface rounded-2xl border-2 p-5">
              <Stars rating={r.rating} label={t.stars} locale={locale} />
              {/* As written: line breaks stay, nothing in it becomes a link. */}
              <p dir="auto" className="mt-2 [overflow-wrap:anywhere] whitespace-pre-line">
                {r.text}
              </p>
              <p className="text-ink-muted mt-2 text-sm">
                <bdi>{r.name || (r.by_guardian ? t.guardian : t.student)}</bdi>
                {" · "}
                {formatMonth(`${r.month}-01`, locale)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
