"use client";
/**
 * A cohort's lectures (#113): list, add, edit, cancel and delete, plus each
 * past lecture's recording (#163) and attendance link (#176).
 *
 * Times are entered and shown in the cohort's own time zone and sent to the
 * API in UTC (`zonedToUtcIso`). The API renumbers lectures by start time and
 * refuses changes to lectures that already started. Deleting is offered only
 * while nobody has booked (afterwards: cancel).
 */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { LectureFiles } from "@/components/teaching/lecture-files";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import type { Problem } from "@/lib/api/errors";
import { formatDateTime, formatNumber, interpolate, utcToZoned, zonedToUtcIso } from "@/lib/format";

import { adminProblem } from "./problem";
import { RecordingUpload } from "./recording-upload";

type Lecture = components["schemas"]["AdminSessionOut"];
type Text = Pick<Dictionary, "adminCohorts" | "adminFiles" | "errors">;

/** Add or edit form for one lecture. */
function LectureForm({
  lecture,
  timeZone,
  onSave,
  onClose,
  t,
}: {
  lecture?: Lecture;
  timeZone: string;
  onSave: (body: {
    title_en: string;
    title_ar: string;
    starts_at: string;
    duration_minutes: number;
  }) => Promise<void>;
  onClose?: () => void;
  t: Text;
}) {
  const a = t.adminCohorts;
  const start = lecture ? utcToZoned(lecture.starts_at, timeZone) : { date: "", time: "20:00" };
  const [values, setValues] = useState({
    title_en: lecture?.title_en ?? "",
    title_ar: lecture?.title_ar ?? "",
    date: start.date,
    time: start.time,
    duration: String(lecture?.duration_minutes ?? 120),
  });
  const [busy, setBusy] = useState(false);
  const set = (key: keyof typeof values) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setValues((v) => ({ ...v, [key]: e.target.value }));
  const missing = !values.title_en.trim() || !values.date || !values.time;

  // Convert the wall-clock time in the cohort's zone to UTC and save.
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (missing) return;
    setBusy(true);
    await onSave({
      title_en: values.title_en.trim(),
      // Technical titles stay in English unless an Arabic one is given.
      title_ar: values.title_ar.trim() || values.title_en.trim(),
      starts_at: zonedToUtcIso(values.date, values.time, timeZone),
      duration_minutes: Number(values.duration) || 120,
    });
    setBusy(false);
  }

  return (
    <form
      onSubmit={submit}
      className="border-stroke bg-page flex flex-col gap-3 rounded-2xl border-2 p-4"
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          label={a.lectureTitleEn}
          dir="ltr"
          value={values.title_en}
          onChange={set("title_en")}
        />
        <Field
          label={a.lectureTitleAr}
          dir="rtl"
          hint={a.titleArHint}
          placeholder={values.title_en}
          value={values.title_ar}
          onChange={set("title_ar")}
        />
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label={a.date} type="date" value={values.date} onChange={set("date")} />
        <Field label={a.time} type="time" value={values.time} onChange={set("time")} />
        <Field
          label={a.duration}
          type="number"
          min={15}
          max={600}
          step={15}
          value={values.duration}
          onChange={set("duration")}
        />
      </div>
      <p className="text-ink-muted text-xs">{interpolate(a.timesIn, { tz: timeZone })}</p>
      <div className="flex gap-2">
        <Button type="submit" disabled={busy || missing}>
          {lecture ? a.save : a.addLecture}
        </Button>
        {onClose && (
          <Button type="button" variant="ghost" onClick={onClose}>
            {a.close}
          </Button>
        )}
      </div>
    </form>
  );
}

export function Lectures({
  locale,
  cohortId,
  timeZone,
  lectures,
  canDelete,
  closed,
  notifies,
  t,
}: {
  locale: Locale;
  cohortId: string;
  timeZone: string;
  lectures: Lecture[];
  /** True while nobody has booked (deleting is safe). */
  canDelete: boolean;
  /** Completed or cancelled cohorts take no new lectures. */
  closed: boolean;
  /** Published groups: people get an email about schedule changes (#423). */
  notifies: boolean;
  t: Text;
}) {
  const router = useRouter();
  const a = t.adminCohorts;
  const [editing, setEditing] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState<string | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const ar = locale === "ar";
  // Read once per render; lectures that started show the recording controls.
  const [now] = useState(() => Date.now());

  // Run an API change, then refresh; keep any error on screen.
  async function run(call: () => Promise<{ response: Response; error?: unknown }>) {
    setProblem(null);
    const { response, error } = await withRefresh(call);
    if (response.ok) {
      setEditing(null);
      setConfirmCancel(null);
      router.refresh();
    } else {
      setProblem((error as Problem) ?? {});
    }
  }

  return (
    <div className="flex flex-col gap-4">
      {problem && <Alert tone="error">{adminProblem(t, problem)}</Alert>}
      {lectures.length === 0 && <p className="text-ink-muted">{a.noLectures}</p>}
      {notifies && <p className="text-ink-muted text-sm">{a.changesNote}</p>}

      <ol className="flex flex-col gap-2">
        {lectures.map((l) => (
          <li key={l.id} className="border-stroke bg-surface rounded-2xl border-2 p-4">
            {editing === l.id ? (
              <LectureForm
                lecture={l}
                timeZone={timeZone}
                t={t}
                onClose={() => setEditing(null)}
                onSave={(body) =>
                  run(() =>
                    api.PATCH("/admin/sessions/{session_id}", {
                      params: { path: { session_id: l.id } },
                      body,
                    }),
                  )
                }
              />
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <span className="border-ink bg-accent font-display grid size-9 shrink-0 place-items-center rounded-lg border-2 text-sm font-bold text-white">
                    {formatNumber(l.position, locale)}
                  </span>
                  <div>
                    <p
                      className={
                        l.status === "cancelled" ? "font-semibold line-through" : "font-semibold"
                      }
                    >
                      {ar ? l.title_ar : l.title_en}
                    </p>
                    <p className="text-ink-muted text-sm">
                      {formatDateTime(l.starts_at, locale, timeZone)} ·{" "}
                      {interpolate(a.minutes, { n: formatNumber(l.duration_minutes, locale) })}
                      {l.status === "cancelled" ? ` · ${a.statusCancelled}` : ""}
                    </p>
                  </div>
                </div>
                {/* Only upcoming lectures can change. */}
                {l.status === "scheduled" &&
                  (confirmCancel === l.id ? (
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold">{a.cancelLectureConfirm}</span>
                      <Button
                        type="button"
                        onClick={() =>
                          run(() =>
                            api.PATCH("/admin/sessions/{session_id}", {
                              params: { path: { session_id: l.id } },
                              body: { status: "cancelled" },
                            }),
                          )
                        }
                      >
                        {a.yes}
                      </Button>
                      <Button type="button" variant="ghost" onClick={() => setConfirmCancel(null)}>
                        {a.no}
                      </Button>
                    </div>
                  ) : (
                    <div className="flex gap-2">
                      <Button type="button" variant="pill" onClick={() => setEditing(l.id)}>
                        {a.editLecture}
                      </Button>
                      {canDelete ? (
                        <Button
                          type="button"
                          variant="ghost"
                          className="text-danger"
                          onClick={() =>
                            run(() =>
                              api.DELETE("/admin/sessions/{session_id}", {
                                params: { path: { session_id: l.id } },
                              }),
                            )
                          }
                        >
                          {a.deleteLecture}
                        </Button>
                      ) : (
                        <Button
                          type="button"
                          variant="ghost"
                          className="text-danger"
                          onClick={() => setConfirmCancel(l.id)}
                        >
                          {a.cancelLecture}
                        </Button>
                      )}
                    </div>
                  ))}
              </div>
            )}
            {/* Recordings belong to lectures that already started. */}
            {editing !== l.id && l.status !== "cancelled" && Date.parse(l.starts_at) <= now && (
              <RecordingUpload
                sessionId={l.id}
                hasRecording={l.has_recording ?? false}
                locale={locale}
                t={t}
              />
            )}
            {/* Slides and code for the students (#424). */}
            {editing !== l.id && l.status !== "cancelled" && (
              <LectureFiles sessionId={l.id} locale={locale} t={t} />
            )}
            {/* Attendance exists once a lecture started (room events, #176). */}
            {editing !== l.id && l.status !== "cancelled" && Date.parse(l.starts_at) <= now && (
              <Link
                href={`/${locale}/admin/cohorts/${cohortId}/lectures/${l.id}/attendance`}
                className="text-accent mt-3 inline-block text-sm font-semibold"
              >
                {a.attendance}
              </Link>
            )}
          </li>
        ))}
      </ol>

      {/* New lecture. */}
      {!closed && (
        <div>
          <h3 className="mb-2 font-semibold">{a.addLecture}</h3>
          <LectureForm
            key={lectures.length}
            timeZone={timeZone}
            t={t}
            onSave={(body) =>
              run(() =>
                api.POST("/admin/cohorts/{cohort_id}/sessions", {
                  params: { path: { cohort_id: cohortId } },
                  body,
                }),
              )
            }
          />
        </div>
      )}
    </div>
  );
}
