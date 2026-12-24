"use client";
/**
 * "Tell us what you need" on the pages for organisations (#32, #380). Works
 * without an account; the audience decides the services and the questions. The hidden `website` field is a trap for bots: people never see it,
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
import { AUDIENCES, type AudienceSlug, audienceOf } from "@/config/institutions";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

/** Every service; each audience offers some of them. */
const KINDS = [...new Set(AUDIENCES.flatMap((a) => [...a.services]))];
const COUNT = /^([1-9][0-9]{0,5})?$/;

export function RequestForm({
  audience: slug,
  locale,
  t,
}: {
  audience: AudienceSlug;
  locale: Locale;
  t: Pick<Dictionary, "consulting" | "errors"> & {
    auth: Pick<Dictionary["auth"], "required" | "invalidEmail">;
  };
}) {
  const c = t.consulting;
  const audience = audienceOf(slug)!;
  // Companies have a team; schools and universities have students.
  const teaches = audience.orgType !== "company";
  // The same limits as the API, for instant feedback.
  const schema = z.object({
    kind: z.enum(KINDS),
    name: z.string().trim().min(1, t.auth.required).max(120),
    email: z.string().email(t.auth.invalidEmail),
    // Without the name of the school we would not know whom to answer.
    company: z
      .string()
      .trim()
      .min(teaches ? 1 : 0, t.auth.required)
      .max(120),
    phone: z
      .string()
      .trim()
      .regex(/^(\+?[0-9 ()-]{6,31})?$/, c.phoneInvalid),
    team_size: z.string().regex(/^([1-9][0-9]{0,3})?$/, c.numberInvalid),
    students: z.string().regex(COUNT, c.numberInvalid),
    grades: z.string().trim().max(120),
    message: z.string().trim().min(10, c.messageShort).max(4000),
    website: z.string(),
  });
  type Values = z.infer<typeof schema>;

  const [sent, setSent] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      kind: audience.services[0],
      company: "",
      phone: "",
      team_size: "",
      students: "",
      grades: "",
      website: "",
    },
  });
  const errors = formState.errors;

  async function onSubmit(values: Values) {
    setProblem(null);
    const { response, error } = await api.POST("/leads", {
      body: {
        ...values,
        org_type: audience.orgType,
        team_size: values.team_size ? Number(values.team_size) : null,
        students: values.students ? Number(values.students) : null,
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
        {audience.services.map((k) => (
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
          label={c.orgName[slug]}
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
        {teaches ? (
          <>
            <Field
              label={c.students}
              inputMode="numeric"
              dir="ltr"
              error={errors.students?.message}
              {...register("students")}
            />
            <Field
              label={c.grades}
              maxLength={120}
              error={errors.grades?.message}
              {...register("grades")}
            />
          </>
        ) : (
          <Field
            label={c.teamSize}
            inputMode="numeric"
            dir="ltr"
            error={errors.team_size?.message}
            {...register("team_size")}
          />
        )}
      </div>
      <TextArea
        label={c.message}
        hint={c.hints[slug]}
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
