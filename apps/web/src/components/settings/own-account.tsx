"use client";
/**
 * For a student of 18 or more whose account belongs to a guardian or a school
 * (#412): add an own email. The link in that email finishes it.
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

export function OwnAccount({
  t,
}: {
  t: Pick<Dictionary, "errors" | "settings"> & { auth: Pick<Dictionary["auth"], "show" | "hide"> };
}) {
  const { busy, problem, run } = useAction();
  const [sentTo, setSentTo] = useState("");
  const s = t.settings;

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSentTo("");
    // Read from the form, so text typed before the page was ready counts too.
    const form = new FormData(e.currentTarget);
    const email = String(form.get("email")).trim();
    const password = String(form.get("password"));
    if (await run(() => api.POST("/me/handover", { body: { email, password } }))) setSentTo(email);
  }

  return (
    <form
      id="own-account"
      method="post"
      onSubmit={submit}
      className="border-ink bg-surface flex scroll-mt-24 flex-col gap-4 rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky-sm)]"
    >
      <h2 className="font-display text-2xl font-extrabold">{s.ownTitle}</h2>
      <p className="text-ink-muted text-sm">{s.ownBody}</p>
      <Field label={s.ownEmail} name="email" type="email" dir="ltr" autoComplete="email" required />
      <Field
        label={s.ownPassword}
        name="password"
        type="password"
        reveal={{ show: t.auth.show, hide: t.auth.hide }}
        dir="ltr"
        autoComplete="current-password"
        maxLength={PASSWORD_MAX_LENGTH}
        required
      />
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {/* The same words whether or not the address has an account. */}
      {sentTo && <Alert tone="success">{interpolate(s.ownSent, { email: sentTo })}</Alert>}
      <Button type="submit" disabled={busy} className="self-start">
        {s.ownSubmit}
      </Button>
    </form>
  );
}
