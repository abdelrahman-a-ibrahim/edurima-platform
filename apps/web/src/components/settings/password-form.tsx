"use client";
/**
 * Change-password form on the settings page (#251). Asks for the current
 * password first, so a session left open on a shared computer can't be used
 * to take over the account. Other devices are signed out; this one stays in.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "@/lib/password";

export function PasswordForm({
  t,
}: {
  t: Pick<Dictionary, "settings" | "errors"> & {
    auth: Pick<Dictionary["auth"], "passwordTooShort" | "required">;
  };
}) {
  // Same length rules as the API; strength checks (breach, email) stay on the server.
  const schema = z.object({
    current_password: z.string().min(1, t.auth.required).max(PASSWORD_MAX_LENGTH),
    new_password: z
      .string()
      .min(PASSWORD_MIN_LENGTH, t.auth.passwordTooShort)
      .max(PASSWORD_MAX_LENGTH),
  });
  type Values = z.infer<typeof schema>;
  const [saved, setSaved] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const { register, handleSubmit, formState, reset } = useForm<Values>({
    resolver: zodResolver(schema),
  });
  const reveal = { show: t.settings.show, hide: t.settings.hide };

  // Send both passwords; on success clear the fields so they don't linger on screen.
  async function onSubmit(values: Values) {
    setSaved(false);
    setProblem(null);
    const { response, error } = await withRefresh(() =>
      api.POST("/auth/password/change", { body: values }),
    );
    if (response.ok) {
      setSaved(true);
      reset();
    } else {
      setProblem((error as Problem) ?? {});
    }
  }

  return (
    <form
      method="post"
      onSubmit={handleSubmit(onSubmit)}
      noValidate
      className="border-stroke bg-surface flex flex-col gap-6 rounded-3xl border-2 p-6"
    >
      <div>
        <h2 className="font-display text-2xl font-extrabold">{t.settings.passwordTitle}</h2>
        <p className="text-ink-muted mt-1 text-sm">{t.settings.passwordBody}</p>
      </div>
      <Field
        label={t.settings.currentPassword}
        type="password"
        reveal={reveal}
        autoComplete="current-password"
        dir="ltr"
        error={formState.errors.current_password?.message}
        {...register("current_password")}
      />
      <Field
        label={t.settings.newPassword}
        type="password"
        reveal={reveal}
        autoComplete="new-password"
        dir="ltr"
        hint={t.settings.passwordHint}
        error={formState.errors.new_password?.message}
        {...register("new_password")}
      />
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {saved && <Alert tone="success">{t.settings.passwordSaved}</Alert>}
      <Button type="submit" disabled={formState.isSubmitting} className="self-start">
        {t.settings.passwordSave}
      </Button>
    </form>
  );
}
