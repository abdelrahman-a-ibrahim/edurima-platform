"use client";
/**
 * A student asked for a refund (#487): why, what the policy said when they asked,
 * and the way to decline. Recording the refund below is the other answer.
 */
import { type FormEvent, type ReactNode, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

import { TextArea } from "./textarea";

export function RefundAsked({
  orderId,
  asked,
  reason,
  promise,
  children,
  t,
}: {
  orderId: string;
  /** "Asked on …", ready to show. */
  asked: string;
  reason: string;
  /** What the policy promises for this order, in words. */
  promise: string;
  /** The policy for each course. */
  children: ReactNode;
  t: Pick<Dictionary, "adminOrders" | "errors">;
}) {
  const a = t.adminOrders;
  const [step, setStep] = useState<"idle" | "open" | "done">("idle");
  const { busy, problem, run } = useAction();

  async function decline(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const answer = String(new FormData(event.currentTarget).get("answer")).trim();
    const done = await run(() =>
      api.POST("/admin/orders/{order_id}/refund-request/decline", {
        params: { path: { order_id: orderId } },
        body: { answer },
      }),
    );
    // The page isn't reloaded, so the result stays readable (like ``RefundOrder``).
    if (done) setStep("done");
  }

  if (step === "done") return <Alert tone="success">{a.askedDeclined}</Alert>;
  return (
    <section className="border-ink bg-surface-2 mt-4 flex flex-col gap-3 rounded-2xl border-2 p-4">
      <h3 className="font-semibold">{asked}</h3>
      <p dir="auto" className="text-sm whitespace-pre-line">
        {reason}
      </p>
      <div className="border-stroke flex flex-col gap-2 border-t-2 pt-3">
        <h4 className="text-sm font-semibold">{a.askedPolicy}</h4>
        {children}
        <p className="text-sm font-semibold">{promise}</p>
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {step === "idle" ? (
        <Button
          type="button"
          variant="secondary"
          className="self-start"
          onClick={() => setStep("open")}
        >
          {a.askedDecline}
        </Button>
      ) : (
        <form method="post" onSubmit={decline} className="flex flex-col gap-3">
          <TextArea
            name="answer"
            label={a.askedAnswer}
            hint={a.askedAnswerHint}
            required
            minLength={5}
            maxLength={1000}
            rows={3}
            dir="auto"
          />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={busy}>
              {a.askedDeclineYes}
            </Button>
            <Button type="button" variant="ghost" disabled={busy} onClick={() => setStep("idle")}>
              {a.cancel}
            </Button>
          </div>
        </form>
      )}
    </section>
  );
}
