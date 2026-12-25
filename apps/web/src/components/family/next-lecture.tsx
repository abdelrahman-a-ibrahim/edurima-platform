/** The soonest lecture of a child, for their guardian (#378). There is no Join button here. */
import type { Locale } from "@/i18n/config";
import type { StudentReport } from "@/lib/family";
import { formatDateTime } from "@/lib/format";

export function NextLecture({
  lecture,
  locale,
}: {
  lecture: NonNullable<StudentReport["next_lecture"]>;
  locale: Locale;
}) {
  const ar = locale === "ar";
  return (
    <>
      <p className="font-semibold">{ar ? lecture.title_ar : lecture.title_en}</p>
      <p className="text-ink-muted text-sm">
        {ar ? lecture.course_title_ar : lecture.course_title_en}
      </p>
      <p className="text-ink-muted text-sm">
        <bdi>{formatDateTime(lecture.starts_at, locale, lecture.timezone)}</bdi>
      </p>
    </>
  );
}
