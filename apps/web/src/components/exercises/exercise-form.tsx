"use client";
/**
 * Answering an exercise (#376). Every try goes to the API, which marks it and
 * sends back the same exercise: right or wrong for each question, and the right
 * answers only once no tries are left. Nothing is marked in the browser.
 */
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button, buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatNumber, interpolate } from "@/lib/format";

import { type Question, QuestionCard } from "./question";

type Detail = components["schemas"]["ExerciseDetailOut"];

/** What is on the page at first: the last try, or the lines in the order shown. */
function start(q: Question): string[] {
  // An option may have changed since that try.
  const ids = new Set(q.options.map((o) => o.id));
  const kept = q.options.length ? q.answer.filter((id) => ids.has(id)) : q.answer;
  if (q.kind !== "order") return kept;
  return kept.length === q.options.length ? kept : q.options.map((o) => o.id);
}

export function ExerciseForm({
  initial,
  locale,
  t,
}: {
  initial: Detail;
  locale: Locale;
  t: Pick<Dictionary, "exercises" | "errors">;
}) {
  const e = t.exercises;
  const n = (value: number) => formatNumber(value, locale);
  const [detail, setDetail] = useState(initial);
  const [answers, setAnswers] = useState<Record<string, string[]>>(() =>
    Object.fromEntries(initial.items.map((q) => [q.id, start(q)])),
  );
  // Questions left empty when "Check my answers" was pressed.
  const [empty, setEmpty] = useState<number[]>([]);
  const [marked, setMarked] = useState(false);
  const { busy, problem, run } = useAction();
  const result = useRef<HTMLDivElement>(null);

  // After a try, read the result out and bring it into view.
  useEffect(() => {
    if (marked) result.current?.focus();
  }, [marked, detail]);

  const left = detail.max_tries - detail.tries_used;
  const now = detail.items.filter((q) => q.right).length;

  async function send(event: React.FormEvent) {
    event.preventDefault();
    const missing = detail.items.flatMap((q, i) => (answers[q.id]?.length ? [] : [i + 1]));
    setEmpty(missing);
    if (missing.length) return;
    setMarked(false);
    const answer = await run(() =>
      api.POST("/exercises/{exercise_id}/attempts", {
        params: { path: { exercise_id: detail.id } },
        body: { answers },
      }),
    );
    if (!answer?.data) return;
    setDetail(answer.data);
    setMarked(true);
  }

  return (
    <form onSubmit={send} className="flex flex-col gap-6">
      {/* The result of the last try, or how many tries there are. */}
      <div
        ref={result}
        tabIndex={-1}
        className="border-ink bg-surface rounded-2xl border-2 p-5 shadow-[var(--shadow-chunky-sm)] focus:outline-none"
      >
        {detail.tries_used > 0 ? (
          <>
            <p className="font-display text-xl font-bold">
              {detail.solved
                ? e.allRight
                : interpolate(e.score, { n: n(now), total: n(detail.items.length) })}
            </p>
            <p className="text-ink-muted mt-1">
              {detail.finished ? e.finished : interpolate(e.triesLeft, { n: n(left) })}
            </p>
          </>
        ) : (
          <p>{interpolate(e.triesAtStart, { n: n(detail.max_tries) })}</p>
        )}
      </div>

      <ol className="flex flex-col gap-4">
        {detail.items.map((q, i) => (
          <QuestionCard
            key={q.id}
            q={q}
            number={i + 1}
            answer={answers[q.id] ?? []}
            onChange={(value) => setAnswers((old) => ({ ...old, [q.id]: value }))}
            locked={detail.finished || busy}
            locale={locale}
            t={e}
          />
        ))}
      </ol>

      {empty.length > 0 && !detail.finished && (
        <Alert tone="error">
          {interpolate(e.answerAll, { list: empty.map(n).join(locale === "ar" ? "، " : ", ") })}
        </Alert>
      )}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <div className="flex flex-wrap gap-3">
        {!detail.finished && (
          <Button type="submit" disabled={busy}>
            {busy ? e.checking : e.check}
          </Button>
        )}
        <Link
          href={`/${locale}/exercises`}
          className={buttonClass(detail.finished ? "primary" : "secondary")}
        >
          {e.all}
        </Link>
      </div>
    </form>
  );
}
