"use client";
/**
 * The Edurima NextGen side of a course (#370): who it is for, and its curriculum.
 *
 * Two forms, each with its own save button. A course joins the section when the
 * profile is saved, and leaves it with "Move to the adults' catalog"; both make
 * it a draft, so nothing half finished is on sale. The curriculum is saved as a
 * whole list, in the order on the page.
 */
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatNumber, interpolate } from "@/lib/format";

import { Select } from "./select";
import { TextArea } from "./textarea";

type Young = components["schemas"]["AdminYoungOut"];
type Profile = components["schemas"]["YoungProfileBody"];
type Unit = Required<components["schemas"]["UnitBody"]>;
type Text = Pick<Dictionary, "adminYoung" | "adminCourses" | "errors">;

const AGES = [9, 10, 11, 12, 13, 14, 15, 16, 17];
const EMPTY_UNIT: Unit = { title_en: "", title_ar: "", body_en: "", body_ar: "" };
const EMPTY_PROFILE: Required<Profile> = {
  subject: "programming",
  age_min: 9,
  age_max: 11,
  secondary: false,
  position: 0,
  needs_en: "",
  needs_ar: "",
  project_en: "",
  project_ar: "",
};

/** Rules the API applies, in this page's words. */
const REASONS: Record<string, keyof Dictionary["adminYoung"]> = {
  has_cohorts: "errHasCohorts",
  course_in_series: "errInSeries",
  missing_units: "errMissingUnits",
};

function message(t: Text, problem: Problem): string {
  const key = problem.reason ? REASONS[problem.reason] : undefined;
  return key ? t.adminYoung[key] : errorMessage(t, problem);
}

/** Age group, subject, and what the student needs and builds. */
function ProfileForm({
  courseId,
  profile,
  locale,
  t,
}: {
  courseId: string;
  profile: Young["profile"];
  locale: Locale;
  t: Text;
}) {
  const y = t.adminYoung;
  const router = useRouter();
  const [v, setV] = useState<Required<Profile>>({ ...EMPTY_PROFILE, ...profile });
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const wrongAges = v.age_min > v.age_max;

  function change(next: Partial<Profile>) {
    setV((old) => ({ ...old, ...next }));
    setSaved(false);
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (wrongAges) return;
    setBusy(true);
    setProblem(null);
    const result = await withRefresh(() =>
      api.PUT("/admin/courses/{course_id}/young", {
        params: { path: { course_id: courseId } },
        body: v,
      }),
    );
    setBusy(false);
    if (!result.response.ok) {
      setProblem((result.error as Problem) ?? {});
      return;
    }
    setSaved(true);
    router.refresh();
  }

  // Back to the adults' catalog; the curriculum stays.
  async function leave() {
    setBusy(true);
    setProblem(null);
    const result = await withRefresh(() =>
      api.DELETE("/admin/courses/{course_id}/young", {
        params: { path: { course_id: courseId } },
      }),
    );
    setBusy(false);
    setLeaving(false);
    if (!result.response.ok) {
      setProblem((result.error as Problem) ?? {});
      return;
    }
    setSaved(false);
    router.refresh();
  }

  const ages = AGES.map((age) => (
    <option key={age} value={age}>
      {formatNumber(age, locale)}
    </option>
  ));
  return (
    <form onSubmit={save} className="mt-6 flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <Select
          label={y.subject}
          value={v.subject}
          onChange={(e) => change({ subject: e.target.value as Profile["subject"] })}
        >
          <option value="programming">{y.programming}</option>
          <option value="ai">{y.ai}</option>
        </Select>
        <Select
          label={y.ageMin}
          value={v.age_min}
          onChange={(e) => change({ age_min: Number(e.target.value) })}
        >
          {ages}
        </Select>
        <Select
          label={y.ageMax}
          value={v.age_max}
          onChange={(e) => change({ age_max: Number(e.target.value) })}
        >
          {ages}
        </Select>
      </div>
      {wrongAges && <Alert tone="error">{y.errAges}</Alert>}

      {/* The secondary school track lists it as well, whatever the ages. */}
      <label className="flex items-start gap-3 text-sm">
        <input
          type="checkbox"
          className="accent-accent mt-0.5 size-4"
          checked={v.secondary}
          onChange={(e) => change({ secondary: e.target.checked })}
        />
        <span>
          <span className="font-semibold">{y.secondary}</span>
          <span className="text-ink-muted block">{y.secondaryHint}</span>
        </span>
      </label>

      {/* What parents ask first: needed before, and built by the end. */}
      <div className="grid gap-4 sm:grid-cols-2">
        {(
          [
            ["needs_en", y.needsEn, y.needsHint, "ltr"],
            ["needs_ar", y.needsAr, y.needsHint, "rtl"],
            ["project_en", y.projectEn, y.projectHint, "ltr"],
            ["project_ar", y.projectAr, y.projectHint, "rtl"],
          ] as const
        ).map(([key, label, hint, dir]) => (
          <TextArea
            key={key}
            label={label}
            hint={hint}
            dir={dir}
            rows={2}
            maxLength={500}
            value={v[key]}
            onChange={(e) => change({ [key]: e.target.value })}
          />
        ))}
      </div>
      <div className="sm:max-w-48">
        <Field
          label={y.position}
          hint={y.positionHint}
          type="number"
          min={0}
          max={1000}
          step={1}
          value={v.position}
          onChange={(e) => change({ position: Math.trunc(Number(e.target.value)) || 0 })}
        />
      </div>

      {problem && <Alert tone="error">{message(t, problem)}</Alert>}
      {saved && <Alert tone="success">{t.adminCourses.saved}</Alert>}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={busy || wrongAges}>
          {profile ? y.save : y.join}
        </Button>
        {profile && !leaving && (
          <Button type="button" variant="ghost" onClick={() => setLeaving(true)}>
            {y.leave}
          </Button>
        )}
        {leaving && (
          <>
            <span className="text-sm">{y.leaveConfirm}</span>
            <Button type="button" variant="secondary" disabled={busy} onClick={leave}>
              {y.leaveYes}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setLeaving(false)}>
              {y.cancel}
            </Button>
          </>
        )}
      </div>
    </form>
  );
}

/** The curriculum: add, write, order and remove units. */
function UnitsForm({
  courseId,
  units,
  locale,
  t,
}: {
  courseId: string;
  units: Young["units"];
  locale: Locale;
  t: Text;
}) {
  const y = t.adminYoung;
  const router = useRouter();
  // A key per unit, so what is typed stays with it when the order changes.
  const nextKey = useRef(units.length);
  const [list, setList] = useState(() =>
    units.map((unit, key) => ({ key, unit: { ...EMPTY_UNIT, ...unit } })),
  );
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [saved, setSaved] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  // Both titles are shown to parents, so neither can be missing.
  const missing = list.some(
    ({ unit }) => unit.title_en.trim().length < 2 || unit.title_ar.trim().length < 2,
  );

  // Every edit goes through here, so the unsaved note is always right.
  function change(next: typeof list) {
    setList(next);
    setDirty(true);
    setSaved(false);
    setProblem(null);
  }

  function move(index: number, by: -1 | 1) {
    const next = [...list];
    [next[index], next[index + by]] = [next[index + by]!, next[index]!];
    change(next);
  }

  function write(index: number, key: keyof Unit, value: string) {
    change(list.map((x, i) => (i === index ? { ...x, unit: { ...x.unit, [key]: value } } : x)));
  }

  async function save() {
    setBusy(true);
    setProblem(null);
    const result = await withRefresh(() =>
      api.PUT("/admin/courses/{course_id}/units", {
        params: { path: { course_id: courseId } },
        body: { units: list.map((x) => x.unit) },
      }),
    );
    setBusy(false);
    if (!result.response.ok) {
      setProblem((result.error as Problem) ?? {});
      return;
    }
    setDirty(false);
    setSaved(true);
    router.refresh();
  }

  return (
    <div className="mt-10">
      <h3 className="font-display text-xl font-extrabold">{y.unitsTitle}</h3>
      <p className="text-ink-muted mt-1 max-w-2xl">{y.unitsBody}</p>
      {list.length === 0 && <p className="text-ink-muted mt-4">{y.noUnits}</p>}

      <ol className="mt-4 flex flex-col gap-3">
        {list.map(({ key, unit }, i) => {
          const n = formatNumber(i + 1, locale);
          return (
            <li key={key} className="border-stroke bg-surface rounded-2xl border-2 p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="font-semibold">{interpolate(y.unit, { n })}</p>
                <div className="flex items-center gap-1">
                  <Button
                    type="button"
                    variant="ghost"
                    disabled={i === 0}
                    aria-label={interpolate(y.moveUp, { n })}
                    onClick={() => move(i, -1)}
                  >
                    ↑
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    disabled={i === list.length - 1}
                    aria-label={interpolate(y.moveDown, { n })}
                    onClick={() => move(i, 1)}
                  >
                    ↓
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    className="text-danger"
                    aria-label={interpolate(y.removeLabel, { n })}
                    onClick={() => change(list.filter((x) => x.key !== key))}
                  >
                    {y.remove}
                  </Button>
                </div>
              </div>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <Field
                  label={y.unitTitleEn}
                  dir="ltr"
                  maxLength={160}
                  value={unit.title_en}
                  onChange={(e) => write(i, "title_en", e.target.value)}
                />
                <Field
                  label={y.unitTitleAr}
                  dir="rtl"
                  maxLength={160}
                  value={unit.title_ar}
                  onChange={(e) => write(i, "title_ar", e.target.value)}
                />
                <TextArea
                  label={y.unitBodyEn}
                  dir="ltr"
                  rows={3}
                  maxLength={2000}
                  value={unit.body_en}
                  onChange={(e) => write(i, "body_en", e.target.value)}
                />
                <TextArea
                  label={y.unitBodyAr}
                  dir="rtl"
                  rows={3}
                  maxLength={2000}
                  value={unit.body_ar}
                  onChange={(e) => write(i, "body_ar", e.target.value)}
                />
              </div>
            </li>
          );
        })}
      </ol>

      <div className="mt-4 flex flex-col items-start gap-3">
        <Button
          type="button"
          variant="secondary"
          disabled={list.length >= 60}
          onClick={() => change([...list, { key: nextKey.current++, unit: EMPTY_UNIT }])}
        >
          {y.addUnit}
        </Button>
        {problem && <Alert tone="error">{message(t, problem)}</Alert>}
        {saved && <Alert tone="success">{t.adminCourses.saved}</Alert>}
        {dirty && <p className="text-ink-muted text-sm">{missing ? y.titlesNeeded : y.unsaved}</p>}
        <Button type="button" disabled={busy || !dirty || missing} onClick={save}>
          {y.saveUnits}
        </Button>
      </div>
    </div>
  );
}

export function YoungCourse({
  courseId,
  young,
  locale,
  t,
}: {
  courseId: string;
  young: Young;
  locale: Locale;
  t: Text;
}) {
  const y = t.adminYoung;
  const [open, setOpen] = useState(false);
  const shown = open || young.profile !== null;
  return (
    <section className="border-stroke mt-12 border-t-2 pt-8" aria-labelledby="young-course">
      <h2 id="young-course" className="font-display text-2xl font-extrabold">
        {y.title}
      </h2>
      <p className="text-ink-muted mt-1 max-w-2xl">{young.profile ? y.bodyIn : y.bodyOut}</p>
      {/* Most courses are for adults: keep the form out of their way. */}
      {!shown && (
        <Button type="button" variant="secondary" className="mt-4" onClick={() => setOpen(true)}>
          {y.open}
        </Button>
      )}
      {shown && (
        <>
          <ProfileForm courseId={courseId} profile={young.profile} locale={locale} t={t} />
          <UnitsForm courseId={courseId} units={young.units} locale={locale} t={t} />
        </>
      )}
    </section>
  );
}
