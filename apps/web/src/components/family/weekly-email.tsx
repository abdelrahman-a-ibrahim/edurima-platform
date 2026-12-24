"use client";
/** The guardian's weekly email, on or off (#378). The email links here. It saves at once. */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

export function WeeklyEmail({
  initial,
  t,
}: {
  initial: boolean;
  t: Pick<Dictionary, "progress" | "errors">;
}) {
  const { busy, problem, run } = useAction();
  const [on, setOn] = useState(initial);
  const [saved, setSaved] = useState(false);

  async function change(next: boolean) {
    setSaved(false);
    if (await run(() => api.PUT("/family/weekly-email", { body: { wanted: next } }))) {
      setOn(next);
      setSaved(true);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <label className="flex items-start gap-3">
        <input
          type="checkbox"
          className="accent-accent mt-1 size-5 shrink-0"
          checked={on}
          disabled={busy}
          onChange={(e) => change(e.target.checked)}
        />
        <span>
          <span className="font-semibold">{t.progress.emailLabel}</span>
          <span className="text-ink-muted block text-sm">{t.progress.emailHint}</span>
        </span>
      </label>
      {saved && (
        <p role="status" className="text-teal-ink text-sm font-semibold">
          {t.progress.emailSaved}
        </p>
      )}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
