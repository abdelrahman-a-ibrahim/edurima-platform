"use client";
/**
 * "Record a refund" for one paid order (#421). The admin sends the money back
 * first (bank app or provider); this form records it and closes the chosen courses.
 *
 * Every course is chosen at first, because most refunds return everything. The
 * page is not reloaded afterwards, so the result stays readable (like
 * ``ConfirmPayment``).
 */
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { RefundReason } from "@/lib/admin";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { formatMoney, interpolate } from "@/lib/format";
import { toMinor } from "@/lib/money";

import { Select } from "./select";

const REASONS: RefundReason[] = ["window", "not_delivered", "goodwill", "other"];

export function RefundOrder({
  orderId,
  leftMinor,
  currency,
  courses,
  reason = "window",
  suggest = true,
  promise,
  locale,
  t,
}: {
  orderId: string;
  /** What is left of the payment. */
  leftMinor: number;
  currency: string;
  /** The groups and recorded courses of the order that are still open. */
  courses: { id: string; name: string }[];
  /** The reason chosen at first. */
  reason?: RefundReason;
  /** Fill in everything that is left; false when only a part is due. */
  suggest?: boolean;
  /** What the policy promises for a request (#487): that amount, for these courses. */
  promise?: { amountMinor: number; courses: string[] };
  locale: string;
  t: Pick<Dictionary, "adminOrders" | "errors">;
}) {
  const a = t.adminOrders;
  const [step, setStep] = useState<"idle" | "open" | "busy" | "done">("idle");
  const [error, setError] = useState<string | null>(null);
  const [closing, setClosing] = useState(
    () => new Set(promise?.courses ?? courses.map((c) => c.id)),
  );
  // The same key for every retry of this form, so a lost answer can't refund twice.
  const [key] = useState(() => crypto.randomUUID());
  const max = formatMoney(leftMinor, currency, locale);

  function toggle(id: string) {
    setClosing((now) => {
      const next = new Set(now);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const amount = toMinor(String(form.get("amount")));
    // Say what is wrong before asking the server.
    if (amount === null || amount > leftMinor)
      return setError(interpolate(a.refundInvalid, { max }));
    if (amount === 0 && closing.size === 0) return setError(a.refundNothing);
    setStep("busy");
    setError(null);
    const { response, error: problem } = await withRefresh(() =>
      api.POST("/admin/orders/{order_id}/refund", {
        params: { path: { order_id: orderId }, header: { "idempotency-key": key } },
        body: {
          amount_minor: amount,
          reason: String(form.get("reason")) as RefundReason,
          reference: String(form.get("reference")).trim() || null,
          item_ids: [...closing],
        },
      }),
    );
    if (response.ok) return setStep("done");
    setError(errorMessage(t, (problem as Problem) ?? {}));
    setStep("open");
  }

  if (step === "done") return <Alert tone="success">{a.refundDone}</Alert>;
  if (step === "idle") {
    return (
      <Button type="button" variant="ghost" onClick={() => setStep("open")}>
        {a.refund}
      </Button>
    );
  }

  return (
    <form
      onSubmit={save}
      noValidate
      className="border-ink bg-sun/15 flex flex-col gap-4 rounded-2xl border-2 p-4"
    >
      <div>
        <h3 className="font-semibold">{a.refundTitle}</h3>
        <p className="mt-1 text-sm">{a.refundBody}</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={interpolate(a.refundAmount, { currency })}
          hint={interpolate(a.refundAmountHint, { max })}
          name="amount"
          inputMode="decimal"
          dir="ltr"
          autoComplete="off"
          defaultValue={suggest ? String((promise?.amountMinor ?? leftMinor) / 100) : ""}
        />
        <Select label={a.refundReason} name="reason" defaultValue={reason}>
          {REASONS.map((x) => (
            <option key={x} value={x}>
              {a.refundReasons[x]}
            </option>
          ))}
        </Select>
        <Field
          label={a.refundReference}
          name="reference"
          maxLength={120}
          dir="ltr"
          autoComplete="off"
        />
      </div>
      {/* Nothing to close when every course was returned before. */}
      {courses.length > 0 && (
        <fieldset className="flex flex-col gap-2">
          <legend className="text-sm font-semibold">{a.refundClose}</legend>
          <p className="text-ink-muted text-sm">{a.refundCloseHint}</p>
          {courses.map((course) => (
            <label key={course.id} className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                className="mt-1"
                checked={closing.has(course.id)}
                onChange={() => toggle(course.id)}
              />
              <span>{course.name}</span>
            </label>
          ))}
        </fieldset>
      )}
      {error && <Alert tone="error">{error}</Alert>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={step === "busy"}>
          {a.refundSave}
        </Button>
        <Button
          type="button"
          variant="ghost"
          onClick={() => setStep("idle")}
          disabled={step === "busy"}
        >
          {a.cancel}
        </Button>
      </div>
    </form>
  );
}
