"use client";
/**
 * Login form (#89). On success, goes to the safe `next` page (or the
 * dashboard) and refreshes server components so the header shows the account.
 * A child whose account a guardian made types a username instead of an email (#373).
 * If the email isn't confirmed yet, offers to resend the confirmation email.
 * Accounts with two-step sign-in (#149) continue to the code step instead.
 * At the device limit (#168) it explains why and offers to sign out the least
 * recently used device and continue.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { api } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { safeNext } from "@/lib/format";
import { replaceWithFullLoad } from "@/lib/full-load";

import { MfaStep } from "./mfa-step";
import type { AuthText } from "./types";

export function LoginForm({ locale, t }: { locale: Locale; t: AuthText }) {
  const schema = z.object({
    email: z.string().trim().min(1, t.auth.required),
    password: z.string().min(1, t.auth.required),
  });
  type Values = z.infer<typeof schema>;

  const next = safeNext(useSearchParams().get("next"), locale, `/${locale}/dashboard`);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [resent, setResent] = useState(false);
  const [mfa, setMfa] = useState<{ mode: "verify" | "setup"; token: string } | null>(null);
  const { register, handleSubmit, formState, getValues } = useForm<Values>({
    resolver: zodResolver(schema),
  });

  // Signed in: open the next page with the new session.
  function finish() {
    replaceWithFullLoad(next);
  }

  // Log in; the API sets HttpOnly session cookies, or asks for a second step.
  async function onSubmit(values: Values, signOutOldest = false) {
    setProblem(null);
    const { data, error } = await api.POST("/auth/login", {
      body: { ...values, sign_out_oldest: signOutOldest },
    });
    if (data && "mfa" in data) {
      setMfa({ mode: data.mfa, token: data.mfa_token });
    } else if (data) {
      finish();
    } else {
      setProblem((error as Problem) ?? {});
    }
  }

  // Ask for a new confirmation email (same answer whether or not the account exists).
  async function resend() {
    await api.POST("/auth/verify/resend", { body: { email: getValues("email") } });
    setResent(true);
  }

  // Password accepted, second step needed: the form is replaced by the code step.
  if (mfa) {
    return (
      <MfaStep
        mode={mfa.mode}
        mfaToken={mfa.token}
        t={t}
        onDone={finish}
        onRestart={() => setMfa(null)}
      />
    );
  }

  return (
    <form
      method="post"
      onSubmit={handleSubmit((values) => onSubmit(values))}
      className="flex flex-col gap-4"
      noValidate
    >
      {problem && (
        <Alert tone="error">
          <p>{errorMessage(t, problem)}</p>
          {problem.code === "device_limit" && (
            <button
              type="button"
              onClick={() => onSubmit(getValues(), true)}
              disabled={formState.isSubmitting}
              className="mt-2 font-semibold underline"
            >
              {t.auth.signOutOldest}
            </button>
          )}
          {problem.code === "email_not_verified" && !resent && (
            <button type="button" onClick={resend} className="mt-2 font-semibold underline">
              {t.auth.resendVerification}
            </button>
          )}
        </Alert>
      )}
      {resent && <Alert tone="success">{t.auth.resendDone}</Alert>}
      <Field
        label={t.auth.emailOrUsername}
        autoComplete="username"
        autoCapitalize="none"
        spellCheck={false}
        dir="ltr"
        error={formState.errors.email?.message}
        {...register("email")}
      />
      <Field
        label={t.auth.password}
        type="password"
        reveal={{ show: t.auth.show, hide: t.auth.hide }}
        autoComplete="current-password"
        dir="ltr"
        error={formState.errors.password?.message}
        {...register("password")}
      />
      <Link href={`/${locale}/forgot-password`} className="text-accent text-sm">
        {t.auth.forgotLink}
      </Link>
      <Button type="submit" disabled={formState.isSubmitting}>
        {t.auth.loginSubmit}
      </Button>
      <p className="text-ink-muted text-sm">
        {t.auth.loginNoAccount}{" "}
        <Link href={`/${locale}/signup`} className="text-accent font-semibold">
          {t.auth.signupSubmit}
        </Link>
      </p>
    </form>
  );
}
