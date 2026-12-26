"use client";
/**
 * One finished course on the page "My reviews" (#458): write a review, change it
 * or take it back. A guardian writes for a child, and then no name is shown.
 */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { TextArea } from "@/components/admin/textarea";
import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { StarIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { cn } from "@/lib/cn";
import { formatNumber, interpolate } from "@/lib/format";
import type { Reviewable } from "@/lib/reviews";

import { Stars } from "./stars";

const NAMES = ["first", "full", "none"] as const;
type ShownName = (typeof NAMES)[number];

export function ReviewForm({
  item,
  fullName,
  locale,
  t,
}: {
  item: Reviewable;
  /** The visitor's own name, to show what each choice looks like. */
  fullName: string;
  locale: Locale;
  t: Pick<Dictionary, "reviews" | "errors">;
}) {
  const r = t.reviews;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [mode, setMode] = useState<"read" | "write" | "remove">("read");
  const [rating, setRating] = useState(item.review?.rating ?? 0);
  const [said, setSaid] = useState("");
  const { review } = item;
  const course = locale === "ar" ? item.title_ar : item.title_en;
  const forChild = item.child_id !== null;
  const params = {
    path: { course_id: item.course_id },
    query: { child_id: item.child_id ?? undefined },
  };
  const names = {
    first: interpolate(r.nameFirst, { name: fullName.trim().split(/\s+/)[0] ?? "" }),
    full: interpolate(r.nameFull, { name: fullName }),
    none: r.nameNone,
  };

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const answer = await run(() =>
      api.PUT("/me/reviews/{course_id}", {
        params,
        body: {
          rating,
          text: String(form.get("text")),
          shown_name: forChild ? "none" : (String(form.get("name")) as ShownName),
          // The box is required, so the form isn't sent without it.
          consent: true,
        },
      }),
    );
    if (answer) done(r.sent);
  }

  async function remove() {
    const answer = await run(() => api.DELETE("/me/reviews/{course_id}", { params }));
    if (!answer) return;
    setRating(0);
    done(r.removed);
  }

  function done(message: string) {
    setMode("read");
    setSaid(message);
    router.refresh();
  }

  return (
    <article className="border-ink bg-surface flex flex-col gap-4 rounded-3xl border-2 p-6">
      <header>
        <h2 className="font-display text-xl font-bold">{course}</h2>
        {forChild && (
          <p className="text-ink-muted text-sm">
            {interpolate(r.forChild, { name: `\u2068${item.child_name}\u2069` })}
          </p>
        )}
      </header>

      {mode !== "write" && review && (
        <div className="flex flex-col gap-2">
          <Stars rating={review.rating} label={r.stars} locale={locale} />
          <p dir="auto" className="[overflow-wrap:anywhere] whitespace-pre-line">
            {review.text}
          </p>
          <p className="text-sm font-semibold">{r.status[review.status]}</p>
          {review.hidden_reason && (
            <p className="text-sm">
              {interpolate(r.whyHidden, { reason: r.reasons[review.hidden_reason] })}
            </p>
          )}
        </div>
      )}

      {mode === "write" && (
        <form onSubmit={save} className="flex flex-col gap-5">
          <fieldset className="min-w-0">
            <legend className="text-sm font-semibold">{r.rating}</legend>
            {/* Radio buttons that look like stars: every star up to the chosen one is filled. */}
            <div className="mt-2 flex gap-1">
              {[1, 2, 3, 4, 5].map((n) => (
                <label
                  key={n}
                  className="has-focus-visible:ring-accent grid size-11 cursor-pointer place-items-center rounded-xl has-focus-visible:ring-2"
                >
                  <input
                    type="radio"
                    name="rating"
                    value={n}
                    checked={rating === n}
                    onChange={() => setRating(n)}
                    required
                    aria-label={interpolate(r.stars, { n: formatNumber(n, locale) })}
                    className="sr-only"
                  />
                  <StarIcon
                    width={30}
                    height={30}
                    className={cn(n <= rating ? "fill-sun" : "text-ink-muted")}
                  />
                </label>
              ))}
            </div>
          </fieldset>
          <TextArea
            label={r.text}
            hint={forChild ? r.textHintChild : r.textHint}
            name="text"
            required
            minLength={3}
            maxLength={1500}
            rows={5}
            dir="auto"
            defaultValue={review?.text}
          />
          {!forChild && (
            <fieldset className="flex flex-col gap-2 text-sm">
              <legend className="mb-1.5 font-semibold">{r.name}</legend>
              {NAMES.map((name) => (
                <label key={name} className="flex items-center gap-2">
                  <input
                    type="radio"
                    name="name"
                    value={name}
                    defaultChecked={name === (review?.shown_name ?? "first")}
                    className="accent-accent size-4 shrink-0"
                  />
                  <span className="min-w-0 [overflow-wrap:anywhere]">{names[name]}</span>
                </label>
              ))}
            </fieldset>
          )}
          <label className="flex items-start gap-3 text-sm">
            <input type="checkbox" required className="accent-accent mt-0.5 size-4 shrink-0" />
            <span>{forChild ? r.consentChild : r.consent}</span>
          </label>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={busy}>
              {r.send}
            </Button>
            <Button type="button" variant="ghost" disabled={busy} onClick={() => setMode("read")}>
              {r.cancel}
            </Button>
          </div>
        </form>
      )}

      {mode === "read" && (
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant={review ? "pill" : "primary"}
            aria-label={`${review ? r.change : r.write}: ${course}`}
            onClick={() => {
              setSaid("");
              setMode("write");
            }}
          >
            {review ? r.change : r.write}
          </Button>
          {review && (
            <Button
              type="button"
              variant="pill"
              aria-label={`${r.remove}: ${course}`}
              onClick={() => {
                setSaid("");
                setMode("remove");
              }}
            >
              {r.remove}
            </Button>
          )}
        </div>
      )}
      {mode === "remove" && (
        <div className="flex flex-wrap items-center gap-2">
          <p className="w-full font-semibold">{r.removeConfirm}</p>
          <Button type="button" variant="pill" disabled={busy} onClick={remove}>
            {r.removeYes}
          </Button>
          <Button type="button" variant="pill" disabled={busy} onClick={() => setMode("read")}>
            {r.cancel}
          </Button>
        </div>
      )}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <p role="status" className={cn("text-teal-ink text-sm font-semibold", !said && "sr-only")}>
        {said}
      </p>
    </article>
  );
}
