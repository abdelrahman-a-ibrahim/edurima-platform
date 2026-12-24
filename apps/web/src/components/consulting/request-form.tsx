"use client";
/**
 * "Tell us what you need" on the For teams page (#32). Works without an
 * account. The hidden `website` field is a trap for bots: people never see it,
 * and the API drops any request that fills it.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Select } from "@/components/admin/select";
import { TextArea } from "@/components/admin/textarea";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

const KINDS = ["consultation", "infra_review", "team_training"] as const;

export function RequestForm({
  locale,
  t,
}: {
  locale: Locale;
  t: Pick<Dictionary, "consulting" | "errors"> & {
    auth: Pick<Dictionary["auth"], "required" | "invalidEmail">;
  };
}) {
  const c = t.consulting;
  // The same limits as the API, for instant feedback.
  const schema = z.object({
    kind: z.enum(KINDS),
    name: z.string().trim().min(1, t.auth.required).max(120),
    email: z.string().email(t.auth.invalidEmail),
    company: z.string().trim().max(120),
    phone: z
      .string()
      .trim()
      .regex(/^(\+?[0-9 ()-]{6,31})?$/, c.phoneInvalid),
    team_size: z.string().regex(/^([1-9][0-9]{0,3})?$/, c.teamSizeInvalid),
    message: z.string().trim().min(10, c.messageShort).max(4000),
    website: z.string(),
  });
  type Values = z.infer<typeof schema>;

  const [sent, setSent] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { kind: "team_training", company: "", phone: "", team_size: "", website: "" },
  });
  const errors = formState.errors;

  async function onSubmit(values: Values) {
    setProblem(null);
    const { response, error } = await api.POST("/leads", {
      body: {
        ...values,
        team_size: values.team_size ? Number(values.team_size) : null,
        locale,
      },
    });
    if (response.ok) setSent(true);
    else setProblem((error as Problem) ?? {});
  }

  if (sent) {
    return (
      <Alert tone="success">
        <p className="font-semibold">{c.sentTitle}</p>
        <p>{c.sentBody}</p>
      </Alert>
    );
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4" noValidate>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Select label={c.kind} {...register("kind")}>
        {KINDS.map((k) => (
          <option key={k} value={k}>
            {c.kinds[k]}
          </option>
        ))}
      </Select>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={c.name}
          autoComplete="name"
          error={errors.name?.message}
          {...register("name")}
        />
        <Field
          label={c.email}
          type="email"
          autoComplete="email"
          dir="ltr"
          error={errors.email?.message}
          {...register("email")}
        />
        <Field
          label={c.company}
          autoComplete="organization"
          error={errors.company?.message}
          {...register("company")}
        />
        <Field
          label={c.phone}
          type="tel"
          autoComplete="tel"
          dir="ltr"
          error={errors.phone?.message}
          {...register("phone")}
        />
        <Field
          label={c.teamSize}
          inputMode="numeric"
          dir="ltr"
          error={errors.team_size?.message}
          {...register("team_size")}
        />
      </div>
      <TextArea
        label={c.message}
        hint={c.messageHint}
        rows={6}
        maxLength={4000}
        error={errors.message?.message}
        {...register("message")}
      />
      {/* The trap: out of sight, out of the tab order, ignored by screen readers. */}
      <div aria-hidden="true" className="sr-only">
        <label>
          Website
          <input tabIndex={-1} autoComplete="off" {...register("website")} />
        </label>
      </div>
      <Button type="submit" disabled={formState.isSubmitting} className="self-start">
        {c.send}
      </Button>
    </form>
  );
}
