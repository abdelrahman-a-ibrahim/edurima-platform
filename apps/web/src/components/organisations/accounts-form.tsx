"use client";
/**
 * Accounts for students without an email (#382). The school first confirms that
 * the guardians agreed: `organisation.consentItems` is a legal text, so change
 * CONSENT_VERSION in the API's `organisations/classes.py` with it.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { api } from "@/lib/api/client";
import { formatNumber, interpolate } from "@/lib/format";
import { readPupils } from "@/lib/people-list";

import { CredentialsTable } from "./credentials-table";
import { ListInput } from "./list-input";
import { type Credentials, type OrganisationText, peopleProblem } from "./types";

/** The most accounts the API makes in one request. */
const BATCH = 50;

export function AccountsForm({
  classId,
  consentVersion,
  locale,
  t,
}: {
  classId: string;
  consentVersion: string;
  locale: Locale;
  t: OrganisationText;
}) {
  const o = t.organisation;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [text, setText] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [made, setMade] = useState<Credentials[]>([]);
  const { rows, wrong } = readPupils(text);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    let done = 0;
    while (done < rows.length) {
      const students = rows.slice(done, done + BATCH);
      const answer = await run(() =>
        api.POST("/classes/{class_id}/accounts", {
          params: { path: { class_id: classId } },
          body: { consent: { version: consentVersion, locale }, students },
        }),
      );
      if (!answer?.data) break;
      // Shown at once: a later error must not lose these passwords.
      const accounts = answer.data;
      setMade((old) => [...old, ...accounts]);
      done += students.length;
    }
    if (!done) return;
    setText(
      rows
        .slice(done)
        .map((r) => [r.full_name, r.birth_date, r.username ?? ""].join(", "))
        .join("\n"),
    );
    router.refresh();
  }

  return (
    <div className="flex flex-col gap-4">
      <form
        onSubmit={submit}
        className="border-stroke bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5"
      >
        <div>
          <h3 className="font-display text-lg font-bold">{o.accountsTitle}</h3>
          <p className="text-ink-muted mt-1 text-sm">{o.accountsBody}</p>
        </div>
        <ListInput
          label={o.accountsList}
          hint={o.accountsHint}
          example={o.accountsExample}
          value={text}
          wrong={wrong}
          onChange={setText}
          t={o}
        />
        <fieldset className="border-stroke bg-surface-2/60 rounded-2xl border-2 p-4">
          <legend className="px-1 text-sm font-semibold">{o.consentTitle}</legend>
          <ul className="flex list-disc flex-col gap-2 ps-5 text-sm">
            {o.consentItems.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
          <label className="mt-4 flex items-start gap-3 text-sm font-semibold">
            <input
              type="checkbox"
              className="accent-accent mt-0.5 size-4 shrink-0"
              checked={agreed}
              onChange={(e) => setAgreed(e.target.checked)}
            />
            <span>{o.consentAgree}</span>
          </label>
        </fieldset>
        {problem && <Alert tone="error">{peopleProblem(t, problem)}</Alert>}
        <Button
          type="submit"
          disabled={busy || !agreed || rows.length === 0 || wrong.length > 0}
          className="self-start"
        >
          {interpolate(o.accountsButton, { n: formatNumber(rows.length, locale) })}
        </Button>
      </form>
      {made.length > 0 && <CredentialsTable rows={made} t={o} />}
    </div>
  );
}
