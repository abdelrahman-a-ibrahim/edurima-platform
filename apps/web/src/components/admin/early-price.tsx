"use client";
/**
 * A lower price for a group until a moment (#485). The date and time are in the
 * group's time zone. The normal price comes back by itself.
 */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { formatDateTime, formatMoney, interpolate, utcToZoned, zonedToUtcIso } from "@/lib/format";

import { adminProblem } from "./problem";

type Early = components["schemas"]["AdminEarlyPriceOut"];

export function EarlyPrice({
  cohortId,
  timeZone,
  early,
  locale,
  t,
}: {
  cohortId: string;
  timeZone: string;
  /** What is set now, also when it is over. */
  early: Early | null;
  locale: Locale;
  t: Pick<Dictionary, "adminCohorts" | "errors">;
}) {
  const a = t.adminCohorts;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [current, setCurrent] = useState(early);
  const at = early ? utcToZoned(early.until, timeZone) : { date: "", time: "23:59" };
  const [egp, setEgp] = useState(early ? String(early.price_egp_minor / 100) : "");
  const [usd, setUsd] = useState(early?.price_usd_minor ? String(early.price_usd_minor / 100) : "");
  const [date, setDate] = useState(at.date);
  const [time, setTime] = useState(at.time);
  const path = { params: { path: { cohort_id: cohortId } } };

  async function save(event: FormEvent) {
    event.preventDefault();
    const answer = await run(() =>
      api.PUT("/admin/cohorts/{cohort_id}/early-price", {
        ...path,
        body: {
          price_egp_minor: Math.round(Number(egp) * 100),
          price_usd_minor: usd.trim() ? Math.round(Number(usd) * 100) : null,
          until: zonedToUtcIso(date, time, timeZone),
        },
      }),
    );
    if (!answer?.data) return;
    setCurrent(answer.data.early);
    router.refresh();
  }

  async function end() {
    if (!(await run(() => api.DELETE("/admin/cohorts/{cohort_id}/early-price", path)))) return;
    setCurrent(null);
    router.refresh();
  }

  const values = current && {
    price: formatMoney(current.price_egp_minor, "EGP", locale),
    when: formatDateTime(current.until, locale, timeZone),
  };
  return (
    <form onSubmit={save} className="flex flex-col gap-4">
      <p className="text-ink-muted text-sm">{a.earlyBody}</p>
      {values && (
        <p
          role="status"
          className="border-stroke bg-surface rounded-xl border-2 p-4 text-sm font-semibold"
        >
          {interpolate(current.active ? a.earlyActive : a.earlyOver, values)}
        </p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={a.earlyEgp}
          type="number"
          min={0.01}
          step="0.01"
          inputMode="decimal"
          required
          value={egp}
          onChange={(e) => setEgp(e.target.value)}
        />
        <Field
          label={a.earlyUsd}
          hint={a.earlyUsdHint}
          type="number"
          min={0.01}
          step="0.01"
          inputMode="decimal"
          value={usd}
          onChange={(e) => setUsd(e.target.value)}
        />
        <Field
          label={a.earlyDate}
          type="date"
          required
          value={date}
          onChange={(e) => setDate(e.target.value)}
        />
        <Field
          label={a.earlyTime}
          hint={interpolate(a.earlyZone, { tz: timeZone })}
          type="time"
          required
          value={time}
          onChange={(e) => setTime(e.target.value)}
        />
      </div>
      {problem && <Alert tone="error">{adminProblem(t, problem)}</Alert>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={busy}>
          {a.earlySave}
        </Button>
        {current && (
          <Button type="button" variant="ghost" disabled={busy} onClick={end}>
            {current.active ? a.earlyEnd : a.earlyRemove}
          </Button>
        )}
      </div>
    </form>
  );
}
