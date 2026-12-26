"use client";
/**
 * Sends failed emails again (#488): one from a person's page, or all of a list.
 * The API skips what another admin sent meanwhile, and what is too late.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

export function RetryEmails({
  ids,
  label,
  t,
}: {
  ids: string[];
  label: string;
  t: Pick<Dictionary, "adminEmails" | "errors">;
}) {
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [done, setDone] = useState<string | null>(null);

  async function send() {
    const answer = await run(() => api.POST("/admin/emails/retry", { body: { ids } }));
    if (!answer?.data) return;
    setDone(answer.data.count > 0 ? t.adminEmails.queued : t.adminEmails.nothing);
    router.refresh();
  }

  if (done) {
    return (
      <p role="status" className="text-sm font-semibold">
        {done}
      </p>
    );
  }
  return (
    <div className="flex flex-col items-start gap-2">
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Button type="button" variant="secondary" disabled={busy} onClick={send}>
        {label}
      </Button>
    </div>
  );
}
