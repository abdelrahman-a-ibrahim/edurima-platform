/**
 * How to pay a pending InstaPay order: where to send, the exact amount and
 * the reference code to write in the transfer note (#104, expanded in #106).
 */
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { formatMoney } from "@/lib/format";

/** The instructions object the API returns for InstaPay orders. */
export type InstapayInstructions = {
  pay_to: string;
  amount_minor: number;
  currency: string;
  reference_code: string;
};

export function InstapayPanel({
  locale,
  instructions,
  t,
}: {
  locale: Locale;
  instructions: InstapayInstructions;
  t: Pick<Dictionary, "checkout">;
}) {
  const rows = [
    { label: t.checkout.instapayTo, value: instructions.pay_to },
    {
      label: t.checkout.instapayAmount,
      value: formatMoney(instructions.amount_minor, instructions.currency, locale),
    },
    { label: t.checkout.instapayCode, value: instructions.reference_code },
  ];
  return (
    <section className="border-ink bg-surface rounded-3xl border-2 p-6">
      <h2 className="font-display text-lg font-bold">{t.checkout.payTitle}</h2>
      <dl className="mt-4 flex flex-col gap-3">
        {rows.map((r) => (
          <div key={r.label} className="flex flex-col gap-0.5">
            <dt className="text-ink-muted text-sm">{r.label}</dt>
            <dd className="font-display text-xl font-bold">
              <bdi dir="ltr">{r.value}</bdi>
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
