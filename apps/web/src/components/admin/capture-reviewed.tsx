"use client";
/** "Reviewed": takes an account off the capture list (#169); audited by the API. */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

export function CaptureReviewed({
  userId,
  t,
}: {
  userId: string;
  t: Pick<Dictionary, "adminProtection" | "errors">;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  async function done() {
    setBusy(true);
    setProblem(null);
    const { response, error } = await withRefresh(() =>
      api.POST("/admin/capture-reviews/{user_id}/done", { params: { path: { user_id: userId } } }),
    );
    setBusy(false);
    // Gone from the list, also when another admin was faster (404).
    if (response.ok || response.status === 404) router.refresh();
    else setProblem((error as Problem) ?? {});
  }

  return (
    <div className="flex flex-col gap-2">
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Button type="button" variant="secondary" disabled={busy} onClick={done}>
        {t.adminProtection.done}
      </Button>
    </div>
  );
}
