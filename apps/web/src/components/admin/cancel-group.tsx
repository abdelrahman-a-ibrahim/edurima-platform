"use client";
/**
 * "Cancel the group" (#465). Opening it asks the server whom it concerns, so the
 * admin decides knowing how many people lose their place. The reason they write
 * goes to all of them. Nothing here returns money: the page lists that afterwards.
 */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import type { Problem } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatNumber, interpolate } from "@/lib/format";

import { adminProblem } from "./problem";

type Touched = components["schemas"]["CancellationOut"];

/** The server wants at least this much: people read it. */
const MIN_REASON = 10;

export function CancelGroup({
  cohortId,
  locale,
  t,
}: {
  cohortId: string;
  locale: string;
  t: Pick<Dictionary, "adminCohorts" | "cancelGroup" | "errors">;
}) {
  const c = t.cancelGroup;
  const router = useRouter();
  const [touched, setTouched] = useState<Touched | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Whom it concerns, fresh each time the form opens.
  async function open() {
    setBusy(true);
    setError(null);
    const { data, error: problem } = await withRefresh(() =>
      api.GET("/admin/cohorts/{cohort_id}/cancellation", {
        params: { path: { cohort_id: cohortId } },
      }),
    );
    setBusy(false);
    if (data) setTouched(data);
    else setError(adminProblem(t, (problem as Problem) ?? {}));
  }

  async function cancel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const reason = String(new FormData(event.currentTarget).get("reason")).trim();
    if (reason.length < MIN_REASON) return setError(c.reasonShort);
    setBusy(true);
    setError(null);
    const { response, error: problem } = await withRefresh(() =>
      api.POST("/admin/cohorts/{cohort_id}/cancel", {
        params: { path: { cohort_id: cohortId } },
        body: { reason },
      }),
    );
    setBusy(false);
    if (response.ok) router.refresh();
    else setError(adminProblem(t, (problem as Problem) ?? {}));
  }

  if (!touched) {
    return (
      <div className="flex flex-col items-start gap-3">
        <Button
          type="button"
          variant="ghost"
          className="text-danger"
          disabled={busy}
          onClick={open}
        >
          {c.open}
        </Button>
        {error && <Alert tone="error">{error}</Alert>}
      </div>
    );
  }

  return (
    <form
      onSubmit={cancel}
      noValidate
      className="border-danger bg-danger/5 flex max-w-2xl flex-col gap-4 rounded-2xl border-2 p-4"
    >
      <div className="flex flex-col gap-2">
        <h2 className="font-display text-lg font-bold">{c.title}</h2>
        <p className="text-sm">{c.body}</p>
        <ul className="list-disc ps-5 text-sm font-semibold">
          <li>{interpolate(c.students, { n: formatNumber(touched.students, locale) })}</li>
          <li>{interpolate(c.toReturn, { n: formatNumber(touched.to_return.length, locale) })}</li>
          <li>{interpolate(c.unpaid, { n: formatNumber(touched.unpaid, locale) })}</li>
          <li>{interpolate(c.waiting, { n: formatNumber(touched.waiting, locale) })}</li>
        </ul>
      </div>
      <label className="flex flex-col gap-1.5">
        <span className="text-sm font-semibold">{c.reason}</span>
        <span id="cancel-reason-hint" className="text-ink-muted text-sm">
          {c.reasonHint}
        </span>
        <textarea
          name="reason"
          rows={4}
          maxLength={1000}
          dir="auto"
          aria-describedby="cancel-reason-hint"
          className="border-ink bg-surface rounded-xl border-2 p-3"
        />
      </label>
      {error && <Alert tone="error">{error}</Alert>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={busy}>
          {c.confirm}
        </Button>
        <Button type="button" variant="ghost" disabled={busy} onClick={() => setTouched(null)}>
          {c.keep}
        </Button>
      </div>
    </form>
  );
}
