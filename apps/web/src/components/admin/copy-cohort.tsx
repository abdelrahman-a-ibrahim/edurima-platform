"use client";
/**
 * "Copy this group" (#447): a new start date gives a draft with the same lectures,
 * seats, prices and instructors. Names and address fill in from the date until
 * the admin types their own; the form shows when the first lecture would be.
 */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { formatDateTime, groupName, interpolate } from "@/lib/format";
import { copySlug, daysBetween, movedStart } from "@/lib/group-copy";

import { adminProblem } from "./problem";

type Cohort = components["schemas"]["AdminCohortDetailOut"];
type Typed = { name_en?: string; name_ar?: string; slug?: string };

export function CopyCohort({
  cohort,
  courseSlug,
  locale,
  t,
}: {
  cohort: Cohort;
  courseSlug: string;
  locale: Locale;
  t: Pick<Dictionary, "adminCohorts" | "errors">;
}) {
  const a = t.adminCohorts;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [open, setOpen] = useState(false);
  const [startsOn, setStartsOn] = useState("");
  // What the admin changed by hand; everything else follows the date.
  const [typed, setTyped] = useState<Typed>({});
  const values = {
    name_en: typed.name_en ?? (startsOn && groupName(cohort.course_title_en, startsOn, "en")),
    name_ar: typed.name_ar ?? (startsOn && groupName(cohort.course_title_ar, startsOn, "ar")),
    slug: typed.slug ?? (startsOn && copySlug(courseSlug, startsOn)),
  };
  const field = (name: keyof Typed) => ({
    value: values[name],
    required: true,
    onChange: (e: { target: { value: string } }) =>
      setTyped((now) => ({ ...now, [name]: e.target.value })),
  });

  // The first lecture that is copied, before and after the move.
  const first = cohort.sessions.find((s) => s.status !== "cancelled");
  const moved =
    first && startsOn && movedStart(first.starts_at, cohort.starts_on, startsOn, cohort.timezone);
  const otherDay = startsOn !== "" && daysBetween(cohort.starts_on, startsOn) % 7 !== 0;

  async function submit(event: FormEvent) {
    event.preventDefault();
    const result = await run(() =>
      api.POST("/admin/cohorts/{cohort_id}/copy", {
        params: { path: { cohort_id: cohort.id } },
        body: { starts_on: startsOn, ...values },
      }),
    );
    if (result?.data) router.push(`/${locale}/admin/cohorts/${result.data.id}`);
  }

  if (!open) {
    return (
      <div className="flex flex-col items-start gap-3">
        <p className="text-ink-muted text-sm">{a.copyBody}</p>
        <Button type="button" variant="secondary" onClick={() => setOpen(true)}>
          {a.copy}
        </Button>
      </div>
    );
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <p className="text-ink-muted text-sm">{a.copyBody}</p>
      <Field
        label={a.startsOn}
        type="date"
        required
        value={startsOn}
        onChange={(e) => setStartsOn(e.target.value)}
      />
      {/* What the date means for the lectures. */}
      <div role="status" className="text-sm">
        {moved && (
          <p className="font-semibold">
            {interpolate(a.copyFirst, { when: formatDateTime(moved, locale, cohort.timezone) })}
          </p>
        )}
        {otherDay && <p className="text-ink-muted mt-1">{a.copyOtherDay}</p>}
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={a.nameEn} dir="ltr" maxLength={160} {...field("name_en")} />
        <Field label={a.nameAr} dir="rtl" maxLength={160} {...field("name_ar")} />
      </div>
      <Field
        label={a.slug}
        hint={a.slugHint}
        dir="ltr"
        autoCapitalize="none"
        pattern="[a-z0-9]+(-[a-z0-9]+)*"
        minLength={3}
        maxLength={80}
        {...field("slug")}
      />
      {problem && <Alert tone="error">{adminProblem(t, problem)}</Alert>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={busy}>
          {a.create}
        </Button>
        <Button type="button" variant="ghost" disabled={busy} onClick={() => setOpen(false)}>
          {a.close}
        </Button>
      </div>
    </form>
  );
}
