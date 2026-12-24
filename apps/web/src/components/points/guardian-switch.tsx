"use client";
/** A guardian lets a child appear on the weekly board, or not (#377). */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

export function GuardianSwitch({
  childId,
  initial,
  t,
}: {
  childId: string;
  initial: boolean;
  t: Pick<Dictionary, "points" | "errors">;
}) {
  const { busy, problem, run } = useAction();
  const [allowed, setAllowed] = useState(initial);

  async function change(next: boolean) {
    const answer = await run(() =>
      api.PUT("/family/children/{child_id}/points", {
        params: { path: { child_id: childId } },
        body: { allowed: next },
      }),
    );
    if (answer?.data) setAllowed(answer.data.guardian_allows);
  }

  return (
    <div className="flex flex-col gap-3">
      <label className="flex items-start gap-3 text-sm">
        <input
          type="checkbox"
          className="accent-accent mt-0.5 size-4 shrink-0"
          checked={allowed}
          disabled={busy}
          onChange={(e) => change(e.target.checked)}
        />
        <span>
          <span className="font-semibold">{t.points.guardianAllow}</span>
          <span className="text-ink-muted block">{t.points.guardianAllowHint}</span>
        </span>
      </label>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
