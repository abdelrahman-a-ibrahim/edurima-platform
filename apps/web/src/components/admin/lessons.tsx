"use client";
/**
 * Lessons of a recorded course (#14): add, edit, reorder, delete, and release
 * dates (one by one, or weekly for the whole course).
 *
 * Every change returns the new list from the API, which is shown at once.
 * Dates are typed and shown in Cairo time.
 */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import { isAvailable } from "@/config/features";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatDateTime, formatNumber, interpolate, utcToZoned, zonedToUtcIso } from "@/lib/format";

import { LessonFiles } from "./lesson-files";
import { Select } from "./select";

type Lesson = components["schemas"]["AdminLessonOut"];
type Video = components["schemas"]["VideoOut"];
type Fields = {
  title_en: string;
  title_ar: string;
  video_id: string | null;
  release_at: string | null;
  app_only: boolean;
};
type Text = Pick<Dictionary, "adminLessons" | "adminVideos" | "adminFiles" | "errors">;

const TIME_ZONE = "Africa/Cairo";

/** Date and time inputs to UTC; null when no date is set. */
const toUtc = (date: string, time: string) =>
  date ? zonedToUtcIso(date, time || "00:00", TIME_ZONE) : null;

/** Add or edit form for one lesson. */
function LessonForm({
  lesson,
  videos,
  onSave,
  onClose,
  t,
}: {
  lesson?: Lesson;
  videos: Video[];
  onSave: (fields: Fields) => Promise<void>;
  onClose?: () => void;
  t: Text;
}) {
  const a = t.adminLessons;
  const release = lesson?.release_at
    ? utcToZoned(lesson.release_at, TIME_ZONE)
    : { date: "", time: "" };
  const [v, setV] = useState({
    title_en: lesson?.title_en ?? "",
    title_ar: lesson?.title_ar ?? "",
    video_id: lesson?.video_id ?? "",
    date: release.date,
    time: release.time,
  });
  const [appOnly, setAppOnly] = useState(lesson?.app_only ?? false);
  const [busy, setBusy] = useState(false);
  const set =
    (key: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setV((old) => ({ ...old, [key]: e.target.value }));
  // The lesson's own video stays in the list even if it is on an older page.
  const known = videos.some((video) => video.id === v.video_id);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const title = v.title_en.trim();
    if (!title) return;
    setBusy(true);
    await onSave({
      title_en: title,
      // Technical titles stay in English unless an Arabic one is given.
      title_ar: v.title_ar.trim() || title,
      video_id: v.video_id || null,
      release_at: toUtc(v.date, v.time),
      app_only: appOnly,
    });
    setBusy(false);
  }

  return (
    <form
      onSubmit={submit}
      className="border-stroke bg-page flex flex-col gap-3 rounded-2xl border-2 p-4"
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={a.titleEn} dir="ltr" value={v.title_en} onChange={set("title_en")} />
        <Field
          label={a.titleAr}
          dir="rtl"
          hint={a.titleArHint}
          placeholder={v.title_en}
          value={v.title_ar}
          onChange={set("title_ar")}
        />
      </div>
      <Select label={a.video} value={v.video_id} onChange={set("video_id")}>
        <option value="">{a.noVideo}</option>
        {v.video_id && !known && <option value={v.video_id}>{lesson?.video_title}</option>}
        {videos
          .filter((video) => video.status !== "failed" || video.id === v.video_id)
          .map((video) => (
            <option key={video.id} value={video.id}>
              {video.title}
              {video.status !== "ready" && ` (${t.adminVideos.status[video.status]})`}
            </option>
          ))}
      </Select>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={a.releaseDate} type="date" value={v.date} onChange={set("date")} />
        <Field
          label={a.releaseTime}
          type="time"
          value={v.time}
          disabled={!v.date}
          onChange={set("time")}
        />
      </div>
      <p className="text-ink-muted text-xs">{a.releaseHint}</p>
      {/* Only once there is an app to watch in (#170). */}
      {isAvailable("apps") && (
        <label className="flex items-center gap-3 text-sm">
          <input
            type="checkbox"
            className="accent-accent size-4"
            checked={appOnly}
            onChange={(e) => setAppOnly(e.target.checked)}
          />
          {a.appOnly}
        </label>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={busy || !v.title_en.trim()}>
          {lesson ? a.save : a.add}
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

export function Lessons({
  courseId,
  initial,
  videos,
  groups,
  locale,
  t,
}: {
  courseId: string;
  initial: Lesson[];
  /** Live groups whose recordings can become lessons (#30). */
  groups: { id: string; name: string }[];
  videos: Video[];
  locale: Locale;
  t: Text;
}) {
  const a = t.adminLessons;
  const [lessons, setLessons] = useState(initial);
  const [editing, setEditing] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [group, setGroup] = useState("");
  const [drip, setDrip] = useState({ date: "", time: "18:00", days: "7" });
  const [problem, setProblem] = useState<Problem | null>(null);
  const path = { params: { path: { course_id: courseId } } };

  /** Run a change and show the list it returns; false keeps the form open. */
  async function run(
    call: () => Promise<{ data?: Lesson[]; error?: unknown; response: Response }>,
  ): Promise<boolean> {
    setProblem(null);
    const { data, error } = await withRefresh(call);
    if (!data) {
      setProblem((error as Problem) ?? {});
      return false;
    }
    setLessons(data);
    setEditing(null);
    setRemoving(null);
    return true;
  }

  /** Swap a lesson with the one before or after it. */
  function move(index: number, by: -1 | 1) {
    const ids = lessons.map((l) => l.id);
    [ids[index], ids[index + by]] = [ids[index + by]!, ids[index]!];
    return run(() =>
      api.PUT("/admin/courses/{course_id}/lessons/order", { ...path, body: { lesson_ids: ids } }),
    );
  }

  const release = (starts_at: string | null) =>
    run(() =>
      api.PUT("/admin/courses/{course_id}/lessons/release", {
        ...path,
        body: { starts_at, every_days: Math.max(1, Number(drip.days) || 7) },
      }),
    );

  return (
    <section className="mt-10 flex flex-col gap-4">
      <div>
        <h2 className="font-display text-2xl font-extrabold">{a.title}</h2>
        <p className="text-ink-muted mt-1 text-sm">{a.body}</p>
      </div>
      {problem && (
        <Alert tone="error">
          {a.problems[problem.reason as keyof typeof a.problems] ?? errorMessage(t, problem)}
        </Alert>
      )}
      {lessons.length === 0 && <p className="text-ink-muted">{a.empty}</p>}

      <ol className="flex flex-col gap-2">
        {lessons.map((l, i) => (
          <li key={l.id} className="border-stroke bg-surface rounded-2xl border-2 p-4">
            {editing === l.id ? (
              <>
                <LessonForm
                  lesson={l}
                  videos={videos}
                  t={t}
                  onClose={() => setEditing(null)}
                  onSave={async (body) => {
                    await run(() =>
                      api.PATCH("/admin/lessons/{lesson_id}", {
                        params: { path: { lesson_id: l.id } },
                        body,
                      }),
                    );
                  }}
                />
                <LessonFiles lessonId={l.id} locale={locale} t={t} />
              </>
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <span className="border-ink bg-accent font-display grid size-9 shrink-0 place-items-center rounded-lg border-2 text-sm font-bold text-white">
                    {formatNumber(l.position, locale)}
                  </span>
                  <div>
                    <p className="font-semibold">{locale === "ar" ? l.title_ar : l.title_en}</p>
                    <p className="text-ink-muted text-sm">
                      {l.video_title ? <bdi>{l.video_title}</bdi> : a.noVideo}
                      {l.video_status && l.video_status !== "ready" && (
                        <>
                          {" "}
                          (
                          {
                            t.adminVideos.status[
                              l.video_status as keyof typeof t.adminVideos.status
                            ]
                          }
                          )
                        </>
                      )}
                      {" · "}
                      {l.release_at
                        ? interpolate(a.opensAt, {
                            time: formatDateTime(l.release_at, locale, TIME_ZONE),
                          })
                        : a.openNow}
                    </p>
                  </div>
                </div>
                {removing === l.id ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold">{a.deleteConfirm}</span>
                    <Button
                      type="button"
                      onClick={() =>
                        run(() =>
                          api.DELETE("/admin/lessons/{lesson_id}", {
                            params: { path: { lesson_id: l.id } },
                          }),
                        )
                      }
                    >
                      {a.yes}
                    </Button>
                    <Button type="button" variant="ghost" onClick={() => setRemoving(null)}>
                      {a.no}
                    </Button>
                  </div>
                ) : (
                  <div className="flex gap-2">
                    <Button
                      type="button"
                      variant="ghost"
                      disabled={i === 0}
                      aria-label={interpolate(a.moveUp, { title: l.title_en })}
                      onClick={() => move(i, -1)}
                    >
                      ↑
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      disabled={i === lessons.length - 1}
                      aria-label={interpolate(a.moveDown, { title: l.title_en })}
                      onClick={() => move(i, 1)}
                    >
                      ↓
                    </Button>
                    <Button type="button" variant="pill" onClick={() => setEditing(l.id)}>
                      {a.edit}
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      className="text-danger"
                      onClick={() => setRemoving(l.id)}
                    >
                      {a.delete}
                    </Button>
                  </div>
                )}
              </div>
            )}
          </li>
        ))}
      </ol>

      <div>
        <h3 className="mb-2 font-semibold">{a.add}</h3>
        {/* A new key empties the form after a lesson is added. */}
        <LessonForm
          key={lessons.length}
          videos={videos}
          t={t}
          onSave={async (body) => {
            await run(() => api.POST("/admin/courses/{course_id}/lessons", { ...path, body }));
          }}
        />
      </div>

      {/* The recordings of a live group, all at once. */}
      {groups.length > 0 && (
        <div className="border-stroke flex flex-col gap-3 rounded-2xl border-2 p-4">
          <h3 className="font-semibold">{a.importTitle}</h3>
          <p className="text-ink-muted text-sm">{a.importBody}</p>
          <Select label={a.importGroup} value={group} onChange={(e) => setGroup(e.target.value)}>
            <option value="">{a.importChoose}</option>
            {groups.map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </Select>
          <div>
            <Button
              type="button"
              disabled={!group}
              onClick={() =>
                run(() =>
                  api.POST("/admin/courses/{course_id}/lessons/from-cohort", {
                    ...path,
                    body: { cohort_id: group },
                  }),
                )
              }
            >
              {a.importApply}
            </Button>
          </div>
        </div>
      )}

      {lessons.length > 1 && (
        <div className="border-stroke flex flex-col gap-3 rounded-2xl border-2 p-4">
          <h3 className="font-semibold">{a.dripTitle}</h3>
          <p className="text-ink-muted text-sm">{a.dripBody}</p>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field
              label={a.dripStart}
              type="date"
              value={drip.date}
              onChange={(e) => setDrip((d) => ({ ...d, date: e.target.value }))}
            />
            <Field
              label={a.releaseTime}
              type="time"
              value={drip.time}
              onChange={(e) => setDrip((d) => ({ ...d, time: e.target.value }))}
            />
            <Field
              label={a.dripDays}
              type="number"
              min={1}
              max={60}
              value={drip.days}
              onChange={(e) => setDrip((d) => ({ ...d, days: e.target.value }))}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              disabled={!drip.date}
              onClick={() => release(toUtc(drip.date, drip.time))}
            >
              {a.dripApply}
            </Button>
            <Button type="button" variant="secondary" onClick={() => release(null)}>
              {a.dripNone}
            </Button>
          </div>
        </div>
      )}
    </section>
  );
}
