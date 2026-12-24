"use client";
/**
 * Writing an exercise (#376): its place, its questions and their right answers.
 * The whole exercise is saved at once, in the order on the page.
 */
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatNumber, interpolate } from "@/lib/format";

import { Select } from "./select";
import { TextArea } from "./textarea";

type Exercise = components["schemas"]["AdminExerciseOut"];
type Body = Required<components["schemas"]["AdminExerciseIn"]>;
type Question = Required<components["schemas"]["AdminQuestion"]>;
type Option = components["schemas"]["AdminOption"];
type Kind = Question["kind"];
type Text = Pick<Dictionary, "adminExercises" | "errors">;

const KINDS: Kind[] = ["one", "many", "order", "number", "text"];
const EMPTY_OPTION: Option = { id: null, text_en: "", text_ar: "", right: false };
const EMPTY_QUESTION: Question = {
  id: null,
  kind: "one",
  prompt_en: "",
  prompt_ar: "",
  code: "",
  options: [EMPTY_OPTION, EMPTY_OPTION],
  accepted: [],
  tolerance: 0,
  explanation_en: "",
  explanation_ar: "",
};

/** The options of a question: which are right, or (for ``order``) in what order. */
function Options({
  q,
  onChange,
  locale,
  t,
}: {
  q: Question;
  onChange: (options: Option[]) => void;
  locale: Locale;
  t: Dictionary["adminExercises"];
}) {
  const set = (index: number, change: Partial<Option>) =>
    onChange(
      q.options.map((o, i) => {
        if (i === index) return { ...o, ...change };
        // One right answer: marking one takes the mark off the others.
        return q.kind === "one" && change.right ? { ...o, right: false } : o;
      }),
    );
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm font-semibold">{q.kind === "order" ? t.linesTitle : t.optionsTitle}</p>
      <ul className="flex flex-col gap-3">
        {q.options.map((o, i) => {
          const n = formatNumber(i + 1, locale);
          return (
            <li key={i} className="flex flex-wrap items-end gap-3">
              <div className="min-w-0 flex-1 basis-40">
                <Field
                  label={interpolate(t.optionEn, { n })}
                  dir="ltr"
                  maxLength={300}
                  value={o.text_en}
                  onChange={(e) => set(i, { text_en: e.target.value })}
                />
              </div>
              <div className="min-w-0 flex-1 basis-40">
                <Field
                  label={interpolate(t.optionAr, { n })}
                  dir="auto"
                  maxLength={300}
                  placeholder={o.text_en}
                  value={o.text_ar}
                  onChange={(e) => set(i, { text_ar: e.target.value })}
                />
              </div>
              {q.kind !== "order" && (
                <label className="flex items-center gap-2 py-3 text-sm font-semibold">
                  <input
                    type="checkbox"
                    className="accent-accent size-4"
                    checked={o.right}
                    onChange={(e) => set(i, { right: e.target.checked })}
                  />
                  {t.rightOption}
                </label>
              )}
              <Button
                type="button"
                variant="ghost"
                className="text-danger"
                disabled={q.options.length <= 2}
                aria-label={interpolate(t.removeOption, { n })}
                onClick={() => onChange(q.options.filter((_, x) => x !== i))}
              >
                {t.remove}
              </Button>
            </li>
          );
        })}
      </ul>
      <Button
        type="button"
        variant="ghost"
        className="self-start"
        disabled={q.options.length >= 10}
        onClick={() => onChange([...q.options, EMPTY_OPTION])}
      >
        {t.addOption}
      </Button>
    </div>
  );
}

export function ExerciseEditor({
  courseId,
  exercise,
  lessons,
  live,
  locale,
  t,
}: {
  courseId: string;
  /** Null for a new one. */
  exercise: Exercise | null;
  /** Lessons of a recorded course. */
  lessons: { id: string; title: string }[];
  /** A live course: exercises open with lectures. */
  live: boolean;
  locale: Locale;
  t: Text;
}) {
  const a = t.adminExercises;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [v, setV] = useState<Omit<Body, "questions">>({
    title_en: exercise?.title_en ?? "",
    title_ar: exercise?.title_ar ?? "",
    lesson_id: exercise?.lesson_id ?? null,
    after_lecture: exercise?.after_lecture ?? null,
    max_tries: exercise?.max_tries ?? 3,
    published: exercise?.published ?? false,
  });
  // A key per question, so what is typed stays with it when the order changes.
  const nextKey = useRef(exercise?.questions?.length ?? 0);
  const [list, setList] = useState(() =>
    (exercise?.questions ?? []).map((q, key) => ({
      key,
      q: { ...EMPTY_QUESTION, ...q } as Question,
    })),
  );
  const [saved, setSaved] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const n = (value: number) => formatNumber(value, locale);

  function change(next: Partial<typeof v>) {
    setV((old) => ({ ...old, ...next }));
    setSaved(false);
  }

  function changeList(next: typeof list) {
    setList(next);
    setSaved(false);
  }

  const write = (index: number, next: Partial<Question>) =>
    changeList(list.map((x, i) => (i === index ? { ...x, q: { ...x.q, ...next } } : x)));

  function move(index: number, by: -1 | 1) {
    const next = [...list];
    [next[index], next[index + by]] = [next[index + by]!, next[index]!];
    changeList(next);
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const body = { ...v, questions: list.map((x) => x.q) };
    const answer = await run(() =>
      exercise
        ? api.PUT("/admin/exercises/{exercise_id}", {
            params: { path: { exercise_id: exercise.id } },
            body,
          })
        : api.POST("/admin/courses/{course_id}/exercises", {
            params: { path: { course_id: courseId } },
            body,
          }),
    );
    if (!answer?.data) return;
    // Take the ids of new questions and options, so the next save keeps them.
    setList(
      (answer.data.questions ?? []).map((q, i) => ({
        key: list[i]?.key ?? nextKey.current++,
        q: { ...EMPTY_QUESTION, ...q } as Question,
      })),
    );
    setSaved(true);
    if (!exercise) {
      router.replace(`/${locale}/admin/courses/${courseId}/exercises/${answer.data.id}` as "/");
    }
    router.refresh();
  }

  async function remove() {
    if (!exercise) return;
    const answer = await run(() =>
      api.DELETE("/admin/exercises/{exercise_id}", {
        params: { path: { exercise_id: exercise.id } },
      }),
    );
    setDeleting(false);
    if (!answer) return;
    router.push(`/${locale}/admin/courses/${courseId}`);
    router.refresh();
  }

  return (
    <form onSubmit={save} className="flex flex-col gap-6">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={a.titleEn}
          dir="ltr"
          required
          maxLength={160}
          value={v.title_en}
          onChange={(e) => change({ title_en: e.target.value })}
        />
        <Field
          label={a.titleAr}
          dir="rtl"
          required
          maxLength={160}
          value={v.title_ar}
          onChange={(e) => change({ title_ar: e.target.value })}
        />
        {live ? (
          <Field
            label={a.afterLecture}
            hint={a.afterLectureHint}
            type="number"
            min={1}
            max={200}
            value={v.after_lecture ?? ""}
            onChange={(e) =>
              change({ after_lecture: e.target.value ? Math.trunc(Number(e.target.value)) : null })
            }
          />
        ) : (
          <Select
            label={a.withLesson}
            value={v.lesson_id ?? ""}
            onChange={(e) => change({ lesson_id: e.target.value || null })}
          >
            <option value="">{a.wholeCourse}</option>
            {lessons.map((lesson) => (
              <option key={lesson.id} value={lesson.id}>
                {lesson.title}
              </option>
            ))}
          </Select>
        )}
        <Field
          label={a.maxTries}
          hint={a.maxTriesHint}
          type="number"
          min={1}
          max={10}
          required
          value={v.max_tries}
          onChange={(e) => change({ max_tries: Math.trunc(Number(e.target.value)) || 1 })}
        />
      </div>

      <ol className="flex flex-col gap-4">
        {list.map(({ key, q }, i) => {
          const number = n(i + 1);
          const written = q.kind === "number" || q.kind === "text";
          return (
            <li
              key={key}
              className="border-stroke bg-surface flex flex-col gap-4 rounded-2xl border-2 p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="font-display text-lg font-bold">
                  {interpolate(a.question, { n: number })}
                </p>
                <div className="flex items-center gap-1">
                  <Button
                    type="button"
                    variant="ghost"
                    disabled={i === 0}
                    aria-label={interpolate(a.moveUp, { n: number })}
                    onClick={() => move(i, -1)}
                  >
                    ↑
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    disabled={i === list.length - 1}
                    aria-label={interpolate(a.moveDown, { n: number })}
                    onClick={() => move(i, 1)}
                  >
                    ↓
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    className="text-danger"
                    aria-label={interpolate(a.removeQuestion, { n: number })}
                    onClick={() => changeList(list.filter((x) => x.key !== key))}
                  >
                    {a.remove}
                  </Button>
                </div>
              </div>
              <Select
                label={a.kind}
                value={q.kind}
                onChange={(e) => {
                  const kind = e.target.value as Kind;
                  const typed = kind === "number" || kind === "text";
                  write(i, {
                    kind,
                    // The two families keep their answers in different fields.
                    options: typed
                      ? []
                      : q.options.length
                        ? q.options.map((o) => ({ ...o, right: kind === "many" && o.right }))
                        : [EMPTY_OPTION, EMPTY_OPTION],
                    accepted: typed ? q.accepted : [],
                  });
                }}
              >
                {KINDS.map((kind) => (
                  <option key={kind} value={kind}>
                    {a.kinds[kind]}
                  </option>
                ))}
              </Select>
              <div className="grid gap-4 sm:grid-cols-2">
                <TextArea
                  label={a.promptEn}
                  dir="ltr"
                  rows={2}
                  required
                  maxLength={2000}
                  value={q.prompt_en}
                  onChange={(e) => write(i, { prompt_en: e.target.value })}
                />
                <TextArea
                  label={a.promptAr}
                  dir="rtl"
                  rows={2}
                  required
                  maxLength={2000}
                  value={q.prompt_ar}
                  onChange={(e) => write(i, { prompt_ar: e.target.value })}
                />
              </div>
              <TextArea
                label={a.code}
                hint={a.codeHint}
                dir="ltr"
                rows={3}
                maxLength={4000}
                className="font-mono text-sm"
                spellCheck={false}
                value={q.code}
                onChange={(e) => write(i, { code: e.target.value })}
              />

              {written ? (
                <div className="grid gap-4 sm:grid-cols-2">
                  {q.kind === "number" ? (
                    <>
                      <Field
                        label={a.rightNumber}
                        dir="ltr"
                        inputMode="decimal"
                        required
                        value={q.accepted[0] ?? ""}
                        onChange={(e) => write(i, { accepted: [e.target.value] })}
                      />
                      <Field
                        label={a.tolerance}
                        hint={a.toleranceHint}
                        dir="ltr"
                        type="number"
                        min={0}
                        step="any"
                        value={q.tolerance}
                        onChange={(e) => write(i, { tolerance: Number(e.target.value) || 0 })}
                      />
                    </>
                  ) : (
                    <TextArea
                      label={a.rightTexts}
                      hint={a.rightTextsHint}
                      dir="ltr"
                      rows={3}
                      required
                      className="font-mono text-sm"
                      value={q.accepted.join("\n")}
                      onChange={(e) =>
                        write(i, { accepted: e.target.value.split("\n").slice(0, 10) })
                      }
                    />
                  )}
                </div>
              ) : (
                <Options
                  q={q}
                  onChange={(options) => write(i, { options })}
                  locale={locale}
                  t={a}
                />
              )}

              <div className="grid gap-4 sm:grid-cols-2">
                <TextArea
                  label={a.explanationEn}
                  hint={a.explanationHint}
                  dir="ltr"
                  rows={2}
                  maxLength={2000}
                  value={q.explanation_en}
                  onChange={(e) => write(i, { explanation_en: e.target.value })}
                />
                <TextArea
                  label={a.explanationAr}
                  hint={a.explanationHint}
                  dir="rtl"
                  rows={2}
                  maxLength={2000}
                  value={q.explanation_ar}
                  onChange={(e) => write(i, { explanation_ar: e.target.value })}
                />
              </div>
            </li>
          );
        })}
      </ol>
      <Button
        type="button"
        variant="secondary"
        className="self-start"
        disabled={list.length >= 50}
        onClick={() => changeList([...list, { key: nextKey.current++, q: EMPTY_QUESTION }])}
      >
        {a.addQuestion}
      </Button>

      <label className="flex items-start gap-3 text-sm">
        <input
          type="checkbox"
          className="accent-accent mt-0.5 size-4"
          checked={v.published}
          onChange={(e) => change({ published: e.target.checked })}
        />
        <span>
          <span className="font-semibold">{a.publish}</span>
          <span className="text-ink-muted block">{a.publishHint}</span>
        </span>
      </label>
      {exercise && exercise.tried > 0 && <p className="text-ink-muted text-sm">{a.triedNote}</p>}

      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {saved && <Alert tone="success">{a.saved}</Alert>}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={busy}>
          {a.save}
        </Button>
        {/* Once students have tried it, it can only be hidden. */}
        {exercise && exercise.tried === 0 && !deleting && (
          <Button type="button" variant="ghost" onClick={() => setDeleting(true)}>
            {a.delete}
          </Button>
        )}
        {deleting && (
          <>
            <span className="text-sm">{a.deleteConfirm}</span>
            <Button type="button" variant="secondary" disabled={busy} onClick={remove}>
              {a.deleteYes}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setDeleting(false)}>
              {a.cancel}
            </Button>
          </>
        )}
      </div>
    </form>
  );
}
