/** The student's exercises as rows: what is open, solved or still closed (#376). */
import Link from "next/link";

import { ArrowForwardIcon, CheckIcon, LockIcon } from "@/components/icons";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import type { Exercise } from "@/lib/exercises";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";

/** Opening dates are set, and shown, in Cairo time. */
const TIME_ZONE = "Africa/Cairo";

/** One line under the title: when it opens, or how it went. */
export function exerciseNote(e: Exercise, locale: Locale, t: Dictionary["exercises"]): string {
  const n = (value: number) => formatNumber(value, locale);
  if (!e.open) {
    if (e.opens_at) {
      return interpolate(t.opensAt, { time: formatDateTime(e.opens_at, locale, TIME_ZONE) });
    }
    return e.after_lecture ? interpolate(t.opensWith, { n: n(e.after_lecture) }) : t.closed;
  }
  if (e.solved) return t.solved;
  const count = interpolate(t.questionCount, { n: n(e.questions) });
  if (e.best === null) return count;
  return interpolate(t.best, { n: n(e.best), total: n(e.questions) });
}

export function ExerciseList({
  exercises,
  locale,
  t,
  showCourse = false,
}: {
  exercises: Exercise[];
  locale: Locale;
  t: Dictionary["exercises"];
  /** Name the course too, where exercises of several courses are together. */
  showCourse?: boolean;
}) {
  const ar = locale === "ar";
  return (
    <ul className="flex flex-col gap-2">
      {exercises.map((e) => {
        const Icon = e.solved ? CheckIcon : e.open ? ArrowForwardIcon : LockIcon;
        const row = (
          <>
            <span
              className={cn(
                "border-ink grid size-9 shrink-0 place-items-center rounded-lg border-2",
                e.solved
                  ? "bg-teal text-white"
                  : e.open
                    ? "bg-accent text-accent-ink"
                    : "bg-surface-2 text-ink-muted",
              )}
            >
              <Icon className="size-5" />
            </span>
            <span className="flex min-w-0 flex-col">
              <span className="font-semibold">{ar ? e.title_ar : e.title_en}</span>
              <span className="text-ink-muted text-sm">
                {showCourse && `${ar ? e.course_title_ar : e.course_title_en} · `}
                {exerciseNote(e, locale, t)}
              </span>
            </span>
          </>
        );
        const box = "border-stroke bg-surface flex items-center gap-3 rounded-2xl border-2 p-4";
        return (
          <li key={e.id}>
            {e.open ? (
              <Link
                href={`/${locale}/exercises/${e.id}`}
                className={cn(box, "hover:border-accent")}
              >
                {row}
              </Link>
            ) : (
              <div className={cn(box, "opacity-75")}>{row}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
