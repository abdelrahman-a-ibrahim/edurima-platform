"use client";
/**
 * "How was the lecture?" on a past lecture (#437): a rating from 1 to 5 and a few
 * words. Closed behind a button; the student can change the answer for a week.
 */
import { useRouter } from "next/navigation";
import { type FormEvent, useId, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { cn } from "@/lib/cn";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";

type Feedback = components["schemas"]["MyFeedbackOut"];
const RATINGS = [1, 2, 3, 4, 5] as const;

export function RateLecture({
  sessionId,
  lecture,
  feedback,
  locale,
  timeZone,
  t,
}: {
  sessionId: string;
  /** The lecture's title, for people who only hear the page. */
  lecture: string;
  feedback: Feedback;
  locale: Locale;
  timeZone: string;
  t: Pick<Dictionary, "feedback" | "errors">;
}) {
  const f = t.feedback;
  const router = useRouter();
  const id = useId();
  const { busy, problem, run } = useAction();
  const [mine, setMine] = useState(feedback);
  const [asking, setAsking] = useState(false);
  const [rating, setRating] = useState<number | null>(feedback.rating);
  const [thanks, setThanks] = useState(false);
  const given = mine.rating !== null;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (rating === null) return;
    const comment = String(new FormData(event.currentTarget).get("comment")).trim();
    const answer = await run(() =>
      api.PUT("/sessions/{session_id}/feedback", {
        params: { path: { session_id: sessionId } },
        body: { rating, comment },
      }),
    );
    if (!answer?.data) return;
    setMine(answer.data);
    setAsking(false);
    setThanks(true);
    router.refresh();
  }

  if (!asking) {
    return (
      <div className="flex w-full flex-wrap items-center gap-x-3 gap-y-2">
        {given && (
          <span className="text-sm">
            {interpolate(f.yours, { n: formatNumber(mine.rating ?? 0, locale) })}
          </span>
        )}
        {mine.open && (
          <Button
            type="button"
            variant="pill"
            aria-label={`${given ? f.change : f.rate}: ${lecture}`}
            onClick={() => {
              setThanks(false);
              setAsking(true);
            }}
          >
            {given ? f.change : f.rate}
          </Button>
        )}
        <span role="status" className="text-teal-ink text-sm font-semibold">
          {thanks ? f.thanks : ""}
        </span>
      </div>
    );
  }
  return (
    <form
      onSubmit={submit}
      className="border-ink bg-surface flex w-full flex-col gap-4 rounded-2xl border-2 p-4"
    >
      {/* A fieldset is as wide as its content unless told otherwise. */}
      <fieldset className="min-w-0">
        <legend className="font-semibold [overflow-wrap:anywhere]">
          {interpolate(f.question, { lecture })}
        </legend>
        {/* Radio buttons that look like numbered tiles, in one row on every screen. */}
        <div className="mt-3 grid max-w-64 grid-cols-5 gap-2">
          {RATINGS.map((n) => (
            <label
              key={n}
              className={cn(
                "grid h-11 cursor-pointer place-items-center rounded-xl border-2 font-bold transition",
                "has-focus-visible:ring-accent has-focus-visible:ring-2 has-focus-visible:ring-offset-2",
                rating === n
                  ? "border-ink bg-sun text-[#00132f]"
                  : "border-stroke hover:border-ink",
              )}
            >
              <input
                type="radio"
                name="rating"
                value={n}
                checked={rating === n}
                onChange={() => setRating(n)}
                required
                className="sr-only"
              />
              {formatNumber(n, locale)}
            </label>
          ))}
        </div>
        <p className="text-ink-muted mt-1.5 flex max-w-64 justify-between gap-2 text-sm">
          <span>{f.low}</span>
          <span>{f.high}</span>
        </p>
      </fieldset>
      <div className="flex flex-col gap-1.5">
        <label htmlFor={`${id}-comment`} className="text-sm font-semibold">
          {f.comment}
        </label>
        <textarea
          id={`${id}-comment`}
          name="comment"
          defaultValue={mine.comment}
          rows={3}
          maxLength={1000}
          dir="auto"
          aria-describedby={`${id}-who`}
          className="border-stroke bg-surface focus:border-ink w-full rounded-xl border-2 px-3.5 py-2.5 focus:outline-none"
        />
        {/* Said before they write, not after. */}
        <p id={`${id}-who`} className="text-ink-muted text-sm">
          {f.who} {interpolate(f.until, { until: formatDateTime(mine.until, locale, timeZone) })}
        </p>
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={busy || rating === null}>
          {f.send}
        </Button>
        <Button type="button" variant="ghost" disabled={busy} onClick={() => setAsking(false)}>
          {f.cancel}
        </Button>
      </div>
    </form>
  );
}
