"use client";
/**
 * Sets a new password with the token from an email link: after "forgot password"
 * (#91), or when a grown-up student makes the account their own (#412).
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button, ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { api } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "@/lib/password";

import type { AuthText } from "./types";

export function ResetPasswordForm({
  locale,
  ownAccount = false,
  t,
}: {
  locale: Locale;
  ownAccount?: boolean;
  t: AuthText;
}) {
  const schema = z.object({
    new_password: z
      .string()
      .min(PASSWORD_MIN_LENGTH, t.auth.passwordTooShort)
      .max(PASSWORD_MAX_LENGTH),
  });
  type Values = z.infer<typeof schema>;
  const token = useSearchParams().get("token") ?? "";
  const [done, setDone] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const { register, handleSubmit, formState } = useForm<Values>({ resolver: zodResolver(schema) });

  async function onSubmit(values: Values) {
    setProblem(null);
    const body = { token, new_password: values.new_password };
    const { response, error } = ownAccount
      ? await api.POST("/auth/own-email/confirm", { body })
      : await api.POST("/auth/password-reset/confirm", { body });
    if (response.ok) setDone(true);
    else setProblem((error as Problem) ?? {});
  }

  if (done) {
    return (
      <div className="flex flex-col gap-4">
        <Alert tone="success">{ownAccount ? t.auth.ownDone : t.auth.resetDone}</Alert>
        <ButtonLink href={`/${locale}/login`}>{t.auth.goToLogin}</ButtonLink>
      </div>
    );
  }
  return (
    <form
      method="post"
      onSubmit={handleSubmit(onSubmit)}
      className="flex flex-col gap-4"
      noValidate
    >
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Field
        label={t.auth.newPassword}
        type="password"
        reveal={{ show: t.auth.show, hide: t.auth.hide }}
        autoComplete="new-password"
        dir="ltr"
        hint={t.auth.passwordHint}
        error={formState.errors.new_password?.message}
        {...register("new_password")}
      />
      <Button type="submit" disabled={formState.isSubmitting}>
        {ownAccount ? t.auth.ownSubmit : t.auth.resetSubmit}
      </Button>
    </form>
  );
}
