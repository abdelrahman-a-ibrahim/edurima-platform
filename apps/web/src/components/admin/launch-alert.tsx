"use client";
/** Sends "it's open" to everyone who waits for a product (#454); asks a second time first. */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { formatNumber, interpolate } from "@/lib/format";

export function SendLaunchAlert({
  product,
  waiting,
  locale,
  t,
}: {
  product: "recorded" | "labs";
  waiting: number;
  locale: Locale;
  t: Pick<Dictionary, "adminLaunch" | "errors">;
}) {
  const a = t.adminLaunch;
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<number | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);

  async function send() {
    setBusy(true);
    setProblem(null);
    const { data, error } = await withRefresh(() =>
      api.POST("/admin/launch-alerts/{product}/send", { params: { path: { product } } }),
    );
    setBusy(false);
    if (data) setSent(data.people);
    else setProblem((error as Problem) ?? {});
  }

  if (sent !== null) {
    return (
      <p role="status" className="text-sm font-semibold">
        {interpolate(a.sent, { n: formatNumber(sent, locale) })}
      </p>
    );
  }
  if (!asking) {
    return (
      <Button variant="secondary" onClick={() => setAsking(true)}>
        {a.send}
      </Button>
    );
  }
  return (
    <div className="flex basis-full flex-col gap-3">
      <p className="text-sm">{interpolate(a.confirm, { n: formatNumber(waiting, locale) })}</p>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <div className="flex flex-wrap gap-2">
        <Button disabled={busy} onClick={send}>
          {a.yes}
        </Button>
        <Button variant="secondary" disabled={busy} onClick={() => setAsking(false)}>
          {a.no}
        </Button>
      </div>
    </div>
  );
}
