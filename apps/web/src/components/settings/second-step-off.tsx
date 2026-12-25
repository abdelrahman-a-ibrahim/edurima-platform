"use client";
/**
 * Turns two-step sign-in off (#402): the password and a code, so neither a
 * stolen password nor an open session is enough. Every session ends with it.
 */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { replaceWithFullLoad } from "@/lib/full-load";

export function SecondStepOff({
  locale,
  t,
}: {
  locale: string;
  t: Pick<Dictionary, "settings" | "errors"> & {
    auth: Pick<Dictionary["auth"], "mfaCode" | "mfaCodeHint">;
  };
}) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  // Read from the form, so text typed before the page was ready counts too.
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const password = String(form.get("password") ?? "");
    const code = String(form.get("code") ?? "").trim();
    if (!password || !code) return;
    setBusy(true);
    setProblem(null);
    const { response, error } = await withRefresh(() =>
      api.POST("/auth/mfa/disable", { body: { password, code } }),
    );
    // Logged out everywhere: back to the login page.
    if (response.ok) return replaceWithFullLoad(`/${locale}/login`);
    setProblem((error as Problem) ?? {});
    setBusy(false);
  }

  return (
    <details>
      <summary className="cursor-pointer text-sm font-semibold">
        {t.settings.secondStepTurnOff}
      </summary>
      <form method="post" onSubmit={submit} className="mt-4 flex flex-col gap-4" noValidate>
        <p className="text-ink-muted text-sm">{t.settings.secondStepOffBody}</p>
        {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
        <Field
          label={t.settings.currentPassword}
          name="password"
          type="password"
          reveal={{ show: t.settings.show, hide: t.settings.hide }}
          autoComplete="current-password"
          dir="ltr"
        />
        <Field
          label={t.auth.mfaCode}
          name="code"
          hint={t.auth.mfaCodeHint}
          autoComplete="one-time-code"
          dir="ltr"
        />
        <Button type="submit" variant="secondary" disabled={busy}>
          {t.settings.secondStepTurnOff}
        </Button>
      </form>
    </details>
  );
}
