"use client";
/**
 * Asking for a refund from the order's page (#487): the policy for this order,
 * a reason, and the state of the last request. The student can take it back.
 */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, type ReactNode, useState } from "react";

import { TextArea } from "@/components/admin/textarea";
import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatDateTime, formatMoney, interpolate } from "@/lib/format";

import { RefundPolicyLines } from "./refund-policy-lines";

type View = components["schemas"]["OrderRefundViewOut"];

export function RefundRequest({
  orderId,
  view,
  names,
  currency,
  locale,
  t,
}: {
  orderId: string;
  view: View;
  /** Titles of the order's courses, by item id. */
  names: Record<string, string>;
  currency: string;
  locale: Locale;
  t: Pick<Dictionary, "refundRequest" | "errors">;
}) {
  const r = t.refundRequest;
  const { request, policy } = view;
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const { busy, problem, run } = useAction();
  const path = { params: { path: { order_id: orderId } } };
  const when = (value: string) => formatDateTime(value, locale, "Africa/Cairo");

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const reason = String(new FormData(event.currentTarget).get("reason")).trim();
    const sent = await run(() =>
      api.POST("/orders/{order_id}/refund-request", { ...path, body: { reason } }),
    );
    if (sent) setOpen(false);
    // Also after a refusal: the order may have changed meanwhile.
    router.refresh();
  }

  async function takeBack() {
    await run(() => api.DELETE("/orders/{order_id}/refund-request", path));
    router.refresh();
  }

  // What became of the last request; one that was paid back shows on the order itself.
  let last: ReactNode = null;
  if (request?.status === "open") {
    last = (
      <>
        <p className="font-semibold">
          {interpolate(r.openTitle, { when: when(request.created_at) })}
        </p>
        <p className="text-ink-muted text-sm">{r.openBody}</p>
      </>
    );
  } else if (request?.status === "declined") {
    last = (
      <>
        <p className="font-semibold">
          {interpolate(r.declinedTitle, { when: when(request.answered_at ?? request.created_at) })}
        </p>
        <p dir="auto" className="text-sm whitespace-pre-line">
          {request.answer}
        </p>
      </>
    );
  }
  if (!last && !view.can_ask) return null;

  return (
    <section
      aria-labelledby="refund-title"
      className="border-stroke bg-surface flex flex-col gap-4 rounded-3xl border-2 p-6"
    >
      <h2 id="refund-title" className="font-display text-lg font-bold">
        {r.title}
      </h2>
      {last && <div className="bg-surface-2 flex flex-col gap-1 rounded-2xl p-4">{last}</div>}
      {view.can_ask && policy && (
        <>
          <div className="flex flex-col gap-2">
            <RefundPolicyLines policy={policy} names={names} locale={locale} t={r} />
            <p className="text-sm">
              {policy.inside === "none"
                ? r.byHand
                : interpolate(r.promise, {
                    amount: formatMoney(policy.amount_minor, currency, locale),
                  })}{" "}
              <Link href={`/${locale}/legal/refunds`} className="text-accent underline">
                {r.policyLink}
              </Link>
            </p>
          </div>
          {!open && (
            <Button
              type="button"
              variant="secondary"
              className="self-start"
              onClick={() => setOpen(true)}
            >
              {r.ask}
            </Button>
          )}
        </>
      )}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {view.can_ask && open && (
        <form method="post" onSubmit={send} className="flex flex-col gap-3">
          <TextArea
            name="reason"
            label={r.reason}
            hint={r.reasonHint}
            required
            minLength={5}
            maxLength={1000}
            rows={4}
            dir="auto"
          />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={busy}>
              {r.send}
            </Button>
            <Button type="button" variant="ghost" disabled={busy} onClick={() => setOpen(false)}>
              {r.cancel}
            </Button>
          </div>
        </form>
      )}
      {request?.status === "open" && (
        <Button
          type="button"
          variant="secondary"
          className="self-start"
          disabled={busy}
          onClick={takeBack}
        >
          {r.withdraw}
        </Button>
      )}
    </section>
  );
}
