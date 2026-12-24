"use client";
/**
 * Second login step (#149): after a correct password, admins, instructors and
 * anyone who turned it on enter a code from their authenticator app.
 *
 * - "verify": one field for the 6-digit code or a recovery code.
 * - "setup": first time for a privileged account. Shows the QR code and the
 *   manual key, asks for the first code, then shows the recovery codes once.
 *
 * The `mfaToken` lives only in this component's memory (10 minutes); session
 * cookies are set by the API only after the code is accepted.
 */
import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

import type { AuthText } from "./types";

type Setup = { secret: string; otpauth_uri: string; qr_svg: string };

export function MfaStep({
  mode,
  mfaToken,
  t,
  onDone,
  onRestart,
}: {
  mode: "verify" | "setup";
  mfaToken: string;
  t: AuthText;
  onDone: () => void;
  onRestart: () => void;
}) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [setup, setSetup] = useState<Setup | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);

  // Setup mode: fetch a fresh secret and QR code once per token. Every call
  // replaces the stored secret, so a second call (React runs effects twice in
  // development) would make the shown QR code stale: the ref stops that.
  const requested = useRef<string | null>(null);
  useEffect(() => {
    if (mode !== "setup" || requested.current === mfaToken) return;
    requested.current = mfaToken;
    api.POST("/auth/mfa/setup", { body: { mfa_token: mfaToken } }).then(({ data, error }) => {
      if (data) setSetup(data);
      else setProblem((error as Problem) ?? {});
    });
  }, [mode, mfaToken]);

  // Send the code: "enable" turns MFA on (setup), "verify" finishes a normal login.
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!code.trim()) return;
    setBusy(true);
    setProblem(null);
    const body = { mfa_token: mfaToken, code: code.trim() };
    if (mode === "setup") {
      const { data, error } = await api.POST("/auth/mfa/enable", { body });
      if (data) setRecoveryCodes(data.recovery_codes);
      else setProblem((error as Problem) ?? {});
    } else {
      const { response, error } = await api.POST("/auth/mfa/verify", { body });
      if (response.ok) onDone();
      else setProblem((error as Problem) ?? {});
    }
    setBusy(false);
  }

  // Setup finished: show the recovery codes once, then continue.
  if (recoveryCodes) {
    return (
      <div className="flex flex-col gap-4">
        <h2 className="text-lg font-bold">{t.auth.mfaCodesTitle}</h2>
        <p className="text-ink-muted text-sm">{t.auth.mfaCodesBody}</p>
        <ul
          dir="ltr"
          className="border-stroke grid grid-cols-1 gap-2 rounded-xl border-2 p-4 text-center font-mono text-sm sm:grid-cols-2"
        >
          {recoveryCodes.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
        <Button
          type="button"
          variant="secondary"
          onClick={() => navigator.clipboard?.writeText(recoveryCodes.join("\n"))}
        >
          {t.auth.mfaCopyCodes}
        </Button>
        <Button type="button" onClick={onDone}>
          {t.auth.mfaCodesSaved}
        </Button>
      </div>
    );
  }

  // The token expired: the only way forward is the password again.
  const expired = problem?.code === "mfa_expired";

  return (
    <form method="post" onSubmit={submit} className="flex flex-col gap-4" noValidate>
      <h2 className="text-lg font-bold">
        {mode === "setup" ? t.auth.mfaSetupTitle : t.auth.mfaVerifyTitle}
      </h2>
      {problem && (
        <Alert tone="error">
          <p>{errorMessage(t, problem)}</p>
          {expired && (
            <button type="button" onClick={onRestart} className="mt-2 font-semibold underline">
              {t.auth.mfaStartAgain}
            </button>
          )}
        </Alert>
      )}
      {mode === "setup" && (
        <>
          <p className="text-ink-muted text-sm">{t.auth.mfaSetupBody}</p>
          {setup && (
            <div className="flex flex-col items-center gap-3">
              {/* SVG data URI from the API; CSP allows data: images. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={setup.qr_svg}
                alt={t.auth.mfaQrAlt}
                width={200}
                height={200}
                className="rounded-xl bg-white p-1"
              />
              <p className="text-ink-muted text-xs">{t.auth.mfaManualKey}</p>
              <code dir="ltr" className="font-mono text-sm break-all select-all">
                {setup.secret}
              </code>
            </div>
          )}
        </>
      )}
      {mode === "verify" && <p className="text-ink-muted text-sm">{t.auth.mfaVerifyBody}</p>}
      <Field
        label={t.auth.mfaCode}
        hint={mode === "verify" ? t.auth.mfaCodeHint : undefined}
        inputMode={mode === "setup" ? "numeric" : "text"}
        autoComplete="one-time-code"
        autoFocus
        dir="ltr"
        value={code}
        onChange={(e) => setCode(e.target.value)}
        disabled={expired}
      />
      <Button type="submit" disabled={busy || expired || (mode === "setup" && !setup)}>
        {mode === "setup" ? t.auth.mfaEnableSubmit : t.auth.mfaVerifySubmit}
      </Button>
    </form>
  );
}
