/** A few lines about one child on the family page, and the way to the rest (#378). */
import { ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { Loaded } from "@/lib/catalog";
import type { StudentReport } from "@/lib/family";
import { attendanceOf } from "@/lib/family";
import { formatNumber, interpolate } from "@/lib/format";

import { NextLecture } from "./next-lecture";

export function ChildSummary({
  report,
  id,
  locale,
  t,
}: {
  report: Loaded<StudentReport>;
  id: string;
  locale: Locale;
  t: Dictionary;
}) {
  const p = t.progress;
  if (!report.ok) return <p className="text-ink-muted text-sm">{p.unavailable}</p>;
  const { next_lecture: next, groups } = report.data;
  const { attended, held } = attendanceOf(report.data);
  return (
    <div className="bg-surface-2 flex flex-col items-start gap-4 rounded-2xl p-4">
      <dl className="flex flex-wrap gap-x-10 gap-y-4">
        <div>
          <dt className="text-ink-muted text-sm">{p.next}</dt>
          <dd>{next ? <NextLecture lecture={next} locale={locale} /> : <p>{p.noNext}</p>}</dd>
        </div>
        {groups.length > 0 && (
          <div>
            <dt className="text-ink-muted text-sm">{p.attendance}</dt>
            <dd className="font-semibold">
              {held > 0
                ? interpolate(p.attended, {
                    n: formatNumber(attended, locale),
                    total: formatNumber(held, locale),
                  })
                : p.noneHeld}
            </dd>
          </div>
        )}
      </dl>
      <ButtonLink href={`/${locale}/family/${id}`} variant="secondary">
        {p.see}
      </ButtonLink>
    </div>
  );
}
