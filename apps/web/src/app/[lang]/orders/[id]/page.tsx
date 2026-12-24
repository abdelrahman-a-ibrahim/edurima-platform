/**
 * One order's status (#104): the page students land on after checkout and
 * come back to. Shows what was bought and, depending on the order status:
 *
 * - pending: the seat is held until a time; how to pay (InstaPay) or a
 *   button to continue on the payment provider's page (Paymob, later);
 * - paid: welcome, with a link to My learning;
 * - failed / expired: what happened and how to try again;
 * - refunded: a short note.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import type { ReactNode } from "react";
import { Suspense } from "react";

import { AutoRefresh } from "@/components/auto-refresh";
import { type InstapayInstructions, InstapayPanel } from "@/components/checkout/instapay-panel";
import { CheckIcon } from "@/components/icons";
import { ButtonLink } from "@/components/ui/button";
import { LEGAL_EMAIL } from "@/content/legal";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { formatDateTime, formatMoney, interpolate } from "@/lib/format";
import { type Order, getOrder } from "@/lib/orders";
import { requireUser } from "@/lib/session";

type Params = PageProps<"/[lang]/orders/[id]">["params"];

/** Private page: never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return { title: t.checkout.summaryTitle, robots: { index: false } };
}

/** Short order number people can read out to support (end of the id). */
function orderNumber(order: Order): string {
  return order.id.replaceAll("-", "").slice(-8).toUpperCase();
}

/** Title, message and colour for each order status. */
function statusView(order: Order, locale: Locale, t: Dictionary) {
  // A recorded course has no seat or group to talk about (#30); a series has several (#326).
  const own =
    order.item_type === "course"
      ? t.checkout.recorded
      : order.item_type === "series"
        ? t.checkout.series
        : t.checkout;
  const views: Record<string, { title: string; body: string; tone: string; icon: ReactNode }> = {
    pending: {
      title: own.pendingTitle,
      body: order.expires_at
        ? interpolate(own.pendingBody, {
            time: formatDateTime(order.expires_at, locale, "Africa/Cairo"),
          })
        : "",
      tone: "bg-sun text-ink",
      icon: "…",
    },
    paid: {
      title: own.paidTitle,
      body: own.paidBody,
      tone: "bg-success text-white",
      icon: <CheckIcon />,
    },
    failed: {
      title: t.checkout.failedTitle,
      body: t.checkout.failedBody,
      tone: "bg-danger text-white",
      icon: "!",
    },
    expired: {
      title: own.expiredTitle,
      body: own.expiredBody,
      tone: "bg-coral text-white",
      icon: "!",
    },
    refunded: {
      title: t.checkout.refundedTitle,
      body: t.checkout.refundedBody,
      tone: "bg-surface-2 text-ink",
      icon: "↺",
    },
  };
  return views[order.status] ?? views.pending!;
}

/** The page body (the visitor's own order). */
async function OrderView({ params }: { params: Params }) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  await requireUser(locale, `/${locale}/orders/${id}`);

  const [t, result] = await Promise.all([getDictionary(locale), getOrder(id)]);
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) {
    return (
      <div className="border-stroke rounded-3xl border-2 border-dashed p-8">
        <h1 className="font-display text-xl font-bold">{t.checkout.unavailableTitle}</h1>
        <p className="text-ink-muted mt-2">{t.checkout.unavailableBody}</p>
      </div>
    );
  }

  const order = result.data;
  const ar = locale === "ar";
  const view = statusView(order, locale, t);
  const recorded = order.item_type === "course";
  const series = order.item_type === "series";
  const coursePath = order.item
    ? `/${locale}/courses/${series ? "series" : recorded ? "recorded" : "live"}/${order.item.slug}`
    : `/${locale}/courses`;
  const instructions = order.payment?.instructions as InstapayInstructions | undefined;

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      {/* Status headline. */}
      <header className="flex items-start gap-4">
        <span
          aria-hidden
          className={cn(
            "border-ink font-display grid size-12 shrink-0 place-items-center rounded-xl border-2 text-xl font-bold",
            view.tone,
          )}
        >
          {view.icon}
        </span>
        <div>
          <h1 className="font-display text-3xl font-extrabold">{view.title}</h1>
          {view.body && <p className="text-ink-muted mt-1">{view.body}</p>}
        </div>
      </header>

      {/* How to pay, while the order is waiting for money. */}
      {order.status === "pending" && order.provider === "instapay" && instructions && (
        <InstapayPanel
          locale={locale}
          orderId={order.id}
          instructions={instructions}
          customerReference={order.customer_reference}
          proofStatus={order.proof_status ?? null}
          t={t}
        />
      )}
      {/* Turn into "You're in!" by itself once an admin confirms the payment. */}
      {order.status === "pending" && <AutoRefresh seconds={30} note={t.instapay.autoRefresh} />}
      {order.status === "pending" && order.payment?.redirect_url && (
        <ButtonLink href={order.payment.redirect_url}>{t.checkout.continuePayment}</ButtonLink>
      )}

      {/* What was bought and what it cost. */}
      <section className="border-stroke bg-surface rounded-3xl border-2 p-6">
        <h2 className="font-display text-lg font-bold">{t.checkout.summaryTitle}</h2>
        <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
          {order.item && (
            <>
              <dt className="text-ink-muted">
                {series ? t.checkout.series.name : t.checkout.course}
              </dt>
              <dd className="font-semibold">
                {ar ? order.item.course_title_ar : order.item.course_title_en}
              </dd>
              {/* The courses of a series, each with its group. */}
              {series && (
                <>
                  <dt className="text-ink-muted">{t.checkout.series.contents}</dt>
                  <dd>
                    <ul className="flex flex-col gap-2">
                      {order.item.contents?.map((x) => (
                        <li key={x.slug}>
                          <span className="font-semibold">
                            {ar ? x.course_title_ar : x.course_title_en}
                          </span>
                          {x.name_en && (
                            <span className="text-ink-muted block">
                              {ar ? x.name_ar : x.name_en}
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  </dd>
                </>
              )}
              {/* Recorded courses have no group. */}
              {!recorded && !series && (
                <>
                  <dt className="text-ink-muted">{t.checkout.group}</dt>
                  <dd className="font-semibold">{ar ? order.item.name_ar : order.item.name_en}</dd>
                </>
              )}
            </>
          )}
          <dt className="text-ink-muted">{t.checkout.subtotal}</dt>
          <dd>{formatMoney(order.subtotal_minor, order.currency, locale)}</dd>
          {/* Paid before for courses of the series (#327). */}
          {order.credit_minor > 0 && (
            <>
              <dt className="text-ink-muted">{t.checkout.paidBefore}</dt>
              <dd className="text-success">
                −{formatMoney(order.credit_minor, order.currency, locale)}
              </dd>
            </>
          )}
          {order.discount_minor > 0 && (
            <>
              <dt className="text-ink-muted">{t.checkout.discount}</dt>
              <dd className="text-success">
                −{formatMoney(order.discount_minor, order.currency, locale)}
              </dd>
            </>
          )}
          <dt className="font-semibold">{t.checkout.total}</dt>
          <dd className="font-display text-lg font-extrabold">
            {formatMoney(order.amount_minor, order.currency, locale)}
          </dd>
          <dt className="text-ink-muted">{t.checkout.orderNumber}</dt>
          <dd className="font-mono">
            <bdi dir="ltr">{orderNumber(order)}</bdi>
          </dd>
        </dl>
      </section>

      {/* Next step for each status. */}
      <div className="flex flex-wrap gap-3">
        {order.status === "paid" && (
          <ButtonLink
            href={recorded ? `/${locale}/learn/${order.item_id}` : `/${locale}/dashboard`}
          >
            {recorded ? t.checkout.goToCourse : t.checkout.goToLearning}
          </ButtonLink>
        )}
        {(order.status === "failed" || order.status === "expired") && (
          <ButtonLink href={coursePath}>{t.checkout.tryAgain}</ButtonLink>
        )}
        {order.status !== "paid" && (
          <ButtonLink
            href={`mailto:${LEGAL_EMAIL}?subject=${orderNumber(order)}`}
            variant="secondary"
          >
            {t.checkout.contactSupport}
          </ButtonLink>
        )}
        <Link href={coursePath} className="text-accent self-center text-sm font-semibold">
          {series ? t.checkout.series.back : t.checkout.backToCourse}
        </Link>
      </div>
    </div>
  );
}

export default function OrderPage({ params }: PageProps<"/[lang]/orders/[id]">) {
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense
        fallback={<div className="bg-surface-2 mx-auto h-96 max-w-2xl animate-pulse rounded-3xl" />}
      >
        <OrderView params={params} />
      </Suspense>
    </section>
  );
}
