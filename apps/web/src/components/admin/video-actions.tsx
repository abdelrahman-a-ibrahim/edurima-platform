"use client";
/** Retry and delete buttons of one video (#13), and a refresh while videos are being processed. */
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

const REFRESH_MS = 10_000;

/** Reload the list while something is still changing (rendered only then). */
export function VideoRefresh() {
  const router = useRouter();
  useEffect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") router.refresh();
    }, REFRESH_MS);
    return () => clearInterval(timer);
  }, [router]);
  return null;
}

export function VideoActions({
  id,
  canRetry,
  t,
}: {
  id: string;
  canRetry: boolean;
  t: Pick<Dictionary, "adminVideos" | "errors">;
}) {
  const router = useRouter();
  const a = t.adminVideos;
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const path = { params: { path: { video_id: id } } };

  /** Run one action, then reload the list or say what went wrong. */
  async function run(action: () => Promise<{ response: Response; error?: unknown }>) {
    setBusy(true);
    setProblem(null);
    const { response, error } = await withRefresh(action);
    setBusy(false);
    setConfirming(false);
    if (response.ok) router.refresh();
    else setProblem((error as Problem) ?? {});
  }

  return (
    <div className="flex flex-col gap-2">
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <div className="flex flex-wrap items-center gap-2">
        {confirming ? (
          <>
            <span className="text-sm">{a.deleteConfirm}</span>
            <Button
              type="button"
              disabled={busy}
              onClick={() => run(() => api.DELETE("/admin/videos/{video_id}", path))}
            >
              {a.yes}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setConfirming(false)}>
              {a.no}
            </Button>
          </>
        ) : (
          <>
            {canRetry && (
              <Button
                type="button"
                variant="secondary"
                disabled={busy}
                onClick={() => run(() => api.POST("/admin/videos/{video_id}/retry", path))}
              >
                {a.retry}
              </Button>
            )}
            <Button
              type="button"
              variant="ghost"
              className="text-danger"
              onClick={() => setConfirming(true)}
            >
              {a.delete}
            </Button>
          </>
        )}
      </div>
    </div>
  );
}
