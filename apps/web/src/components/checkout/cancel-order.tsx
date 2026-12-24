"use client";
/**
 * Lets the student cancel an unpaid order and book again, e.g. to pay in another
 * way. Shown only while no payment was started (`can_cancel` from the API, which
 * checks it again). Afterwards it opens the course page.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

type Props = {
  orderId: string;
  /** Page of what was being bought. */
  coursePath: string;
  t: Pick<Dictionary, "checkout" | "errors">;
};

export function CancelOrder({ orderId, coursePath, t }: Props) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  // Ask first: the seat may go to somebody else.
  async function cancel() {
    if (!window.confirm(t.checkout.cancelConfirm)) return;
    setBusy(true);
    setProblem(null);
    try {
      const { error, response } = await withRefresh(() =>
        api.POST("/orders/{order_id}/cancel", { params: { path: { order_id: orderId } } }),
      );
      if (response.ok) {
        router.push(coursePath);
        return;
      }
      setProblem((error as Problem | undefined) ?? {});
      // The order may have changed, e.g. it was paid meanwhile.
      router.refresh();
    } catch {
      // The API can't be reached at all.
      setProblem({ code: "network" });
    }
    setBusy(false);
  }

  return (
    <div className="flex flex-col items-start gap-3">
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <p className="text-ink-muted text-sm">{t.checkout.cancelNote}</p>
      <Button type="button" variant="secondary" onClick={cancel} disabled={busy}>
        {t.checkout.cancel}
      </Button>
    </div>
  );
}
