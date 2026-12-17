"use client";
/**
 * Sign-up form (#88): name, email, password, email language.
 * On success it shows "check your email" (the API answers the same whether or
 * not the email already exists, so nothing leaks).
 */
import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { api } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { interpolate } from "@/lib/format";
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "@/lib/password";

import type { AuthText } from "./types";

export function SignupForm({ locale, t }: { locale: Locale; t: AuthText }) {
  // Client-side validation mirrors the API's rules for instant feedback.
  const schema = z.object({
    full_name: z.string().trim().min(1, t.auth.required).max(120),
    email: z.string().email(t.auth.invalidEmail),
    password: z.string().min(PASSWORD_MIN_LENGTH, t.auth.passwordTooShort).max(PASSWORD_MAX_LENGTH),
    locale: z.enum(["ar", "en"]),
  });
  type Values = z.infer<typeof schema>;

  const [doneFor, setDoneFor] = useState<string | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { locale },
  });

  // Submit to the API; show server errors (e.g. weak or breached password).
  async function onSubmit(values: Values) {
    setProblem(null);
    const { response, error } = await api.POST("/auth/signup", { body: values });
    if (response.ok) setDoneFor(values.email);
    else setProblem((error as Problem) ?? {});
  }

  if (doneFor) {
    return (
      <Alert tone="success">
        <p className="font-semibold">{t.auth.signupDoneTitle}</p>
        <p>{interpolate(t.auth.signupDoneBody, { email: doneFor })}</p>
      </Alert>
    );
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4" noValidate>
      {problem && (
        <Alert tone="error">
          {problem.detail && problem.code === "weak_password"
            ? problem.detail
            : errorMessage(t, problem)}
        </Alert>
      )}
      <Field
        label={t.auth.fullName}
        autoComplete="name"
        error={formState.errors.full_name?.message}
        {...register("full_name")}
      />
      <Field
        label={t.auth.email}
        type="email"
        autoComplete="email"
        dir="ltr"
        error={formState.errors.email?.message}
        {...register("email")}
      />
      <Field
        label={t.auth.password}
        type="password"
        autoComplete="new-password"
        dir="ltr"
        hint={t.auth.passwordHint}
        error={formState.errors.password?.message}
        {...register("password")}
      />
      <fieldset className="flex gap-4 text-sm">
        <legend className="mb-1.5 text-sm font-medium">{t.auth.language}</legend>
        <label className="flex items-center gap-2">
          <input type="radio" value="ar" {...register("locale")} /> {t.auth.arabic}
        </label>
        <label className="flex items-center gap-2">
          <input type="radio" value="en" {...register("locale")} /> {t.auth.english}
        </label>
      </fieldset>
      <Button type="submit" disabled={formState.isSubmitting}>
        {t.auth.signupSubmit}
      </Button>
      <p className="text-ink-muted text-sm">
        {t.auth.signupHaveAccount}{" "}
        <Link href={`/${locale}/login`} className="text-accent font-semibold">
          {t.auth.loginSubmit}
        </Link>
      </p>
    </form>
  );
}
