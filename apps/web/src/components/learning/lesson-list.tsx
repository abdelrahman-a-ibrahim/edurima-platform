/** Lessons of a course with their state: done, open, preparing or locked (#15). */
import Link from "next/link";

import { CheckIcon, LockIcon, PlayIcon } from "@/components/icons";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { formatDateTime, formatDuration, interpolate } from "@/lib/format";
import type { MyLesson } from "@/lib/learning";

/** Release dates are set, and shown, in Cairo time. */
const TIME_ZONE = "Africa/Cairo";

/** "Watch in the app", "Opens Sunday 24 January, 18:00", "Video coming soon" or the length. */
export function lessonNote(lesson: MyLesson, locale: Locale, t: Dictionary["learn"]): string {
  if (!lesson.released && lesson.release_at) {
    return interpolate(t.opensAt, { time: formatDateTime(lesson.release_at, locale, TIME_ZONE) });
  }
  if (lesson.app_only) return t.inApp;
  if (!lesson.playable) return t.preparing;
  return lesson.duration_seconds ? formatDuration(lesson.duration_seconds) : "";
}

export function LessonList({
  courseId,
  lessons,
  locale,
  t,
}: {
  courseId: string;
  lessons: MyLesson[];
  locale: Locale;
  t: Dictionary["learn"];
}) {
  return (
    <ol className="flex flex-col gap-2">
      {lessons.map((lesson) => {
        const Icon = lesson.completed ? CheckIcon : lesson.released ? PlayIcon : LockIcon;
        const row = (
          <>
            <span
              className={cn(
                "border-ink grid size-9 shrink-0 place-items-center rounded-lg border-2",
                lesson.completed
                  ? "bg-teal text-white"
                  : lesson.released
                    ? "bg-accent text-accent-ink"
                    : "bg-surface-2 text-ink-muted",
              )}
            >
              <Icon className="size-5" />
            </span>
            <span className="flex flex-col">
              <span className="font-semibold">
                {locale === "ar" ? lesson.title_ar : lesson.title_en}
                {lesson.completed && <span className="sr-only"> ({t.completed})</span>}
              </span>
              <span className="text-ink-muted text-sm">{lessonNote(lesson, locale, t)}</span>
            </span>
          </>
        );
        const box = "border-stroke bg-surface flex items-center gap-3 rounded-2xl border-2 p-4";
        return (
          <li key={lesson.id}>
            {/* An open lesson has a page even before its video: its files may be there. */}
            {lesson.released ? (
              <Link
                href={`/${locale}/learn/${courseId}/${lesson.id}`}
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
    </ol>
  );
}
