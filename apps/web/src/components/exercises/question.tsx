"use client";
/** One question of an exercise: its answer fields, and later its result (#376). */
import { useId } from "react";

import { CheckIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { components } from "@/lib/api/schema";
import { cn } from "@/lib/cn";
import { formatNumber, interpolate } from "@/lib/format";

export type Question = components["schemas"]["QuestionOut"];
type Text = Dictionary["exercises"];

/** The right answer in words, once the API has sent it. */
function rightAnswer(q: Question, locale: Locale): string[] {
  if (!q.options.length) return (q.accepted ?? []).slice(0, 1);
  const byId = new Map(q.options.map((o) => [o.id, locale === "ar" ? o.text_ar : o.text_en]));
  return (q.accepted ?? []).map((id) => byId.get(id) ?? "");
}

/** Options to choose from: one (radio) or several (checkbox). */
function Choices({
  q,
  answer,
  onChange,
  locked,
  locale,
}: {
  q: Question;
  answer: string[];
  onChange: (answer: string[]) => void;
  locked: boolean;
  locale: Locale;
}) {
  const many = q.kind === "many";
  return (
    <div className="mt-3 flex flex-col gap-2">
      {q.options.map((o) => {
        const chosen = answer.includes(o.id);
        return (
          <label
            key={o.id}
            className={cn(
              "flex items-start gap-3 rounded-xl border-2 px-4 py-3",
              chosen ? "border-accent bg-accent/5" : "border-stroke",
              !locked && "hover:border-accent cursor-pointer",
            )}
          >
            <input
              type={many ? "checkbox" : "radio"}
              name={q.id}
              checked={chosen}
              disabled={locked}
              className="accent-accent mt-1 size-4 shrink-0"
              onChange={() => {
                if (!many) onChange([o.id]);
                else onChange(chosen ? answer.filter((id) => id !== o.id) : [...answer, o.id]);
              }}
            />
            <bdi>{locale === "ar" ? o.text_ar : o.text_en}</bdi>
          </label>
        );
      })}
    </div>
  );
}

/** Lines to put in the right order, moved with buttons so a keyboard works too. */
function Lines({
  q,
  answer,
  onChange,
  locked,
  locale,
  t,
}: {
  q: Question;
  answer: string[];
  onChange: (answer: string[]) => void;
  locked: boolean;
  locale: Locale;
  t: Text;
}) {
  const byId = new Map(q.options.map((o) => [o.id, o]));

  function move(index: number, by: -1 | 1) {
    const next = [...answer];
    [next[index], next[index + by]] = [next[index + by]!, next[index]!];
    onChange(next);
  }

  return (
    <ol className="mt-3 flex flex-col gap-2">
      {answer.map((id, i) => {
        const option = byId.get(id);
        const n = formatNumber(i + 1, locale);
        return (
          <li
            key={id}
            className="border-stroke flex items-center justify-between gap-3 rounded-xl border-2 px-4 py-2"
          >
            <span className="flex min-w-0 items-center gap-3">
              <span className="text-ink-muted text-sm">{n}</span>
              <bdi className="min-w-0 font-mono text-sm break-words whitespace-pre-wrap">
                {locale === "ar" ? option?.text_ar : option?.text_en}
              </bdi>
            </span>
            {!locked && (
              <span className="flex shrink-0">
                <Button
                  type="button"
                  variant="ghost"
                  disabled={i === 0}
                  aria-label={interpolate(t.moveUp, { n })}
                  onClick={() => move(i, -1)}
                >
                  ↑
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  disabled={i === answer.length - 1}
                  aria-label={interpolate(t.moveDown, { n })}
                  onClick={() => move(i, 1)}
                >
                  ↓
                </Button>
              </span>
            )}
          </li>
        );
      })}
    </ol>
  );
}

export function QuestionCard({
  q,
  number,
  answer,
  onChange,
  locked,
  locale,
  t,
}: {
  q: Question;
  number: number;
  answer: string[];
  onChange: (answer: string[]) => void;
  /** No tries left: only read. */
  locked: boolean;
  locale: Locale;
  t: Text;
}) {
  const ar = locale === "ar";
  const inputId = useId();
  const n = formatNumber(number, locale);
  const right = rightAnswer(q, locale);
  const explanation = ar ? q.explanation_ar : q.explanation_en;
  const written = q.kind === "number" || q.kind === "text";
  const hint = { one: "", many: t.hintMany, order: t.hintOrder, number: "", text: "" }[q.kind];

  return (
    <li className="border-stroke bg-surface rounded-2xl border-2 p-5">
      <fieldset className="min-w-0" aria-labelledby={`${inputId}-prompt`}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-ink-muted text-sm font-semibold">{interpolate(t.question, { n })}</p>
          {/* The result of the last try, in words and not by colour alone. */}
          {q.right !== null && (
            <p
              className={cn(
                "inline-flex items-center gap-1 text-sm font-semibold",
                q.right ? "text-teal-ink" : "text-danger",
              )}
            >
              {q.right && <CheckIcon className="size-4" />}
              {q.right ? t.right : t.wrong}
            </p>
          )}
        </div>
        <p id={`${inputId}-prompt`} className="mt-1 text-lg font-semibold whitespace-pre-line">
          {ar ? q.prompt_ar : q.prompt_en}
        </p>
        {hint && <p className="text-ink-muted text-sm">{hint}</p>}
        {q.code && (
          <pre
            dir="ltr"
            tabIndex={0}
            className="border-ink mt-3 overflow-x-auto rounded-xl border-2 bg-[#0b1020] p-4 text-start font-mono text-sm text-[#e6edf7]"
          >
            <code>{q.code}</code>
          </pre>
        )}

        {written && (
          <input
            // Answers are code or numbers, so they read from the left unless typed in Arabic.
            dir="auto"
            type="text"
            inputMode={q.kind === "number" ? "decimal" : "text"}
            autoComplete="off"
            autoCapitalize="off"
            spellCheck={false}
            maxLength={300}
            aria-labelledby={`${inputId}-prompt`}
            disabled={locked}
            value={answer[0] ?? ""}
            onChange={(e) => onChange(e.target.value ? [e.target.value] : [])}
            className="border-stroke bg-surface text-ink focus:border-ink mt-3 w-full max-w-sm rounded-xl border-2 px-3.5 py-2.5 font-mono focus:outline-none"
          />
        )}
        {(q.kind === "one" || q.kind === "many") && (
          <Choices q={q} answer={answer} onChange={onChange} locked={locked} locale={locale} />
        )}
        {q.kind === "order" && (
          <Lines q={q} answer={answer} onChange={onChange} locked={locked} locale={locale} t={t} />
        )}
      </fieldset>

      {/* Only after the last try: the API sends neither of these before. */}
      {q.accepted && (
        <div className="bg-surface-2 mt-4 rounded-xl p-4">
          {!q.right && (
            <>
              <p className="text-sm font-semibold">{t.rightAnswer}</p>
              <ul className="mt-1 flex flex-col gap-1 font-mono text-sm">
                {right.map((line, i) => (
                  <li key={i}>
                    <bdi className="whitespace-pre-wrap">{line}</bdi>
                  </li>
                ))}
              </ul>
            </>
          )}
          {explanation && (
            <p className={cn("whitespace-pre-line", !q.right && "mt-3")}>{explanation}</p>
          )}
          {q.right && !explanation && <p>{t.right}</p>}
        </div>
      )}
    </li>
  );
}
