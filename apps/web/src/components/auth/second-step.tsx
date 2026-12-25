"use client";
/**
 * The second step for someone who is already logged in (#402): the password
 * again, then the same screen as at login (`MfaStep`). It either sets the
 * authenticator up or asks for a code, whichever the account needs.
 */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { replaceWithFullLoad } from "@/lib/full-load";

import { MfaStep } from "./mfa-step";
import type { AuthText } from "./types";

export function SecondStep({ next, t }: { next: string; t: AuthText }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [mfa, setMfa] = useState<{ mode: "verify" | "setup"; token: string } | null>(null);

  // The password proves it's the owner, not somebody at an open computer. It is
  // read from the form, so text typed before the page was ready counts too.
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const password = String(new FormData(event.currentTarget).get("password") ?? "");
    if (!password) return;
    setBusy(true);
    setProblem(null);
    const { data, error } = await withRefresh(() =>
      api.POST("/auth/mfa/start", { body: { password } }),
    );
    if (data) setMfa({ mode: data.mfa, token: data.mfa_token });
    else setProblem((error as Problem) ?? {});
    setBusy(false);
  }

  if (mfa) {
    return (
      <MfaStep
        mode={mfa.mode}
        mfaToken={mfa.token}
        t={t}
        // The session changed: load the page again from the start.
        onDone={() => replaceWithFullLoad(next)}
        onRestart={() => setMfa(null)}
      />
    );
  }

  return (
    <form method="post" onSubmit={submit} className="flex flex-col gap-4" noValidate>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Field
        label={t.auth.password}
        name="password"
        type="password"
        reveal={{ show: t.auth.show, hide: t.auth.hide }}
        autoComplete="current-password"
        dir="ltr"
      />
      <Button type="submit" disabled={busy}>
        {t.auth.mfaVerifySubmit}
      </Button>
    </form>
  );
}
