"use client";
/**
 * Checkout of a full series (#326): one group per live course, then the
 * payment form shared with the other products.
 *
 * A course with a single open group has it chosen already. The server checks
 * the choice again and holds all seats together, or none.
 */
import { useState } from "react";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { bookingState } from "@/lib/booking";
import { cn } from "@/lib/cn";
import { formatDate, formatNumber, interpolate } from "@/lib/format";

import { CheckoutForm } from "./checkout-form";

/** What the page needs to know about a group. */
type Group = {
  id: string;
  name: string;
  starts_on: string;
  timezone: string;
  status: string;
  seats_left: number;
  booking_closes_at: string | null;
};

export type SeriesCheckoutCourse = {
  id: string;
  title: string;
  recorded: boolean;
  groups: Group[];
};

export function SeriesCheckout({
  locale,
  seriesId,
  courses,
  paymobAvailable,
  t,
}: {
  locale: Locale;
  seriesId: string;
  courses: SeriesCheckoutCourse[];
  paymobAvailable: boolean;
  t: Pick<Dictionary, "checkout" | "errors">;
}) {
  const s = t.checkout.series;
  const live = courses.filter((c) => !c.recorded);
  const [picked, setPicked] = useState<Record<string, string>>({});

  // The chosen group of a course, if it can still be booked; else its only open one.
  const chosen = (course: SeriesCheckoutCourse): string | undefined => {
    const open = course.groups.filter((g) => bookingState(g) === "open");
    return (open.find((g) => g.id === picked[course.id]) ?? (open.length === 1 ? open[0] : null))
      ?.id;
  };
  const cohortIds = live.map(chosen).filter((id) => id !== undefined);
  const ready = cohortIds.length === live.length;

  // The usual messages speak of one group; here there can be several.
  const errors = {
    ...t.errors,
    sold_out: s.soldOut,
    booking_closed: s.bookingClosed,
    already_enrolled: s.alreadyEnrolled,
  };

  return (
    <div className="flex flex-col gap-10">
      {live.length > 0 && (
        <section>
          <h2 className="font-display text-lg font-bold">{s.chooseTitle}</h2>
          <p className="text-ink-muted mt-1 text-sm">{s.chooseBody}</p>
          <div className="mt-4 flex flex-col gap-6">
            {live.map((course) => (
              <fieldset key={course.id} className="flex flex-col gap-2">
                <legend className="mb-2 font-semibold">{course.title}</legend>
                {course.groups.map((g) => {
                  const state = bookingState(g);
                  const isOpen = state === "open";
                  return (
                    <label
                      key={g.id}
                      className={cn(
                        "flex items-start gap-3 rounded-2xl border-2 p-4 transition",
                        isOpen ? "cursor-pointer" : "cursor-not-allowed opacity-60",
                        chosen(course) === g.id
                          ? "border-ink bg-surface shadow-[var(--shadow-chunky-sm)]"
                          : "border-stroke",
                      )}
                    >
                      <input
                        type="radio"
                        name={`group-${course.id}`}
                        value={g.id}
                        disabled={!isOpen}
                        checked={chosen(course) === g.id}
                        onChange={() => setPicked((old) => ({ ...old, [course.id]: g.id }))}
                        className="accent-accent mt-1 size-4"
                      />
                      <span className="flex flex-col gap-1">
                        <span className="font-semibold">{g.name}</span>
                        <span className="text-ink-muted text-sm">
                          {state === "full"
                            ? s.groupFull
                            : interpolate(s.seats, {
                                date: formatDate(g.starts_on, locale, g.timezone),
                                n: formatNumber(g.seats_left, locale),
                              })}
                        </span>
                      </span>
                    </label>
                  );
                })}
              </fieldset>
            ))}
          </div>
        </section>
      )}
      <CheckoutForm
        locale={locale}
        item={{ series_id: seriesId, cohort_ids: cohortIds }}
        blocked={ready ? undefined : s.chooseFirst}
        paymobAvailable={paymobAvailable}
        t={{ checkout: t.checkout, errors }}
      />
    </div>
  );
}
