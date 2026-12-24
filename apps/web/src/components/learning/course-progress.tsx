/** Progress of a recorded course: the bar, and its card on the dashboard (#15). */
import Link from "next/link";

import { ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { formatNumber, interpolate } from "@/lib/format";
import type { MyCourse } from "@/lib/learning";

type Props = { course: MyCourse; locale: Locale; t: Dictionary["learn"] };
/** The bar needs the numbers only, so a guardian's report can use it too (#378). */
type Numbers = Pick<MyCourse, "lessons_done" | "lessons_total" | "percent">;

/** "Completed 3 of 12" with a bar. */
export function CourseProgress({ course, locale, t }: Omit<Props, "course"> & { course: Numbers }) {
  const label = interpolate(t.progress, {
    done: formatNumber(course.lessons_done, locale),
    total: formatNumber(course.lessons_total, locale),
  });
  return (
    <div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuenow={course.percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="border-ink bg-page h-4 overflow-hidden rounded-full border-2"
      >
        <div className="bg-teal h-full" style={{ width: `${course.percent}%` }} />
      </div>
      <p className="text-ink-muted mt-1 text-sm" aria-hidden>
        {label}
      </p>
    </div>
  );
}

/** "Start" or "Continue": straight into the next lesson. */
export function ContinueButton({ course, locale, t }: Props) {
  if (!course.next_lesson_id) return null;
  return (
    <ButtonLink href={`/${locale}/learn/${course.id}/${course.next_lesson_id}`}>
      {course.lessons_done > 0 ? t.continue : t.start}
    </ButtonLink>
  );
}

/** One recorded course on the dashboard. */
export function CourseCard({ course, locale, t }: Props) {
  return (
    <article className="border-ink bg-surface flex flex-col gap-4 rounded-3xl border-2 p-6">
      <h3 className="font-display text-xl font-bold">
        <Link href={`/${locale}/learn/${course.id}`} className="hover:text-accent">
          {locale === "ar" ? course.title_ar : course.title_en}
        </Link>
      </h3>
      <CourseProgress course={course} locale={locale} t={t} />
      <div className="mt-auto">
        <ContinueButton course={course} locale={locale} t={t} />
      </div>
    </article>
  );
}
