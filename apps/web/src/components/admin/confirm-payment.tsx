"use client";
/**
 * "Confirm payment" for one order (#114), with a confirmation step that
 * repeats the amount, the student and the code to look for in the transfer
 * note, because confirming enrolls the student and emails the receipt.
 *
 * The page is not reloaded afterwards: a paid order leaves the waiting list, and
 * the success message would leave with it before the admin could read it.
 */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

export function ConfirmPayment({
  orderId,
  question,
  t,
}: {
  orderId: string;
  /** Already-filled question ("Did EGP 4,500 arrive from Mona? …"). */
  question: string;
  t: Pick<Dictionary, "adminOrders" | "errors">;
}) {
  const [step, setStep] = useState<"idle" | "asking" | "busy" | "done">("idle");
  const [problem, setProblem] = useState<Problem | null>(null);

  // Mark paid (idempotent on the server), then show the result in place of the button.
  async function confirm() {
    setStep("busy");
    setProblem(null);
    const { response, error } = await withRefresh(() =>
      api.POST("/admin/orders/{order_id}/mark-paid", { params: { path: { order_id: orderId } } }),
    );
    if (response.ok) {
      setStep("done");
    } else {
      setProblem((error as Problem) ?? {});
      setStep("asking");
    }
  }

  if (step === "done") return <Alert tone="success">{t.adminOrders.confirmed}</Alert>;

  if (step === "idle") {
    return (
      <Button type="button" variant="secondary" onClick={() => setStep("asking")}>
        {t.adminOrders.confirm}
      </Button>
    );
  }

  return (
    <div className="border-ink bg-sun/15 flex flex-col gap-3 rounded-2xl border-2 p-4">
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <p className="font-semibold">{question}</p>
      <div className="flex flex-wrap gap-2">
        <Button type="button" onClick={confirm} disabled={step === "busy"}>
          {t.adminOrders.confirmYes}
        </Button>
        <Button
          type="button"
          variant="ghost"
          onClick={() => setStep("idle")}
          disabled={step === "busy"}
        >
          {t.adminOrders.cancel}
        </Button>
      </div>
    </div>
  );
}
