/**
 * The receipt of a paid order (#444), on one sheet to print or save as a PDF.
 * An order without a payment has no receipt. Printing shows the sheet alone
 * (globals.css, `.receipt`).
 */
import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { type ReactNode, Suspense } from "react";

import { PrintButton } from "@/components/certificates/print-button";
import { LEGAL_EMAIL } from "@/content/legal";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { formatDate, formatMoney, interpolate } from "@/lib/format";
import { getOrder, type Order, orderNumber } from "@/lib/orders";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/orders/[id]/receipt">;

/** Private page; the title is also the name of the saved PDF. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang, id } = await params;
  if (!isLocale(lang)) return {};
  const { payments } = await getDictionary(lang);
  return { title: `${payments.receipt} ${orderNumber(id)}`, robots: { index: false } };
}

/** A label with its value under it. */
function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-ink-muted text-sm">{label}</dt>
      <dd className="font-semibold [overflow-wrap:anywhere]">{children}</dd>
    </div>
  );
}

/** One line of money, the amount at the end. */
function Line({ label, amount, strong }: { label: string; amount: string; strong?: boolean }) {
  return (
    <div className={strong ? "flex justify-between gap-6 font-bold" : "flex justify-between gap-6"}>
      <dt className={strong ? undefined : "text-ink-muted"}>{label}</dt>
      <dd className="tabular-nums">{amount}</dd>
    </div>
  );
}

function Sheet({
  order,
  payer,
  locale,
  t,
}: {
  order: Order;
  payer: string;
  locale: Locale;
  t: Dictionary;
}) {
  const p = t.payments;
  const ar = locale === "ar";
  const money = (minor: number) => formatMoney(minor, order.currency, locale);
  const day = (value: string) => formatDate(value, locale, "Africa/Cairo");
  // A series lists its courses; anything else is one item.
  const items = order.item
    ? order.item.contents?.length
      ? order.item.contents
      : [order.item]
    : [];
  const refunds = order.refunds ?? [];
  const refunded = order.refunded_minor ?? 0;
  return (
    <article className="receipt border-stroke rounded-3xl border-2 p-6 sm:p-10 print:rounded-none print:border-0 print:p-0">
      <header className="border-stroke flex flex-wrap items-center justify-between gap-4 border-b-2 pb-6">
        {/* The logo is never mirrored or translated. */}
        <div dir="ltr" className="flex items-center gap-2">
          <Image src="/brand/logo.svg" alt="" width={39} height={46} loading="eager" />
          <Image src="/brand/wordmark.svg" alt="Edurima" width={135} height={29} loading="eager" />
        </div>
        <h1 className="font-display text-3xl font-extrabold">{p.receipt}</h1>
      </header>

      <dl className="mt-6 grid gap-x-6 gap-y-4 sm:grid-cols-2 print:grid-cols-2">
        <Fact label={t.checkout.orderNumber}>
          <bdi dir="ltr" className="font-mono">
            {orderNumber(order.id)}
          </bdi>
        </Fact>
        <Fact label={p.paidOn}>{day(order.paid_at!)}</Fact>
        <Fact label={p.paidBy}>
          <bdi>{payer}</bdi>
        </Fact>
        <Fact label={p.method}>
          {p.methods[order.provider as keyof typeof p.methods] ?? order.provider}
        </Fact>
        {order.student_name && (
          <Fact label={p.student}>
            <bdi>{order.student_name}</bdi>
          </Fact>
        )}
      </dl>

      {/* What was bought. */}
      <section className="border-stroke mt-8 border-t-2 pt-6">
        <h2 className="text-ink-muted text-sm">{p.item}</h2>
        {order.item && order.item_type === "series" && (
          <p className="mt-1 font-semibold">
            {t.checkout.series.name}: {ar ? order.item.course_title_ar : order.item.course_title_en}
          </p>
        )}
        <ul className="mt-1 flex flex-col gap-2">
          {items.map((x) => (
            <li key={x.item_id ?? x.slug}>
              <span className="font-semibold">{ar ? x.course_title_ar : x.course_title_en}</span>
              {x.name_en && (
                <span className="text-ink-muted block text-sm">{ar ? x.name_ar : x.name_en}</span>
              )}
            </li>
          ))}
        </ul>
      </section>

      {/* The sums: the same numbers as the order's page. */}
      <dl className="border-stroke mt-6 flex flex-col gap-2 border-t-2 pt-6">
        <Line label={t.checkout.subtotal} amount={money(order.subtotal_minor)} />
        {order.credit_minor > 0 && (
          <Line label={t.checkout.paidBefore} amount={`−${money(order.credit_minor)}`} />
        )}
        {order.discount_minor > 0 && (
          <Line label={t.checkout.discount} amount={`−${money(order.discount_minor)}`} />
        )}
        <Line label={p.paid} amount={money(order.amount_minor)} strong />
        {refunds.map((r, i) => (
          <Line
            key={i}
            label={interpolate(p.refundedOn, { date: day(r.created_at) })}
            amount={`−${money(r.amount_minor)}`}
          />
        ))}
        {refunded > 0 && (
          <Line label={p.kept} amount={money(order.amount_minor - refunded)} strong />
        )}
      </dl>

      <footer className="text-ink-muted border-stroke mt-8 flex flex-wrap justify-between gap-2 border-t-2 pt-4 text-sm">
        <p>{p.note}</p>
        <p dir="ltr">www.edurima.com · {LEGAL_EMAIL}</p>
      </footer>
    </article>
  );
}

/** The sheet with its buttons (request-time data). */
async function Receipt({ params }: Props) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  const user = await requireUser(lang, `/${lang}/orders/${id}/receipt`);
  const [t, found] = await Promise.all([getDictionary(lang), getOrder(id)]);
  const p = t.payments;
  if (!found.ok && found.reason === "missing") notFound();
  if (!found.ok) return <p className="text-ink-muted">{p.unavailable}</p>;
  // Never paid: there is nothing to confirm.
  if (!found.data.paid_at) notFound();
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4 print:hidden">
        <div>
          <Link href={`/${lang}/orders/${id}`} className="text-accent text-sm font-semibold">
            {p.backToOrder}
          </Link>
          <p className="text-ink-muted mt-1 text-sm">{p.receiptHint}</p>
        </div>
        <PrintButton label={p.print} />
      </div>
      <Sheet order={found.data} payer={user.full_name} locale={lang} t={t} />
    </div>
  );
}

export default function ReceiptPage(props: Props) {
  return (
    <section className="mx-auto w-full max-w-3xl px-4 py-12 print:max-w-none print:p-0">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Receipt {...props} />
      </Suspense>
    </section>
  );
}
