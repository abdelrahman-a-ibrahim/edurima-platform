"use client";
/**
 * The courses of a series (#324): add, order, name the levels, remove.
 *
 * Changes stay on the page until "Save courses" sends the full list at once.
 * Below the list, the single prices are added up next to the series price.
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
import { formatMoney, interpolate } from "@/lib/format";

import { Select } from "./select";
import { seriesProblem } from "./series-problem";

type Series = components["schemas"]["AdminSeriesOut"];
type Place = components["schemas"]["AdminSeriesCourseOut"];
type Text = Pick<Dictionary, "adminSeries" | "adminCourses" | "errors">;

const KINDS = { live: "kindLive", workshop: "kindWorkshop", recorded: "kindRecorded" } as const;
const STATUSES = {
  draft: "statusDraft",
  published: "statusPublished",
  archived: "statusArchived",
} as const;

export function SeriesCourses({
  series,
  free,
  locale,
  t,
}: {
  series: Series;
  /** Courses that are in no other series, without level names. */
  free: Place[];
  locale: Locale;
  t: Text;
}) {
  const s = t.adminSeries;
  const c = t.adminCourses;
  const router = useRouter();
  const [places, setPlaces] = useState(series.courses);
  const [picked, setPicked] = useState("");
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [saved, setSaved] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  const title = (p: Place) => (locale === "ar" ? p.title_ar : p.title_en);
  const kind = (p: Place) => c[KINDS[p.kind as keyof typeof KINDS] ?? "kindLive"];
  const choices = free.filter((f) => !places.some((p) => p.course_id === f.course_id));

  // Every edit goes through here, so the unsaved note is always right.
  function change(next: Place[]) {
    setPlaces(next);
    setDirty(true);
    setSaved(false);
    setProblem(null);
  }

  function move(index: number, by: -1 | 1) {
    const next = [...places];
    [next[index], next[index + by]] = [next[index + by]!, next[index]!];
    change(next);
  }

  function rename(index: number, key: "level_en" | "level_ar", value: string) {
    change(places.map((p, i) => (i === index ? { ...p, [key]: value } : p)));
  }

  function add() {
    const course = choices.find((f) => f.course_id === picked);
    if (!course) return;
    change([...places, course]);
    setPicked("");
  }

  async function save() {
    setBusy(true);
    setProblem(null);
    const result = await withRefresh(() =>
      api.PUT("/admin/series/{series_id}/courses", {
        params: { path: { series_id: series.id } },
        body: {
          courses: places.map(({ course_id, level_en, level_ar }) => ({
            course_id,
            level_en,
            level_ar,
          })),
        },
      }),
    );
    setBusy(false);
    if (!result.response.ok || !result.data) {
      setProblem((result.error as Problem) ?? {});
      return;
    }
    setPlaces(result.data.courses);
    setDirty(false);
    setSaved(true);
    router.refresh();
  }

  // Both currencies: the price of the single courses, the series, and the difference.
  const sums = (
    [
      ["EGP", "price_egp_minor"],
      ["USD", "price_usd_minor"],
    ] as const
  ).map(([currency, key]) => {
    const separate = places.reduce((sum, p) => sum + p[key], 0);
    return { currency, separate, together: series[key], saving: separate - series[key] };
  });

  return (
    <section className="mt-12" aria-labelledby="series-courses">
      <h2 id="series-courses" className="font-display text-2xl font-extrabold">
        {s.coursesTitle}
      </h2>
      <p className="text-ink-muted mt-1 max-w-2xl">{s.coursesBody}</p>

      {/* The list, in order. */}
      {places.length === 0 && <p className="text-ink-muted mt-6">{s.noCourses}</p>}
      <ol className="mt-6 flex flex-col gap-3">
        {places.map((p, i) => (
          <li key={p.course_id} className="border-stroke bg-surface rounded-2xl border-2 p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-semibold">{title(p)}</p>
                <p className="text-ink-muted text-sm">
                  {kind(p)} · {formatMoney(p.price_egp_minor, "EGP", locale)} ·{" "}
                  {c[STATUSES[p.status as keyof typeof STATUSES] ?? "statusDraft"]}
                </p>
              </div>
              <div className="flex items-center gap-1">
                <Button
                  type="button"
                  variant="ghost"
                  disabled={i === 0}
                  aria-label={interpolate(s.moveUp, { title: title(p) })}
                  onClick={() => move(i, -1)}
                >
                  ↑
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  disabled={i === places.length - 1}
                  aria-label={interpolate(s.moveDown, { title: title(p) })}
                  onClick={() => move(i, 1)}
                >
                  ↓
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  className="text-danger"
                  aria-label={interpolate(s.removeLabel, { title: title(p) })}
                  onClick={() => change(places.filter((x) => x.course_id !== p.course_id))}
                >
                  {s.remove}
                </Button>
              </div>
            </div>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <Field
                label={s.levelEn}
                dir="ltr"
                maxLength={80}
                value={p.level_en}
                onChange={(e) => rename(i, "level_en", e.target.value)}
              />
              <Field
                label={s.levelAr}
                dir="rtl"
                maxLength={80}
                value={p.level_ar}
                onChange={(e) => rename(i, "level_ar", e.target.value)}
              />
            </div>
          </li>
        ))}
      </ol>

      {/* Add a course that is in no series yet. */}
      {choices.length > 0 ? (
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <div className="min-w-0 flex-1 sm:max-w-md">
            <Select
              label={s.add}
              className="w-full"
              value={picked}
              onChange={(e) => setPicked(e.target.value)}
            >
              <option value="">{s.choose}</option>
              {choices.map((f) => (
                <option key={f.course_id} value={f.course_id}>
                  {`${title(f)} (${kind(f)})`}
                </option>
              ))}
            </Select>
          </div>
          <Button type="button" variant="secondary" disabled={!picked} onClick={add}>
            {s.addButton}
          </Button>
        </div>
      ) : (
        <p className="text-ink-muted mt-4 text-sm">{s.noneLeft}</p>
      )}

      {/* What the student pays: one by one, or together. */}
      {places.length > 0 && (
        <div className="border-stroke bg-surface-2 mt-6 rounded-2xl border-2 p-4">
          <dl className="grid gap-4 sm:grid-cols-2">
            {sums.map((x) => (
              <div key={x.currency} className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
                <dt>{s.separate}</dt>
                <dd>{formatMoney(x.separate, x.currency, locale)}</dd>
                <dt>{s.together}</dt>
                <dd className="font-semibold">{formatMoney(x.together, x.currency, locale)}</dd>
                {x.saving > 0 ? (
                  <>
                    <dt className="text-success">{s.saving}</dt>
                    <dd className="text-success font-semibold">
                      {formatMoney(x.saving, x.currency, locale)}
                    </dd>
                  </>
                ) : (
                  <dt className="text-danger col-span-2">{s.noSaving}</dt>
                )}
              </div>
            ))}
          </dl>
          <p className="text-ink-muted mt-3 text-xs">{s.priceNote}</p>
        </div>
      )}

      <div className="mt-6 flex flex-col items-start gap-3">
        {problem && <Alert tone="error">{seriesProblem(t, problem)}</Alert>}
        {saved && <Alert tone="success">{c.saved}</Alert>}
        {dirty && <p className="text-ink-muted text-sm">{s.unsaved}</p>}
        <Button type="button" disabled={busy || !dirty} onClick={save}>
          {s.saveCourses}
        </Button>
      </div>
    </section>
  );
}
