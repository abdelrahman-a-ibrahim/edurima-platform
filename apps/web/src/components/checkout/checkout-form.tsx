"use client";
/**
 * Checkout form (#104): payment method, optional coupon, terms consent.
 *
 * Submits POST /checkout with an Idempotency-Key that stays the same for this
 * page visit, so a double click or a retry after a network error returns the
 * same order instead of holding a second seat. On success it opens the order
 * page, which shows how to pay, or goes straight to Paymob's page (#101).
 */
import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ReactNode, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { cn } from "@/lib/cn";
import { openPaymentPage } from "@/lib/payment";

type Method = "instapay" | "paymob";

type Props = {
  locale: Locale;
  /** A seat in a group (for the visitor's child, #374), a recorded course (#30), or a series with the chosen groups (#326). `seen_minor`: the price on this page. */
  item:
    | { cohort_id: string; student_id?: string; seen_minor: number }
    | { course_id: string; student_id?: string; seen_minor: number }
    | { series_id: string; cohort_ids: string[] };
  /** Why the form can't be sent yet (e.g. a group is not chosen); shown by the button. */
  blocked?: string;
  /** Whether Paymob (cards, wallets) is switched on (config/features.ts). */
  paymobAvailable: boolean;
  t: Pick<Dictionary, "checkout" | "errors">;
};

/** Split "{terms}"-style placeholders and put links in their place. */
function withLinks(template: string, links: Record<string, ReactNode>): ReactNode[] {
  return template.split(/(\{\w+\})/).map((part, i) => {
    const key = part.match(/^\{(\w+)\}$/)?.[1];
    return key && links[key] ? <span key={i}>{links[key]}</span> : part;
  });
}

export function CheckoutForm({ locale, item, blocked, paymobAvailable, t }: Props) {
  const schema = z.object({
    method: z.enum(["instapay", "paymob"]),
    coupon: z.string().trim().max(40),
    agree: z.literal(true, { message: t.checkout.agreeRequired }),
  });
  type Values = z.input<typeof schema>;

  const router = useRouter();
  // One key per page visit: retries reuse it (see the API's idempotency rules).
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID());
  const [problem, setProblem] = useState<Problem | null>(null);
  const { register, handleSubmit, formState, control, setError } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { method: "instapay", coupon: "" },
  });
  const method = useWatch({ control, name: "method" });

  // Create the order (holds a seat) and go to its page.
  async function onSubmit(values: Values) {
    setProblem(null);
    const { data, error, response } = await withRefresh(() =>
      api.POST("/checkout", {
        params: { header: { "idempotency-key": idempotencyKey } },
        body: {
          cohort_ids: [], // Only a series sends groups.
          ...item,
          provider: values.method,
          // Both methods take Egyptian pounds; USD arrives with Paddle (#31).
          currency: "EGP",
          coupon_code: values.coupon.trim() || null,
        },
      }),
    );
    if (response.ok && data) {
      // The browser can bring this form back as it was. Booking again after this
      // order was cancelled or ended must not return the old order.
      setIdempotencyKey(crypto.randomUUID());
      // Cards and wallets are paid on Paymob's page. If it can't open now, the
      // order page has a button to try again.
      if (
        data.status === "pending" &&
        data.provider === "paymob" &&
        !(await openPaymentPage(data.id, locale))
      ) {
        return;
      }
      router.push(`/${locale}/orders/${data.id}`);
      return;
    }
    const p = (error as Problem) ?? {};
    // A bad coupon belongs next to the coupon field; everything else on top.
    if (p.code === "invalid_coupon") {
      setError("coupon", { message: errorMessage(t, p) });
    } else {
      setProblem(p);
      // Seats may have changed since the page loaded.
      router.refresh();
    }
  }

  // The two payment options, as big selectable cards.
  const options: { value: Method; name: string; body: string; enabled: boolean }[] = [
    {
      value: "instapay",
      name: t.checkout.instapayName,
      body: t.checkout.instapayBody,
      enabled: true,
    },
    {
      value: "paymob",
      name: t.checkout.paymobName,
      body: t.checkout.paymobBody,
      enabled: paymobAvailable,
    },
  ];

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-6" noValidate>
      {problem && (
        <Alert tone="error">
          <p>{errorMessage(t, problem)}</p>
          {problem.code === "already_enrolled" && (
            <Link
              href={`/${locale}/dashboard`}
              className="mt-2 inline-block font-semibold underline"
            >
              {t.checkout.goToLearning}
            </Link>
          )}
          {/* An unpaid order for the same course: pay that one, or let it end. */}
          {problem.code === "unpaid_order" && problem.order_id && (
            <Link
              href={`/${locale}/orders/${problem.order_id}`}
              className="mt-2 inline-block font-semibold underline"
            >
              {t.checkout.openOrder}
            </Link>
          )}
        </Alert>
      )}

      {/* Payment method. */}
      <fieldset className="flex flex-col gap-3">
        <legend className="font-display mb-3 text-lg font-bold">{t.checkout.method}</legend>
        {options.map((o) => (
          <label
            key={o.value}
            className={cn(
              "flex items-start gap-3 rounded-2xl border-2 p-4 transition",
              o.enabled ? "cursor-pointer" : "cursor-not-allowed opacity-60",
              method === o.value
                ? "border-ink bg-surface shadow-[var(--shadow-chunky-sm)]"
                : "border-stroke",
            )}
          >
            <input
              type="radio"
              value={o.value}
              disabled={!o.enabled}
              className="accent-accent mt-1 size-4"
              {...register("method")}
            />
            <span className="flex flex-col gap-1">
              <span className="flex items-center gap-2 font-semibold">
                {o.name}
                {!o.enabled && (
                  <span className="bg-sun text-ink rounded-full px-2 py-0.5 text-[11px] font-bold">
                    {t.checkout.soonTag}
                  </span>
                )}
              </span>
              <span className="text-ink-muted text-sm">{o.body}</span>
            </span>
          </label>
        ))}
      </fieldset>

      {/* Coupon: validated by the server when the order is created. */}
      <Field
        label={t.checkout.coupon}
        hint={t.checkout.couponHint}
        autoComplete="off"
        autoCapitalize="characters"
        dir="ltr"
        className="uppercase"
        error={formState.errors.coupon?.message}
        {...register("coupon")}
      />

      {/* Consent to the terms and refund policy (#24). */}
      <div className="flex flex-col gap-1">
        <label className="flex items-start gap-3 text-sm">
          <input type="checkbox" className="accent-accent mt-0.5 size-4" {...register("agree")} />
          <span>
            {withLinks(t.checkout.agree, {
              terms: (
                <Link
                  href={`/${locale}/legal/terms`}
                  target="_blank"
                  className="text-accent underline"
                >
                  {t.checkout.termsLink}
                </Link>
              ),
              refunds: (
                <Link
                  href={`/${locale}/legal/refunds`}
                  target="_blank"
                  className="text-accent underline"
                >
                  {t.checkout.refundsLink}
                </Link>
              ),
            })}
          </span>
        </label>
        {formState.errors.agree && (
          <p role="alert" className="text-danger text-xs">
            {formState.errors.agree.message}
          </p>
        )}
      </div>

      {blocked && <p className="text-ink-muted text-sm">{blocked}</p>}
      <Button type="submit" disabled={formState.isSubmitting || Boolean(blocked)}>
        {t.checkout.submit}
      </Button>
    </form>
  );
}
