/** "My payments" (#444): every order the visitor pays or paid, newest first. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ButtonLink } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { formatDate, formatMoney, interpolate } from "@/lib/format";
import { getMyOrders, type MyOrder } from "@/lib/orders";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/orders">;

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).payments.title, robots: { index: false } };
}

/** One order; the whole card opens it. */
function OrderCard({ order, locale, t }: { order: MyOrder; locale: Locale; t: Dictionary }) {
  const p = t.payments;
  const ar = locale === "ar";
  // A payer who let the hold end has "pending" for a moment, until the worker sees it.
  const status = order.status as keyof typeof p.status;
  const group = order.item && (ar ? order.item.name_ar : order.item.name_en);
  return (
    <li className="border-stroke bg-surface hover:border-ink relative flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-2xl border-2 p-4">
      <div className="min-w-0">
        <Link
          href={`/${locale}/orders/${order.id}`}
          className="font-semibold [overflow-wrap:anywhere] after:absolute after:inset-0"
        >
          {order.item
            ? ar
              ? order.item.course_title_ar
              : order.item.course_title_en
            : interpolate(p.order, { n: order.order_number })}
        </Link>
        {group && <p className="text-ink-muted text-sm">{group}</p>}
        {/* A guardian's order: which child it is for. */}
        {order.student_name && (
          <p className="text-ink-muted text-sm">
            <bdi>{interpolate(p.for, { name: order.student_name })}</bdi>
          </p>
        )}
        <p className="text-ink-muted text-sm">
          {formatDate(order.paid_at ?? order.created_at, locale, "Africa/Cairo")} ·{" "}
          <bdi dir="ltr" className="font-mono">
            {order.order_number}
          </bdi>
        </p>
      </div>
      <div className="flex flex-col gap-1 sm:items-end">
        <span className="font-display font-extrabold">
          {formatMoney(order.amount_minor, order.currency, locale)}
        </span>
        <span
          className={cn(
            "text-sm font-semibold",
            status === "paid"
              ? "text-success"
              : status === "pending"
                ? "bg-sun/25 rounded-full px-2.5"
                : "text-ink-muted",
          )}
        >
          {p.status[status] ?? order.status}
        </span>
        {order.refunded_minor > 0 && (
          <span className="text-ink-muted text-sm">
            {interpolate(p.gaveBack, {
              amount: formatMoney(order.refunded_minor, order.currency, locale),
            })}
          </span>
        )}
      </div>
    </li>
  );
}

/** One page of the list (request-time data). */
async function Payments({ params, searchParams }: Props) {
  await connection();
  const { lang } = await params;
  const { before } = await searchParams;
  if (!isLocale(lang)) notFound();
  await requireUser(lang, `/${lang}/orders`);
  const [t, found] = await Promise.all([
    getDictionary(lang),
    getMyOrders(typeof before === "string" ? before : undefined),
  ]);
  const p = t.payments;
  if (!found.ok && found.reason === "missing") notFound();
  if (!found.ok) return <p className="text-ink-muted">{p.unavailable}</p>;
  const { orders, more } = found.data;
  if (orders.length === 0) {
    return (
      <div className="border-stroke flex flex-col items-start gap-4 rounded-3xl border-2 border-dashed p-8">
        <p className="text-ink-muted">{p.empty}</p>
        <ButtonLink href={`/${lang}/courses`}>{p.browse}</ButtonLink>
      </div>
    );
  }
  return (
    <>
      <ul className="flex flex-col gap-3">
        {orders.map((order) => (
          <OrderCard key={order.id} order={order} locale={lang} t={t} />
        ))}
      </ul>
      {more && (
        <Link
          href={`/${lang}/orders?before=${orders.at(-1)!.id}`}
          className="text-accent mt-6 inline-block font-semibold"
        >
          {p.older}
        </Link>
      )}
    </>
  );
}

export default async function PaymentsPage(props: Props) {
  const { lang } = await props.params;
  if (!isLocale(lang)) notFound();
  const { payments: p } = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-3xl px-4 py-12">
      <h1 className="font-display text-4xl font-extrabold">{p.title}</h1>
      <p className="text-ink-muted mt-2 mb-8">{p.body}</p>
      <Suspense fallback={<div className="bg-surface-2 h-64 animate-pulse rounded-3xl" />}>
        <Payments {...props} />
      </Suspense>
    </section>
  );
}
