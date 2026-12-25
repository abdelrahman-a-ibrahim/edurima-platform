"use client";
/** A child asks their guardian, by email, to buy the place or the recorded course (#374). */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { PlaceItem } from "@/lib/checkout-students";

export function AskGuardian({
  item,
  optional,
  t,
}: {
  item: PlaceItem;
  /** The student may also pay alone (from the consent age on). */
  optional: boolean;
  t: Pick<Dictionary, "checkout" | "errors">;
}) {
  const { busy, problem, run } = useAction();
  const [sent, setSent] = useState(false);
  const s = t.checkout.student;

  async function ask() {
    if (await run(() => api.POST("/checkout/ask-guardian", { body: item }))) {
      setSent(true);
    }
  }

  if (sent) return <Alert tone="success">{s.asked}</Alert>;
  return (
    <div className="flex flex-col items-start gap-3">
      <p className="text-ink-muted text-sm">{optional ? s.askOptional : s.askBody}</p>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Button
        type="button"
        variant={optional ? "secondary" : "primary"}
        disabled={busy}
        onClick={ask}
      >
        {s.ask}
      </Button>
    </div>
  );
}
