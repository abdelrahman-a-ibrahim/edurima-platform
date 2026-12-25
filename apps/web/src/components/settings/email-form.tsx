"use client";
/**
 * Change the email of the account (#435): the new address and the password again.
 * Nothing changes until the link in the new mailbox is opened.
 */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { interpolate } from "@/lib/format";
import { PASSWORD_MAX_LENGTH } from "@/lib/password";

export function EmailForm({ t }: { t: Pick<Dictionary, "errors" | "settings"> }) {
  const { busy, problem, run } = useAction();
  const [sentTo, setSentTo] = useState("");
  const s = t.settings;

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSentTo("");
    // Read from the form, so text typed before the page was ready counts too.
    const form = e.currentTarget;
    const data = new FormData(form);
    const email = String(data.get("email")).trim();
    const password = String(data.get("password"));
    if (!(await run(() => api.POST("/auth/email/change", { body: { email, password } })))) return;
    form.reset();
    setSentTo(email);
  }

  return (
    <form
      id="email"
      method="post"
      onSubmit={submit}
      className="border-stroke bg-surface flex scroll-mt-24 flex-col gap-4 rounded-3xl border-2 p-6"
    >
      <h2 className="font-display text-2xl font-extrabold">{s.emailTitle}</h2>
      <p className="text-ink-muted text-sm">{s.emailBody}</p>
      <Field label={s.newEmail} name="email" type="email" dir="ltr" autoComplete="email" required />
      <Field
        label={s.emailPassword}
        name="password"
        type="password"
        reveal={{ show: s.show, hide: s.hide }}
        dir="ltr"
        autoComplete="current-password"
        maxLength={PASSWORD_MAX_LENGTH}
        required
      />
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {/* The same words whether or not the address has an account. */}
      {sentTo && <Alert tone="success">{interpolate(s.emailSent, { email: sentTo })}</Alert>}
      <Button type="submit" disabled={busy} className="self-start">
        {s.emailSubmit}
      </Button>
    </form>
  );
}
