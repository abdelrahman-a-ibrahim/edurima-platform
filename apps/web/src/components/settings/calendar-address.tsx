"use client";
/**
 * The private calendar address (#457). It is shown once, right after it is made:
 * the platform keeps only its hash. A new one stops the old one.
 */
import { useState } from "react";

import { CopyButton } from "@/components/checkout/copy-button";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button, buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { formatDay, interpolate } from "@/lib/format";

export function CalendarAddress({
  since,
  apiUrl,
  locale,
  t,
}: {
  /** When the visitor made the address they have; null: none; undefined: it couldn't be read. */
  since: string | null | undefined;
  /** The API as calendars reach it. */
  apiUrl: string;
  locale: Locale;
  t: Pick<Dictionary, "calendar" | "errors">;
}) {
  const c = t.calendar;
  const { busy, problem, run } = useAction();
  const [active, setActive] = useState(since);
  const [address, setAddress] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);
  const [stopped, setStopped] = useState(false);

  async function make() {
    const answer = await run(() => api.POST("/me/calendar-address"));
    setAsking(false);
    if (!answer?.data) return;
    setStopped(false);
    setAddress(apiUrl + answer.data.path);
    setActive(new Date().toISOString());
  }

  async function stop() {
    if (!(await run(() => api.DELETE("/me/calendar-address")))) return;
    setAddress(null);
    setActive(null);
    setStopped(true);
  }

  // Calendar apps open webcal: addresses; Google takes one as a parameter.
  const webcal = address?.replace(/^https?:/, "webcal:") ?? "";
  return (
    <div
      id="calendar"
      className="border-stroke bg-surface flex scroll-mt-24 flex-col items-start gap-4 rounded-3xl border-2 p-6"
    >
      <h2 className="font-display text-2xl font-extrabold">{c.title}</h2>
      <p className="text-ink-muted text-sm">{c.body}</p>
      {active === undefined && <p className="text-ink-muted text-sm">{c.unavailable}</p>}

      {address && (
        <div className="flex w-full flex-col gap-3">
          <p className="font-semibold">{c.once}</p>
          <div className="flex items-end gap-2">
            <div className="min-w-0 flex-1">
              <Field
                label={c.address}
                dir="ltr"
                readOnly
                value={address}
                onFocus={(e) => e.target.select()}
              />
            </div>
            <CopyButton
              value={address}
              label={`${c.copy}: ${c.address}`}
              copyText={c.copy}
              copiedText={c.copied}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <a
              href={`https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcal)}`}
              target="_blank"
              rel="noopener noreferrer"
              className={buttonClass("pill")}
            >
              {c.google}
            </a>
            <a href={webcal} className={buttonClass("pill")}>
              {c.app}
            </a>
          </div>
          <p className="text-ink-muted text-sm">{c.secret}</p>
        </div>
      )}
      {active && !address && (
        <p className="text-sm">{interpolate(c.since, { date: formatDay(active, locale) })}</p>
      )}

      {active === null && (
        <Button type="button" variant="secondary" disabled={busy} onClick={make}>
          {c.make}
        </Button>
      )}
      {active && !asking && (
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="pill" disabled={busy} onClick={() => setAsking(true)}>
            {c.renew}
          </Button>
          <Button type="button" variant="pill" disabled={busy} onClick={stop}>
            {c.stop}
          </Button>
        </div>
      )}
      {active && asking && (
        <div className="flex flex-wrap items-center gap-2">
          <p className="w-full text-sm font-semibold">{c.renewConfirm}</p>
          <Button type="button" variant="pill" disabled={busy} onClick={make}>
            {c.renewYes}
          </Button>
          <Button type="button" variant="pill" onClick={() => setAsking(false)}>
            {c.cancel}
          </Button>
        </div>
      )}
      {stopped && <Alert tone="success">{c.stopped}</Alert>}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
