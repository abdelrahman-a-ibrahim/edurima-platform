"use client";
/**
 * Create or edit a series of courses (#324): address, texts in both languages,
 * the price of the full series and its status.
 *
 * A new series is a draft without courses, so the status appears only when
 * editing. Creating opens the series' page, where the courses are chosen.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import type { Problem } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";

import { Select } from "./select";
import { seriesProblem } from "./series-problem";
import { TextArea } from "./textarea";

type Series = components["schemas"]["AdminSeriesOut"];
type Text = Pick<Dictionary, "adminSeries" | "adminCourses" | "errors">;

/** 150000 -> "1500"; minor units to a form value. */
const fromMinor = (v: number | undefined) => (v == null ? "" : String(v / 100));

export function SeriesForm({ locale, series, t }: { locale: Locale; series?: Series; t: Text }) {
  const s = t.adminSeries;
  // Field labels are the same as on the course form.
  const c = t.adminCourses;
  const router = useRouter();
  const [v, setV] = useState({
    slug: series?.slug ?? "",
    title_en: series?.title_en ?? "",
    title_ar: series?.title_ar ?? "",
    summary_en: series?.summary_en ?? "",
    summary_ar: series?.summary_ar ?? "",
    description_en: series?.description_en ?? "",
    description_ar: series?.description_ar ?? "",
    price_egp: fromMinor(series?.price_egp_minor),
    price_usd: fromMinor(series?.price_usd_minor),
    status: series?.status ?? "draft",
  });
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
      title_en: v.title_en.trim(),
      // Technical titles stay in English unless an Arabic one is given.
      title_ar: v.title_ar.trim() || v.title_en.trim(),
      summary_en: v.summary_en.trim(),
      summary_ar: v.summary_ar.trim(),
      description_en: v.description_en.trim(),
      description_ar: v.description_ar.trim(),
      price_egp_minor: Math.round(Number(v.price_egp) * 100),
      price_usd_minor: Math.round(Number(v.price_usd) * 100),
    };
    const result = series
      ? await withRefresh(() =>
          api.PATCH("/admin/series/{series_id}", {
            params: { path: { series_id: series.id } },
            body: { ...body, status: v.status as "draft" | "published" | "archived" },
          }),
        )
      : await withRefresh(() => api.POST("/admin/series", { body }));
    setBusy(false);
    if (result.response.ok && result.data) {
      if (series) {
        setSaved(true);
        router.refresh();
      } else {
        router.push(`/${locale}/admin/series/${result.data.id}`);
      }
      return;
    }
    setProblem((result.error as Problem) ?? {});
  }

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
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={c.slug}
          hint={s.slugHint}
          dir="ltr"
          autoCapitalize="none"
          value={v.slug}
          onChange={set("slug")}
          error={v.slug && !slugOk ? s.slugHint : undefined}
        />
        {series && (
          <Select label={c.status} value={v.status} onChange={set("status")}>
            <option value="draft">{c.statusDraft}</option>
            <option value="published">{c.statusPublished}</option>
            <option value="archived">{c.statusArchived}</option>
          </Select>
        )}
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
          rows={6}
          maxLength={20000}
          value={v.description_en}
          onChange={set("description_en")}
        />
        <TextArea
          label={c.descriptionAr}
          hint={c.descriptionHint}
          dir="rtl"
          rows={6}
          maxLength={20000}
          value={v.description_ar}
          onChange={set("description_ar")}
        />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={s.priceEgp}
          type="number"
          min={0}
          step="0.01"
          inputMode="decimal"
          value={v.price_egp}
          onChange={set("price_egp")}
        />
        <Field
          label={s.priceUsd}
          type="number"
          min={0}
          step="0.01"
          inputMode="decimal"
          value={v.price_usd}
          onChange={set("price_usd")}
        />
      </div>
      {/* Messages sit by the button: the form is long and the top may be off screen. */}
      {problem && <Alert tone="error">{seriesProblem(t, problem)}</Alert>}
      {saved && <Alert tone="success">{c.saved}</Alert>}
      {!series && <p className="text-ink-muted text-sm">{s.createHint}</p>}
      <Button type="submit" disabled={busy || missing} className="self-start">
        {series ? c.save : s.create}
      </Button>
    </form>
  );
}
