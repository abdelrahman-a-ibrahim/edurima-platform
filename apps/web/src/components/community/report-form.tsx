"use client";
/** Tells our team why a post or comment needs a look (#358, #360). */
import { type FormEvent, useState } from "react";

import { useAction } from "@/components/community/use-action";
import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

const REASONS = ["spam", "abuse", "off_topic", "other"] as const;

type Props = {
  target: { post_id: string } | { comment_id: string };
  t: Pick<Dictionary, "community" | "errors">;
};

export function ReportForm({ target, t }: Props) {
  const c = t.community;
  const { busy, problem, run } = useAction();
  const [reason, setReason] = useState<(typeof REASONS)[number]>("spam");
  const [note, setNote] = useState("");
  const [sent, setSent] = useState(false);

  async function send(event: FormEvent) {
    event.preventDefault();
    const answer = await run(() =>
      api.POST("/community/reports", { body: { ...target, reason, note } }),
    );
    if (answer) setSent(true);
  }

  if (sent) {
    return (
      <div className="mt-3">
        <Alert tone="success">{c.reported}</Alert>
      </div>
    );
  }
  return (
    <form
      onSubmit={send}
      className="border-stroke bg-surface mt-3 flex flex-col gap-4 rounded-xl border-2 p-4"
    >
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-sm font-semibold">{c.reportTitle}</legend>
        {REASONS.map((value) => (
          <label key={value} className="flex items-center gap-2 text-sm">
            <input
              type="radio"
              name="reason"
              value={value}
              checked={reason === value}
              onChange={() => setReason(value)}
              className="accent-accent size-4"
            />
            {c.reasons[value]}
          </label>
        ))}
      </fieldset>
      <label className="flex flex-col gap-1.5 text-sm font-semibold">
        {c.reportNote}
        <textarea
          dir="auto"
          rows={2}
          maxLength={300}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          className="border-stroke bg-surface focus:border-ink rounded-xl border-2 px-3 py-2 font-normal focus:outline-none"
        />
      </label>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Button type="submit" variant="secondary" disabled={busy} className="self-start">
        {c.reportSend}
      </Button>
    </form>
  );
}
