"use client";
/**
 * Create or edit a course (#213): address, type, teaching language, titles,
 * summaries and descriptions in both languages, prices and status.
 *
 * Prices are typed in pounds/dollars and sent in piasters/cents. Publishing
 * needs both summaries (the API checks it too). Creating opens the course's
 * page.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import { isAvailable } from "@/config/features";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { errorMessage, type Problem } from "@/lib/api/errors";

import { Select } from "./select";
import { TextArea } from "./textarea";

type Course = components["schemas"]["AdminCourseDetailOut"];
type Text = Pick<Dictionary, "adminCourses" | "errors">;

/** API rule reasons -> messages. */
const REASONS: Record<string, keyof Dictionary["adminCourses"]> = {
  slug_taken: "errSlugTaken",
  missing_summary: "errMissingSummary",
  has_cohorts: "errHasCohorts",
  missing_units: "errMissingUnits",
};

/** 150000 -> "1500"; minor units to a form value. */
const fromMinor = (v: number | undefined) => (v == null ? "" : String(v / 100));

export function CourseForm({ locale, course, t }: { locale: Locale; course?: Course; t: Text }) {
  const c = t.adminCourses;
  const router = useRouter();
  const [v, setV] = useState({
    slug: course?.slug ?? "",
    kind: course?.kind ?? "live",
    teaching_language: course?.teaching_language ?? "ar",
    title_en: course?.title_en ?? "",
    title_ar: course?.title_ar ?? "",
    summary_en: course?.summary_en ?? "",
    summary_ar: course?.summary_ar ?? "",
    description_en: course?.description_en ?? "",
    description_ar: course?.description_ar ?? "",
    price_egp: fromMinor(course?.price_egp_minor),
    price_usd: fromMinor(course?.price_usd_minor),
    status: course?.status ?? "draft",
  });
  const [appOnly, setAppOnly] = useState(course?.app_only ?? false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [saved, setSaved] = useState(false);
  const set =
    (key: keyof typeof v) =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
      setV((old) => ({ ...old, [key]: e.target.value }));
  const slugOk = /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(v.slug) && v.slug.length >= 3;
  const missing = !slugOk || !v.title_en.trim() || v.price_egp === "" || v.price_usd === "";

  // Create (POST) or save (PATCH).
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (missing) return;
    setBusy(true);
    setProblem(null);
    setSaved(false);
    const body = {
      slug: v.slug,
      kind: v.kind as "live" | "workshop" | "recorded",
      teaching_language: v.teaching_language as "ar" | "en" | "mixed",
      title_en: v.title_en.trim(),
      // Technical titles stay in English unless an Arabic one is given.
      title_ar: v.title_ar.trim() || v.title_en.trim(),
      summary_en: v.summary_en.trim(),
      summary_ar: v.summary_ar.trim(),
      description_en: v.description_en.trim(),
      description_ar: v.description_ar.trim(),
      price_egp_minor: Math.round(Number(v.price_egp) * 100),
      price_usd_minor: Math.round(Number(v.price_usd) * 100),
      status: v.status as "draft" | "published" | "archived",
      app_only: appOnly,
    };
    const result = course
      ? await withRefresh(() =>
          api.PATCH("/admin/courses/{course_id}", {
            params: { path: { course_id: course.id } },
            body,
          }),
        )
      : await withRefresh(() => api.POST("/admin/courses", { body }));
    setBusy(false);
    if (result.response.ok && result.data) {
      if (course) {
        setSaved(true);
        router.refresh();
      } else {
        router.push(`/${locale}/admin/courses/${result.data.id}`);
      }
      return;
    }
    setProblem((result.error as Problem) ?? {});
  }

  const reason = problem?.reason ? REASONS[problem.reason] : undefined;
  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={c.titleEn} dir="ltr" value={v.title_en} onChange={set("title_en")} />
        <Field
          label={c.titleAr}
          hint={c.titleArHint}
          placeholder={v.title_en}
          dir="auto"
          value={v.title_ar}
          onChange={set("title_ar")}
        />
      </div>
      <Field
        label={c.slug}
        hint={c.slugHint}
        dir="ltr"
        autoCapitalize="none"
        value={v.slug}
        onChange={set("slug")}
        error={v.slug && !slugOk ? c.slugHint : undefined}
      />
      <div className="grid gap-4 sm:grid-cols-3">
        <Select label={c.kind} value={v.kind} onChange={set("kind")}>
          <option value="live">{c.kindLive}</option>
          <option value="workshop">{c.kindWorkshop}</option>
          <option value="recorded">{c.kindRecorded}</option>
        </Select>
        <Select label={c.language} value={v.teaching_language} onChange={set("teaching_language")}>
          <option value="ar">{c.langAr}</option>
          <option value="en">{c.langEn}</option>
          <option value="mixed">{c.langMixed}</option>
        </Select>
        <Select label={c.status} value={v.status} onChange={set("status")}>
          <option value="draft">{c.statusDraft}</option>
          <option value="published">{c.statusPublished}</option>
          <option value="archived">{c.statusArchived}</option>
        </Select>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextArea
          label={c.summaryEn}
          hint={c.summaryHint}
          dir="ltr"
          rows={2}
          maxLength={300}
          value={v.summary_en}
          onChange={set("summary_en")}
        />
        <TextArea
          label={c.summaryAr}
          hint={c.summaryHint}
          dir="rtl"
          rows={2}
          maxLength={300}
          value={v.summary_ar}
          onChange={set("summary_ar")}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextArea
          label={c.descriptionEn}
          hint={c.descriptionHint}
          dir="ltr"
          rows={8}
          maxLength={20000}
          value={v.description_en}
          onChange={set("description_en")}
        />
        <TextArea
          label={c.descriptionAr}
          hint={c.descriptionHint}
          dir="rtl"
          rows={8}
          maxLength={20000}
          value={v.description_ar}
          onChange={set("description_ar")}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={c.priceEgp}
          type="number"
          min={0}
          step="0.01"
          inputMode="decimal"
          value={v.price_egp}
          onChange={set("price_egp")}
        />
        <Field
          label={c.priceUsd}
          type="number"
          min={0}
          step="0.01"
          inputMode="decimal"
          value={v.price_usd}
          onChange={set("price_usd")}
        />
      </div>
      {/* Only once there is an app to watch in (#170). */}
      {isAvailable("apps") && (
        <label className="flex items-start gap-3 text-sm">
          <input
            type="checkbox"
            className="accent-accent mt-0.5 size-4"
            checked={appOnly}
            onChange={(e) => setAppOnly(e.target.checked)}
          />
          <span>
            <span className="font-semibold">{c.appOnly}</span>
            <span className="text-ink-muted block">{c.appOnlyHint}</span>
          </span>
        </label>
      )}
      {/* Messages sit by the button: the form is long and the top may be off screen. */}
      {problem && <Alert tone="error">{reason ? c[reason] : errorMessage(t, problem)}</Alert>}
      {saved && <Alert tone="success">{c.saved}</Alert>}
      <Button type="submit" disabled={busy || missing} className="self-start">
        {course ? c.save : c.create}
      </Button>
    </form>
  );
}
