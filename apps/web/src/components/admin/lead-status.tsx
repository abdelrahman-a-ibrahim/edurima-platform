"use client";
/** Buttons that move a request to another status (#32); each change is audited. */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { LEAD_STATUSES, type LeadStatus as Status } from "@/lib/leads";

export function LeadStatus({
  id,
  status,
  t,
}: {
  id: string;
  status: Status;
  t: Pick<Dictionary, "adminLeads" | "errors">;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  async function move(to: Status) {
    setBusy(true);
    setProblem(null);
    const { response, error } = await withRefresh(() =>
      api.PATCH("/admin/leads/{lead_id}", {
        params: { path: { lead_id: id } },
        body: { status: to },
      }),
    );
    setBusy(false);
    // The request moves to another tab, so reload this one.
    if (response.ok) router.refresh();
    else setProblem((error as Problem) ?? {});
  }

  return (
    <div className="flex flex-col gap-2">
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <div className="flex flex-wrap gap-2">
        {LEAD_STATUSES.filter((s) => s !== status).map((s) => (
          <Button key={s} type="button" variant="secondary" disabled={busy} onClick={() => move(s)}>
            {t.adminLeads.move[s]}
          </Button>
        ))}
      </div>
    </div>
  );
}
