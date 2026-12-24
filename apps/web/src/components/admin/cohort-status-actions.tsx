"use client";
/**
 * Status actions for a cohort (#113): publish, back to draft, running,
 * completed, cancel. Only the moves that make sense for the current status
 * are offered; cancelling asks for confirmation. The API enforces the rules
 * (lectures and price before publishing, no draft once students booked).
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import type { Problem } from "@/lib/api/errors";

import { adminProblem } from "./problem";

type Action = { to: string; label: keyof Dictionary["adminCohorts"]; danger?: boolean };

/** Which moves each status allows. */
const ACTIONS: Record<string, Action[]> = {
  draft: [
    { to: "open", label: "publish" },
    { to: "private", label: "makePrivate" },
    { to: "cancelled", label: "cancelCohort", danger: true },
  ],
  open: [
    { to: "running", label: "markRunning" },
    { to: "draft", label: "toDraft" },
    { to: "cancelled", label: "cancelCohort", danger: true },
  ],
  full: [
    { to: "running", label: "markRunning" },
    { to: "cancelled", label: "cancelCohort", danger: true },
  ],
  running: [{ to: "completed", label: "markCompleted" }],
  // For the classes of an organisation (#383): never on sale, before or after.
  private: [
    { to: "completed", label: "markCompleted" },
    { to: "cancelled", label: "cancelCohort", danger: true },
  ],
  completed: [],
  cancelled: [],
};

export function CohortStatusActions({
  cohortId,
  status,
  t,
}: {
  cohortId: string;
  status: string;
  t: Pick<Dictionary, "adminCohorts" | "errors">;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const a = t.adminCohorts;

  // Change the status and reload the page data.
  async function move(to: string) {
    setBusy(true);
    setProblem(null);
    const { response, error } = await withRefresh(() =>
      api.PATCH("/admin/cohorts/{cohort_id}", {
        params: { path: { cohort_id: cohortId } },
        body: { status: to },
      }),
    );
    setBusy(false);
    setConfirming(false);
    if (response.ok) router.refresh();
    else setProblem((error as Problem) ?? {});
  }

  const actions = ACTIONS[status] ?? [];
  return (
    <div className="flex flex-col gap-3">
      {problem && <Alert tone="error">{adminProblem(t, problem)}</Alert>}
      {confirming ? (
        <div className="border-danger bg-danger/5 flex flex-col gap-3 rounded-2xl border-2 p-4">
          <p className="font-semibold">{a.cancelCohortConfirm}</p>
          <div className="flex gap-2">
            <Button type="button" onClick={() => move("cancelled")} disabled={busy}>
              {a.yes}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setConfirming(false)}>
              {a.no}
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {actions.map((act) => (
            <Button
              key={act.to}
              type="button"
              variant={act.danger ? "ghost" : act.to === "open" ? "primary" : "secondary"}
              className={act.danger ? "text-danger" : ""}
              disabled={busy}
              onClick={() => (act.danger ? setConfirming(true) : move(act.to))}
            >
              {a[act.label]}
            </Button>
          ))}
        </div>
      )}
      {(status === "draft" || status === "private") && (
        <p className="text-ink-muted max-w-2xl text-sm">{a.privateHint}</p>
      )}
    </div>
  );
}
