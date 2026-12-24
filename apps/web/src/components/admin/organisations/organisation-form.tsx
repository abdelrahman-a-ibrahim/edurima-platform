"use client";
/**
 * Name, type, contact person and notes of an organisation (#381). Without
 * `organisation` it adds a new one and opens its page. Archiving is a button of
 * its own, so nobody does it by saving a form.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { AdminOrganisationDetail } from "@/lib/admin";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";

import { Select } from "../select";
import { TextArea } from "../textarea";

type Values = components["schemas"]["OrganisationIn"];
const TYPES = ["school", "university", "company"] as const;

export function OrganisationForm({
  organisation,
  locale,
  t,
}: {
  organisation?: AdminOrganisationDetail;
  locale: string;
  t: Pick<Dictionary, "adminOrganisations" | "errors">;
}) {
  const a = t.adminOrganisations;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [saved, setSaved] = useState(false);
  // Only the form's fields: the API's answer also has the agreements.
  const [v, setV] = useState({
    name: organisation?.name ?? "",
    org_type: organisation?.org_type ?? ("school" as const),
    contact_name: organisation?.contact_name ?? "",
    contact_email: organisation?.contact_email ?? "",
    contact_phone: organisation?.contact_phone ?? "",
    notes: organisation?.notes ?? "",
    archived: organisation?.archived ?? false,
  });

  function change(next: Partial<Values>) {
    setV((old) => ({ ...old, ...next }) as typeof old);
    setSaved(false);
  }

  /** Send the whole form; `archived` is the only field a button sets. */
  async function send(archived: boolean) {
    setSaved(false);
    const body = { ...v, archived };
    if (!organisation) {
      const answer = await run(() => api.POST("/admin/organisations", { body }));
      if (answer?.data) router.push(`/${locale}/admin/organisations/${answer.data.id}`);
      return;
    }
    const answer = await run(() =>
      api.PUT("/admin/organisations/{organisation_id}", {
        params: { path: { organisation_id: organisation.id } },
        body,
      }),
    );
    if (!answer) return;
    setV(body);
    setSaved(true);
    router.refresh();
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void send(v.archived);
      }}
      className="border-stroke bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5"
    >
      <h2 className="font-display text-xl font-bold">{a.details}</h2>
      <div className="grid gap-4 sm:grid-cols-[2fr_1fr]">
        <Field
          label={a.name}
          required
          maxLength={160}
          dir="auto"
          value={v.name}
          onChange={(e) => change({ name: e.target.value })}
        />
        <Select
          label={a.type}
          value={v.org_type}
          onChange={(e) => change({ org_type: e.target.value as Values["org_type"] })}
        >
          {TYPES.map((type) => (
            <option key={type} value={type}>
              {a.types[type]}
            </option>
          ))}
        </Select>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field
          label={a.contactName}
          hint={a.contactHint}
          maxLength={120}
          dir="auto"
          value={v.contact_name}
          onChange={(e) => change({ contact_name: e.target.value })}
        />
        <Field
          label={a.contactEmail}
          type="email"
          dir="ltr"
          value={v.contact_email}
          onChange={(e) => change({ contact_email: e.target.value })}
        />
        <Field
          label={a.contactPhone}
          type="tel"
          dir="ltr"
          maxLength={32}
          value={v.contact_phone}
          onChange={(e) => change({ contact_phone: e.target.value })}
        />
      </div>
      <TextArea
        label={a.notes}
        hint={a.notesHint}
        rows={3}
        maxLength={4000}
        dir="auto"
        value={v.notes}
        onChange={(e) => change({ notes: e.target.value })}
      />
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {saved && <Alert tone="success">{a.saved}</Alert>}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={busy || !v.name.trim()}>
          {organisation ? a.save : a.create}
        </Button>
        {organisation && (
          <Button
            type="button"
            variant="ghost"
            title={a.archiveHint}
            disabled={busy || !v.name.trim()}
            onClick={() => send(!v.archived)}
          >
            {v.archived ? a.restore : a.archive}
          </Button>
        )}
      </div>
    </form>
  );
}
