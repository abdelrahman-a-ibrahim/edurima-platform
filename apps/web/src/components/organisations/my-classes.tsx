/** On "My learning" (#383): the visitor's classes, their courses, and until when they are open. */
import { ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { formatDate, interpolate } from "@/lib/format";
import type { MyClass } from "@/lib/organisations";

export function MyClasses({
  classes,
  locale,
  t,
}: {
  classes: MyClass[];
  locale: Locale;
  t: Dictionary["organisation"];
}) {
  return (
    <ul className="flex flex-col gap-4">
      {classes.map((c) => (
        <li key={c.id} className="border-ink bg-surface rounded-3xl border-2 p-6">
          <h2 className="font-display text-xl font-bold">
            {interpolate(t.myClass, { name: c.organisation_name })}
          </h2>
          <p className="text-ink-muted text-sm">
            <bdi>{c.name}</bdi> ·{" "}
            {c.open
              ? interpolate(t.openUntil, { date: formatDate(c.ends_on, locale, "UTC") })
              : interpolate(t.opensOn, { date: formatDate(c.starts_on, locale, "UTC") })}
          </p>
          {c.courses.length > 0 && (
            <ul className="mt-4 flex flex-col gap-2">
              {c.courses.map((course) => (
                <li
                  key={course.id}
                  className="border-stroke flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 p-3"
                >
                  <span className="font-semibold">
                    {locale === "ar" ? course.title_ar : course.title_en}
                  </span>
                  {/* Recorded: its lessons. Ours and live: the group below. Else their teacher. */}
                  {c.open &&
                    (course.kind === "recorded" ? (
                      <ButtonLink href={`/${locale}/learn/${course.id}`} variant="pill">
                        {t.openCourse}
                      </ButtonLink>
                    ) : course.cohort_id ? (
                      <ButtonLink href={`#group-${course.cohort_id}`} variant="pill">
                        {t.seeLectures}
                      </ButtonLink>
                    ) : (
                      <span className="text-ink-muted text-sm">{t.ownTeacher}</span>
                    ))}
                </li>
              ))}
            </ul>
          )}
        </li>
      ))}
    </ul>
  );
}
