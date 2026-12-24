"use client";
/** Add a class, or change its name and courses, or delete it when it is empty (#382). */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Select } from "@/components/admin/select";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { interpolate } from "@/lib/format";

import { type OrganisationText, peopleProblem } from "./types";

type Agreement = components["schemas"]["AgreementSummaryOut"];

export function ClassForm({
  organisationId,
  agreements,
  current,
  locale,
  t,
}: {
  organisationId: string;
  /** Those a class can be added to; for an existing class, its own. */
  agreements: Agreement[];
  current?: { id: string; name: string; course_ids: string[]; students: number };
  locale: Locale;
  t: OrganisationText;
}) {
  const o = t.organisation;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const all = (a?: Agreement) => a?.courses.map((c) => c.id) ?? [];
  const [agreementId, setAgreementId] = useState(agreements[0]?.id ?? "");
  const agreement = agreements.find((a) => a.id === agreementId);
  const [name, setName] = useState(current?.name ?? "");
  // Most classes study everything that was agreed.
  const [courses, setCourses] = useState(current?.course_ids ?? all(agreements[0]));
  const [saved, setSaved] = useState(false);
  const home = `/${locale}/organisations/${organisationId}`;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setSaved(false);
    const body = { name, course_ids: courses };
    const answer = await run(() =>
      current
        ? api.PUT("/classes/{class_id}", { params: { path: { class_id: current.id } }, body })
        : api.POST("/organisations/{organisation_id}/classes", {
            params: { path: { organisation_id: organisationId } },
            body: { ...body, agreement_id: agreementId },
          }),
    );
    if (!answer?.data) return;
    if (current) {
      setSaved(true);
      router.refresh();
    } else router.push(`${home}/classes/${answer.data.id}`);
  }

  async function remove() {
    if (!current || !window.confirm(interpolate(o.deleteClassConfirm, { name: current.name }))) {
      return;
    }
    const answer = await run<unknown>(() =>
      api.DELETE("/classes/{class_id}", { params: { path: { class_id: current.id } } }),
    );
    if (answer) router.push(home);
  }

  return (
    <form
      onSubmit={submit}
      className="border-stroke bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5"
    >
      <h3 className="font-display text-lg font-bold">{current ? o.editClass : o.newClass}</h3>
      <Field
        label={o.className}
        required
        maxLength={120}
        dir="auto"
        value={name}
        onChange={(e) => setName(e.target.value)}
      />
      {!current && agreements.length > 1 && (
        <Select
          label={o.agreement}
          value={agreementId}
          onChange={(e) => {
            setAgreementId(e.target.value);
            setCourses(all(agreements.find((a) => a.id === e.target.value)));
          }}
        >
          {agreements.map((a) => (
            <option key={a.id} value={a.id}>
              {a.title}
            </option>
          ))}
        </Select>
      )}
      <fieldset>
        <legend className="text-sm font-semibold">{o.courses}</legend>
        <div className="mt-2 flex flex-col gap-2">
          {agreement?.courses.map((c) => (
            <label key={c.id} className="flex items-start gap-2.5 text-sm">
              <input
                type="checkbox"
                className="accent-accent mt-0.5 size-4 shrink-0"
                checked={courses.includes(c.id)}
                onChange={(e) =>
                  setCourses((old) =>
                    e.target.checked ? [...old, c.id] : old.filter((id) => id !== c.id),
                  )
                }
              />
              {locale === "ar" ? c.title_ar : c.title_en}
            </label>
          ))}
        </div>
      </fieldset>
      {problem && <Alert tone="error">{peopleProblem(t, problem)}</Alert>}
      {saved && <Alert tone="success">{o.saved}</Alert>}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={busy || !name.trim()}>
          {current ? o.save : o.addClass}
        </Button>
        {current && current.students === 0 && (
          <Button type="button" variant="ghost" disabled={busy} onClick={remove}>
            {o.deleteClass}
          </Button>
        )}
      </div>
    </form>
  );
}
