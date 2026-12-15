"use client";
/**
 * Create or edit a cohort (#113): course, web address, names in both
 * languages, start date, time zone, seats and optional price overrides
 * (entered in pounds/dollars, stored in piasters/cents).
 *
 * Names fill in from the course and start date ("Kubernetes, 24 January 2027
 * group") until someone types their own, so groups in one month never look alike.
 *
 * Creating opens the new cohort's page so lectures can be added next.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import type { Problem } from "@/lib/api/errors";
import { formatMoney, groupName, interpolate } from "@/lib/format";

import { adminProblem } from "./problem";
import { Select } from "./select";

type Course = components["schemas"]["AdminCourseOut"];
type Cohort = components["schemas"]["AdminCohortDetailOut"];

/** Time zones offered (the audience is Egypt and the Gulf). */
export const TIME_ZONES = [
  "Africa/Cairo",
  "Asia/Riyadh",
  "Asia/Dubai",
  "Asia/Kuwait",
  "Asia/Qatar",
  "Europe/London",
  "UTC",
];

/** "4500" -> 450000; "" -> null. */
function toMinor(value: string): number | null {
  return value.trim() === "" ? null : Math.round(Number(value) * 100);
}

/** 450000 -> "4500"; null -> "". */
function fromMinor(value: number | null | undefined): string {
  return value == null ? "" : String(value / 100);
}

export function CohortForm({
  locale,
  courses,
  cohort,
  t,
}: {
  locale: Locale;
  courses: Course[];
  /** Present when editing. */
  cohort?: Cohort;
  t: Pick<Dictionary, "adminCohorts" | "errors">;
}) {
  const a = t.adminCohorts;
  const price = z
    .string()
    .trim()
    .refine((v) => v === "" || (Number.isFinite(Number(v)) && Number(v) >= 0), a.required);
  const schema = z.object({
    course_id: z.string().min(1, a.required),
    slug: z
      .string()
      .trim()
      .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, a.slugHint)
      .min(3, a.slugHint),
    name_en: z.string().trim().min(1, a.required).max(160),
    name_ar: z.string().trim().min(1, a.required).max(160),
    starts_on: z.string().min(1, a.required),
    timezone: z.string().min(1),
    seat_limit: z.coerce.number().int().min(1).max(5000),
    price_egp: price,
    price_usd: price,
  });
  type Values = z.input<typeof schema>;

  const router = useRouter();
  const [problem, setProblem] = useState<Problem | null>(null);
  const [saved, setSaved] = useState(false);
  const { register, handleSubmit, formState, setError, setValue, getValues, watch } =
    useForm<Values>({
      resolver: zodResolver(schema),
      defaultValues: {
        course_id: cohort?.course_id ?? courses[0]?.id ?? "",
        slug: cohort?.slug ?? "",
        name_en: cohort?.name_en ?? "",
        name_ar: cohort?.name_ar ?? "",
        starts_on: cohort?.starts_on ?? "",
        timezone: cohort?.timezone ?? "Africa/Cairo",
        seat_limit: cohort?.seat_limit ?? 30,
        price_egp: fromMinor(cohort?.price_egp_minor),
        price_usd: fromMinor(cohort?.price_usd_minor),
      },
    });
  // eslint-disable-next-line react-hooks/incompatible-library -- watch() for the price hint only.
  const course = courses.find((c) => c.id === watch("course_id"));

  // Names as filled in from the course and date; typed names are never overwritten.
  const suggest = (courseId: string, startsOn: string) => {
    const picked = courses.find((c) => c.id === courseId);
    if (!picked || !startsOn) return { en: "", ar: "" };
    return {
      en: groupName(picked.title_en, startsOn, "en"),
      ar: groupName(picked.title_ar, startsOn, "ar"),
    };
  };
  const [suggested, setSuggested] = useState(() =>
    suggest(cohort?.course_id ?? "", cohort?.starts_on ?? ""),
  );
  function refreshNames() {
    const [courseId, startsOn] = getValues(["course_id", "starts_on"]);
    const next = suggest(courseId, startsOn);
    if (!next.en) return;
    for (const lang of ["en", "ar"] as const) {
      const current = getValues(`name_${lang}`).trim();
      if (current === "" || current === suggested[lang]) {
        setValue(`name_${lang}`, next[lang], { shouldValidate: true });
      }
    }
    setSuggested(next);
  }

  // Create (POST) or update (PATCH); show rule violations next to the right field.
  async function onSubmit(raw: Values) {
    setProblem(null);
    setSaved(false);
    const v = schema.parse(raw);
    const body = {
      course_id: v.course_id,
      slug: v.slug,
      name_en: v.name_en,
      name_ar: v.name_ar,
      starts_on: v.starts_on,
      timezone: v.timezone,
      seat_limit: v.seat_limit,
      price_egp_minor: toMinor(v.price_egp),
      price_usd_minor: toMinor(v.price_usd),
    };
    const result = cohort
      ? await withRefresh(() =>
          api.PATCH("/admin/cohorts/{cohort_id}", {
            params: { path: { cohort_id: cohort.id } },
            body,
          }),
        )
      : await withRefresh(() => api.POST("/admin/cohorts", { body }));
    if (result.response.ok && result.data) {
      if (cohort) {
        setSaved(true);
        router.refresh();
      } else {
        router.push(`/${locale}/admin/cohorts/${result.data.id}`);
      }
      return;
    }
    const p = (result.error as Problem) ?? {};
    if (p.reason === "slug_taken") setError("slug", { message: adminProblem(t, p) });
    else if (p.reason === "below_seats_taken")
      setError("seat_limit", { message: adminProblem(t, p) });
    else setProblem(p);
  }

  const priceHint = (minor: number | undefined, currency: string) =>
    interpolate(a.priceHint, { price: minor != null ? formatMoney(minor, currency, locale) : "—" });

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-4" noValidate>
      {problem && <Alert tone="error">{adminProblem(t, problem)}</Alert>}
      {saved && <Alert tone="success">{a.saved}</Alert>}

      <Select label={a.course} {...register("course_id", { onChange: refreshNames })}>
        {courses.map((c) => (
          <option key={c.id} value={c.id}>
            {locale === "ar" ? c.title_ar : c.title_en}
          </option>
        ))}
      </Select>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={a.nameEn}
          hint={a.nameHint}
          dir="ltr"
          error={formState.errors.name_en?.message}
          {...register("name_en")}
        />
        <Field
          label={a.nameAr}
          hint={a.nameHint}
          dir="rtl"
          error={formState.errors.name_ar?.message}
          {...register("name_ar")}
        />
      </div>
      <Field
        label={a.slug}
        hint={a.slugHint}
        dir="ltr"
        autoCapitalize="none"
        error={formState.errors.slug?.message}
        {...register("slug")}
      />
      <div className="grid gap-4 sm:grid-cols-3">
        <Field
          label={a.startsOn}
          hint={a.startsOnHint}
          type="date"
          error={formState.errors.starts_on?.message}
          {...register("starts_on", { onChange: refreshNames })}
        />
        <Select label={a.timezone} dir="ltr" {...register("timezone")}>
          {TIME_ZONES.map((z) => (
            <option key={z} value={z}>
              {z}
            </option>
          ))}
        </Select>
        <Field
          label={a.seatLimit}
          type="number"
          min={1}
          inputMode="numeric"
          error={formState.errors.seat_limit?.message}
          {...register("seat_limit")}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={a.priceEgp}
          type="number"
          min={0}
          step="0.01"
          inputMode="decimal"
          hint={priceHint(course?.price_egp_minor, "EGP")}
          error={formState.errors.price_egp?.message}
          {...register("price_egp")}
        />
        <Field
          label={a.priceUsd}
          type="number"
          min={0}
          step="0.01"
          inputMode="decimal"
          hint={priceHint(course?.price_usd_minor, "USD")}
          error={formState.errors.price_usd?.message}
          {...register("price_usd")}
        />
      </div>
      <Button type="submit" disabled={formState.isSubmitting} className="self-start">
        {cohort ? a.save : a.create}
      </Button>
    </form>
  );
}
