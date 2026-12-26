"use client";
/**
 * Status actions for a cohort (#113): publish, back to draft, running,
 * completed. Only the moves that make sense for the current status are offered.
 * The API enforces the rules (lectures and price before publishing, no draft
 * once students booked). Cancelling is ``CancelGroup`` (#465).
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import type { Problem } from "@/lib/api/errors";

import { CancelGroup } from "./cancel-group";
import { adminProblem } from "./problem";

type Action = { to: string; label: keyof Dictionary["adminCohorts"] };

/** Which moves each status allows. */
const ACTIONS: Record<string, Action[]> = {
  draft: [
    { to: "open", label: "publish" },
    { to: "private", label: "makePrivate" },
  ],
  open: [
    { to: "running", label: "markRunning" },
    { to: "draft", label: "toDraft" },
  ],
  full: [{ to: "running", label: "markRunning" }],
  running: [{ to: "completed", label: "markCompleted" }],
  // For the classes of an organisation (#383): never on sale, before or after.
  private: [{ to: "completed", label: "markCompleted" }],
  completed: [],
  cancelled: [],
};

export function CohortStatusActions({
  cohortId,
  status,
  locale,
  t,
}: {
  cohortId: string;
  status: string;
  locale: string;
  t: Pick<Dictionary, "adminCohorts" | "cancelGroup" | "errors">;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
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
    if (response.ok) router.refresh();
    else setProblem((error as Problem) ?? {});
  }

  const actions = ACTIONS[status] ?? [];
  const over = status === "completed" || status === "cancelled";
  return (
    <div className="flex flex-col gap-3">
      {problem && <Alert tone="error">{adminProblem(t, problem)}</Alert>}
      <div className="flex flex-wrap gap-2">
        {actions.map((act) => (
          <Button
            key={act.to}
            type="button"
            variant={act.to === "open" ? "primary" : "secondary"}
            disabled={busy}
            onClick={() => move(act.to)}
          >
            {a[act.label]}
          </Button>
        ))}
      </div>
      {(status === "draft" || status === "private") && (
        <p className="text-ink-muted max-w-2xl text-sm">{a.privateHint}</p>
      )}
      {!over && <CancelGroup cohortId={cohortId} locale={locale} t={t} />}
    </div>
  );
}
