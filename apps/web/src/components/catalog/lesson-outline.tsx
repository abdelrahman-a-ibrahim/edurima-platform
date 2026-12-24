/** The lessons of a recorded course, for people who haven't bought it (#30, #403). */
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { components } from "@/lib/api/schema";
import { formatDateTime, formatDuration, formatNumber, interpolate } from "@/lib/format";

type Lesson = components["schemas"]["OutlineLessonOut"];

/** Length of the whole course in seconds; null until every video is ready, so it is honest. */
export function totalSeconds(lessons: Lesson[]): number | null {
  if (!lessons.every((l) => l.duration_seconds)) return null;
  return lessons.reduce((sum, l) => sum + (l.duration_seconds ?? 0), 0);
}

export function LessonOutline({
  lessons,
  now,
  locale,
  t,
}: {
  lessons: Lesson[];
  /** ISO time of the request: a lesson that opens later says when. */
  now: string;
  locale: Locale;
  t: Pick<Dictionary, "recordedCourse">;
}) {
  const r = t.recordedCourse;
  return (
    <ol className="mt-5 flex flex-col gap-3">
      {lessons.map((l) => (
        <li
          key={l.position}
          className="border-stroke bg-surface flex items-center gap-4 rounded-2xl border-2 p-4"
        >
          <span className="border-ink bg-accent font-display grid size-10 shrink-0 place-items-center rounded-lg border-2 font-bold text-white">
            {formatNumber(l.position, locale)}
          </span>
          <div className="flex flex-col">
            <span className="font-semibold">{locale === "ar" ? l.title_ar : l.title_en}</span>
            <span className="text-ink-muted text-sm">
              {l.release_at && l.release_at > now
                ? interpolate(r.opensAt, {
                    time: formatDateTime(l.release_at, locale, "Africa/Cairo"),
                  })
                : l.duration_seconds
                  ? formatDuration(l.duration_seconds)
                  : r.preparing}
              {l.app_only && ` · ${r.inApp}`}
            </span>
          </div>
        </li>
      ))}
    </ol>
  );
}
