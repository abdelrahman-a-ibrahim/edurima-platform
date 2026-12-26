"use client";
/**
 * Where the team's emails go, and their language (#474). Every save sends an
 * email to the address, so a typing mistake shows at once.
 */
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { TeamInbox } from "@/lib/admin";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { interpolate } from "@/lib/format";

export function TeamInboxForm({
  initial,
  t,
}: {
  /** What is set now; a null email: nothing yet. */
  initial: TeamInbox;
  t: Pick<Dictionary, "adminSettings" | "errors">;
}) {
  const s = t.adminSettings;
  const { busy, problem, run } = useAction();
  // The address that counts now, apart from what is being typed.
  const [current, setCurrent] = useState(initial.email);
  const [email, setEmail] = useState(initial.email ?? "");
  const [locale, setLocale] = useState(initial.locale === "en" ? "en" : "ar");
  const [asking, setAsking] = useState(false);
  // The language is always one of two, so a refused form means the address.
  const wrong = problem?.code === "validation_error";
  const [done, setDone] = useState<string | null>(null);

  async function save(event: FormEvent) {
    event.preventDefault();
    setDone(null);
    const body = { email: email.trim(), locale: locale as "ar" | "en" };
    const answer = await run(() => api.PUT("/admin/team-inbox", { body }));
    if (!answer?.data?.email) return;
    setCurrent(answer.data.email);
    setEmail(answer.data.email);
    setDone(interpolate(s.saved, { email: answer.data.email }));
  }

  async function remove() {
    setDone(null);
    if (!(await run(() => api.DELETE("/admin/team-inbox")))) return;
    setAsking(false);
    setCurrent(null);
    setEmail("");
    setDone(s.removed);
  }

  return (
    <form
      onSubmit={save}
      className="border-stroke bg-surface mt-8 flex flex-col gap-6 rounded-3xl border-2 p-6"
    >
      <div>
        <h2 className="font-display text-2xl font-extrabold">{s.teamTitle}</h2>
        <p className="text-ink-muted mt-1 text-sm">{s.teamBody}</p>
        <ul className="text-ink-muted mt-2 list-disc ps-5 text-sm">
          {s.teamGets.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      </div>
      {!current && <p className="border-sun rounded-xl border-2 p-4 text-sm">{s.none}</p>}
      <Field
        label={s.email}
        hint={s.emailHint}
        type="email"
        dir="ltr"
        required
        maxLength={254}
        value={email}
        error={wrong ? s.emailWrong : undefined}
        onChange={(e) => setEmail(e.target.value)}
      />
      <fieldset>
        <legend className="text-sm font-semibold">{s.language}</legend>
        <div className="mt-2 flex flex-wrap gap-6">
          {(["ar", "en"] as const).map((code) => (
            <label key={code} className="flex items-center gap-2">
              <input
                type="radio"
                name="locale"
                value={code}
                checked={locale === code}
                onChange={() => setLocale(code)}
                className="accent-accent size-4"
              />
              <span lang={code}>{s.languages[code]}</span>
            </label>
          ))}
        </div>
      </fieldset>

      {problem && !wrong && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {done && <Alert tone="success">{done}</Alert>}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={busy}>
          {s.save}
        </Button>
        {current && !asking && (
          <Button type="button" variant="ghost" disabled={busy} onClick={() => setAsking(true)}>
            {s.remove}
          </Button>
        )}
      </div>
      {asking && (
        <div className="flex flex-wrap items-center gap-2">
          <p className="w-full text-sm font-semibold">{s.removeConfirm}</p>
          <Button type="button" variant="pill" disabled={busy} onClick={remove}>
            {s.removeYes}
          </Button>
          <Button type="button" variant="pill" onClick={() => setAsking(false)}>
            {s.cancel}
          </Button>
        </div>
      )}
    </form>
  );
}
