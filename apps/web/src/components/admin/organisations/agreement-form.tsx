"use client";
/** One agreement (#381): title, seats, dates, courses and notes. New ones start as a draft. */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { AdminAgreement } from "@/lib/admin";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

import { TextArea } from "../textarea";

/** A course to choose, already in the page's language. */
export type CourseChoice = { id: string; title: string; published: boolean; young: boolean };

export function AgreementForm({
  organisationId,
  agreement,
  courses,
  onDone,
  onCancel,
  t,
}: {
  organisationId: string;
  agreement?: AdminAgreement;
  courses: CourseChoice[];
  onDone: () => void;
  onCancel: () => void;
  t: Pick<Dictionary, "adminOrganisations" | "errors">;
}) {
  const a = t.adminOrganisations;
  const { busy, problem, run } = useAction();
  const [v, setV] = useState({
    title: agreement?.title ?? "",
    // Text while typing, so the field can be empty.
    seats: String(agreement?.seats ?? ""),
    staff_places: String(agreement?.staff_places ?? 20),
    starts_on: agreement?.starts_on ?? "",
    ends_on: agreement?.ends_on ?? "",
    notes: agreement?.notes ?? "",
    course_ids: agreement?.course_ids ?? [],
  });
  const set = (next: Partial<typeof v>) => setV((old) => ({ ...old, ...next }));
  // YYYY-MM-DD sorts like the dates themselves.
  const datesWrong = v.starts_on !== "" && v.ends_on !== "" && v.ends_on < v.starts_on;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const body = { ...v, seats: Number(v.seats), staff_places: Number(v.staff_places) };
    const answer = await run(() =>
      agreement
        ? api.PUT("/admin/agreements/{agreement_id}", {
            params: { path: { agreement_id: agreement.id } },
            body,
          })
        : api.POST("/admin/organisations/{organisation_id}/agreements", {
            params: { path: { organisation_id: organisationId } },
            body,
          }),
    );
    if (answer) onDone();
  }

  return (
    <form
      onSubmit={save}
      className="border-ink bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5"
    >
      <div className="grid gap-4 sm:grid-cols-[2fr_1fr_1fr]">
        <Field
          label={a.agreementTitle}
          hint={a.agreementTitleHint}
          required
          maxLength={160}
          dir="auto"
          value={v.title}
          onChange={(e) => set({ title: e.target.value })}
        />
        <Field
          label={a.seats}
          hint={a.seatsHint}
          type="number"
          min={1}
          max={100000}
          step={1}
          required
          value={v.seats}
          onChange={(e) => set({ seats: e.target.value })}
        />
        <Field
          label={a.staffPlaces}
          hint={a.staffPlacesHint}
          type="number"
          min={1}
          max={10000}
          step={1}
          required
          value={v.staff_places}
          onChange={(e) => set({ staff_places: e.target.value })}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={a.startsOn}
          hint={a.datesHint}
          type="date"
          required
          value={v.starts_on}
          onChange={(e) => set({ starts_on: e.target.value })}
        />
        <Field
          label={a.endsOn}
          type="date"
          required
          min={v.starts_on || undefined}
          error={datesWrong ? a.datesWrong : undefined}
          value={v.ends_on}
          onChange={(e) => set({ ends_on: e.target.value })}
        />
      </div>
      <fieldset>
        <legend className="text-sm font-semibold">{a.courses}</legend>
        {courses.length === 0 && <p className="text-ink-muted mt-2 text-sm">{a.noCourses}</p>}
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          {courses.map((c) => (
            <label
              key={c.id}
              className="border-stroke flex items-start gap-2.5 rounded-xl border-2 px-3 py-2 text-sm"
            >
              <input
                type="checkbox"
                className="accent-accent mt-0.5 size-4 shrink-0"
                checked={v.course_ids.includes(c.id)}
                onChange={(e) =>
                  set({
                    course_ids: e.target.checked
                      ? [...v.course_ids, c.id]
                      : v.course_ids.filter((id) => id !== c.id),
                  })
                }
              />
              <span>
                {c.title}
                {/* What to know before promising it to a school. */}
                {(c.young || !c.published) && (
                  <span className="text-ink-muted block text-xs">
                    {[c.young && a.young, !c.published && a.notPublished]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                )}
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <TextArea
        label={a.agreementNotes}
        hint={a.agreementNotesHint}
        rows={3}
        maxLength={4000}
        dir="auto"
        value={v.notes}
        onChange={(e) => set({ notes: e.target.value })}
      />
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={busy || datesWrong}>
          {agreement ? a.save : a.saveDraft}
        </Button>
        <Button type="button" variant="ghost" disabled={busy} onClick={onCancel}>
          {a.cancel}
        </Button>
      </div>
    </form>
  );
}
