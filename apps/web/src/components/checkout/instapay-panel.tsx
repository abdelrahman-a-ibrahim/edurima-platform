/**
 * How to pay a pending InstaPay order (#104, #106): four numbered steps with
 * the address, exact amount and reference code (each with a Copy button for
 * pasting into the banking app), then the form for the transaction reference.
 */
import type { ReactNode } from "react";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { formatMoney, formatNumber, interpolate, plainAmount } from "@/lib/format";

import { CopyButton } from "./copy-button";
import { ProofUpload } from "./proof-upload";
import { ReferenceForm } from "./reference-form";

/** The instructions object the API returns for InstaPay orders. */
export type InstapayInstructions = {
  pay_to: string;
  /** The name the bank app shows for that address, once an admin set it (#484). */
  holder?: string | null;
  amount_minor: number;
  currency: string;
  reference_code: string;
};

type Props = {
  locale: Locale;
  orderId: string;
  instructions: InstapayInstructions;
  /** Reference the student already sent, if any. */
  customerReference: string | null;
  /** Scan status of the screenshot they sent, if any (#152). */
  proofStatus: string | null;
  t: Pick<Dictionary, "checkout" | "instapay" | "errors">;
};

export function InstapayPanel({
  locale,
  orderId,
  instructions,
  customerReference,
  proofStatus,
  t,
}: Props) {
  // One value to copy, shown big and isolated left-to-right inside RTL text.
  const copyRow = (label: string, shown: string, value: string) => (
    <div className="border-stroke bg-page mt-3 flex items-center justify-between gap-3 rounded-xl border-2 px-4 py-3">
      <div className="flex min-w-0 flex-col">
        <span className="text-ink-muted text-xs">{label}</span>
        <bdi dir="ltr" className="font-display text-lg font-bold break-all">
          {shown}
        </bdi>
      </div>
      <CopyButton
        value={value}
        label={interpolate(t.instapay.copyLabel, { label })}
        copyText={t.instapay.copy}
        copiedText={t.instapay.copied}
      />
    </div>
  );

  const steps: { text: string; extra?: ReactNode }[] = [
    { text: t.instapay.step1 },
    {
      text: t.instapay.step2,
      extra: (
        <>
          {copyRow(t.checkout.instapayTo, instructions.pay_to, instructions.pay_to)}
          {instructions.holder && (
            <p className="text-ink-muted mt-2 text-sm">
              {t.instapay.holder}{" "}
              <bdi className="text-ink font-semibold">{instructions.holder}</bdi>
            </p>
          )}
          {copyRow(
            t.checkout.instapayAmount,
            formatMoney(instructions.amount_minor, instructions.currency, locale),
            plainAmount(instructions.amount_minor),
          )}
        </>
      ),
    },
    {
      text: t.instapay.step3,
      extra: copyRow(
        t.checkout.instapayCode,
        instructions.reference_code,
        instructions.reference_code,
      ),
    },
    {
      text: t.instapay.step4,
      extra: (
        <div className="mt-3">
          <ReferenceForm
            orderId={orderId}
            current={customerReference}
            t={{ instapay: t.instapay, errors: t.errors }}
          />
          <ProofUpload orderId={orderId} status={proofStatus} t={{ instapay: t.instapay }} />
        </div>
      ),
    },
  ];

  return (
    <section className="border-ink bg-surface rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)]">
      <h2 className="font-display text-xl font-bold">{t.instapay.stepsTitle}</h2>
      <ol className="mt-5 flex flex-col gap-6">
        {steps.map((s, i) => (
          <li key={i} className="flex gap-4">
            {/* Step number as a small brand block. */}
            <span className="border-ink bg-accent font-display grid size-8 shrink-0 place-items-center rounded-lg border-2 text-sm font-bold text-white">
              {formatNumber(i + 1, locale)}
            </span>
            <div className="min-w-0 flex-1">
              <p className="pt-1 font-semibold">{s.text}</p>
              {s.extra}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
