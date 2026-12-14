"use client";
/** Forgot-password form (#91): always shows the same confirmation (no account enumeration). */
import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

import type { AuthText } from "./types";

export function ForgotPasswordForm({ t }: { t: AuthText }) {
  const schema = z.object({ email: z.string().email(t.auth.invalidEmail) });
  type Values = z.infer<typeof schema>;
  const [sent, setSent] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const { register, handleSubmit, formState } = useForm<Values>({ resolver: zodResolver(schema) });

  async function onSubmit(values: Values) {
    const { response, error } = await api.POST("/auth/password-reset", { body: values });
    if (response.ok) setSent(true);
    else setProblem((error as Problem) ?? {});
  }

  if (sent) return <Alert tone="success">{t.auth.forgotDone}</Alert>;
  return (
    <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4" noValidate>
      <p className="text-ink-muted text-sm">{t.auth.forgotBody}</p>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Field
        label={t.auth.email}
        type="email"
        autoComplete="email"
        dir="ltr"
        error={formState.errors.email?.message}
        {...register("email")}
      />
      <Button type="submit" disabled={formState.isSubmitting}>
        {t.auth.forgotSubmit}
      </Button>
    </form>
  );
}
