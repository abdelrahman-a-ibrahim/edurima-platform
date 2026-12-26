/**
 * One order's status (#104): the page students land on after checkout and
 * come back to. Shows what was bought and, depending on the order status:
 *
 * - pending: the seat is held until a time; how to pay (InstaPay) or a
 *   button to continue on the payment provider's page (Paymob, #101). Paymob
 *   sends the student back here, often before it tells our API about the
 *   payment, so the page says "confirming" until the API knows;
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
import { CancelOrder } from "@/components/checkout/cancel-order";
import { type InstapayInstructions, InstapayPanel } from "@/components/checkout/instapay-panel";
import { PayButton } from "@/components/checkout/pay-button";
import { RefundRequest } from "@/components/checkout/refund-request";
import { Alert } from "@/components/forms/alert";
import { CheckIcon } from "@/components/icons";
import { ButtonLink } from "@/components/ui/button";
import { LEGAL_EMAIL } from "@/content/legal";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { formatDateTime, formatMoney, interpolate } from "@/lib/format";
import { type Order, getOrder, getRefundView, orderNumber } from "@/lib/orders";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/orders/[id]">;
type Params = Props["params"];

/** Private page: never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return { title: t.checkout.summaryTitle, robots: { index: false } };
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
      body:
        order.item_type === "course" && order.student_name
          ? interpolate(t.checkout.recorded.paidForChild, { name: order.student_name })
          : own.paidBody,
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
async function OrderView({ params, searchParams }: Pick<Props, "params" | "searchParams">) {
  await connection();
  const { lang, id } = await params;
  const { success } = await searchParams;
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
  const hosted = order.status === "pending" && order.provider === "paymob";
  // Only a hint from Paymob's redirect, which anyone can type: it hides the pay
  // button for the moment. Access comes from the signed webhook (#102).
  const paidOnPaymob = order.provider === "paymob" && success === "true";
  const confirming = hosted && paidOnPaymob;
  // The hold ended and the news still didn't come: we ask Paymob ourselves (#103).
  const late = order.status === "expired" && paidOnPaymob;
  const view =
    confirming || late
      ? {
          ...statusView(order, locale, t),
          title: t.checkout.confirmingTitle,
          body: late ? t.checkout.confirmingLate : t.checkout.confirmingBody,
        }
      : statusView(order, locale, t);
  const recorded = order.item_type === "course";
  const series = order.item_type === "series";
  const refunded = order.refunded_minor ?? 0;
  // Asking for the money back (#487); without an answer the page shows without it.
  const refund = order.status === "paid" ? await getRefundView(order.id) : null;
  const titles = Object.fromEntries(
    (order.item?.contents ?? []).map((x) => [
      x.item_id,
      ar ? x.course_title_ar : x.course_title_en,
    ]),
  );
  // A guardian's order: the course is in the child's account, not in this one (#403).
  const forChild = recorded && Boolean(order.student_name);
  const youngPage = recorded && order.item?.young;
  const coursePath = order.item
    ? youngPage
      ? `/${locale}/nextgen/courses/${order.item.slug}`
      : `/${locale}/courses/${series ? "series" : recorded ? "recorded" : "live"}/${order.item.slug}`
    : `/${locale}/courses`;
  const instructions = order.payment?.instructions as InstapayInstructions | undefined;

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <Link href={`/${locale}/orders`} className="text-accent text-sm font-semibold">
        {t.payments.title}
      </Link>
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
      {/* Paid on Paymob's page; a declined card can be tried again there. */}
      {hosted && success === "false" && <Alert tone="error">{t.checkout.declined}</Alert>}
      {hosted && !confirming && <PayButton locale={locale} orderId={order.id} t={t} />}
      {/* Turn into "You're in!" by itself once the payment is confirmed: by an admin
          (InstaPay) or, within seconds, by Paymob. */}
      {(order.status === "pending" || late) && (
        <AutoRefresh seconds={confirming ? 5 : 30} note={t.instapay.autoRefresh} />
      )}

      {/* What was bought and what it cost. */}
      <section className="border-stroke bg-surface rounded-3xl border-2 p-6">
        <h2 className="font-display text-lg font-bold">{t.checkout.summaryTitle}</h2>
        <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
          {/* A guardian's order: which child it is for (#374). */}
          {order.student_name && (
            <>
              <dt className="text-ink-muted">{t.checkout.student.label}</dt>
              <dd className="font-semibold">
                <bdi>{order.student_name}</bdi>
              </dd>
            </>
          )}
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
                          {/* Given back on its own (#421). */}
                          {x.item_id && order.returned_item_ids?.includes(x.item_id) && (
                            <span className="text-ink-muted block">{t.checkout.closedCourse}</span>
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
          {/* Given back so far (#421). */}
          {refunded > 0 && (
            <>
              <dt className="text-ink-muted">{t.checkout.refundedAmount}</dt>
              <dd>{formatMoney(refunded, order.currency, locale)}</dd>
            </>
          )}
          <dt className="text-ink-muted">{t.checkout.orderNumber}</dt>
          <dd className="font-mono">
            <bdi dir="ltr">{orderNumber(order.id)}</bdi>
          </dd>
        </dl>
      </section>

      {/* Another payment method or group: end this order and book again. */}
      {order.can_cancel && <CancelOrder orderId={order.id} coursePath={coursePath} t={t} />}

      {refund && (
        <RefundRequest
          orderId={order.id}
          view={refund}
          names={titles}
          currency={order.currency}
          locale={locale}
          t={{ refundRequest: t.refundRequest, errors: t.errors }}
        />
      )}

      {/* Next step for each status. */}
      <div className="flex flex-wrap gap-3">
        {order.status === "paid" && (
          <ButtonLink
            href={
              forChild
                ? `/${locale}/family`
                : recorded
                  ? `/${locale}/learn/${order.item_id}`
                  : `/${locale}/dashboard`
            }
          >
            {forChild
              ? t.checkout.goToFamily
              : recorded
                ? t.checkout.goToCourse
                : t.checkout.goToLearning}
          </ButtonLink>
        )}
        {/* To print or save, for example for an employer (#444). */}
        {order.paid_at && (
          <ButtonLink href={`/${locale}/orders/${order.id}/receipt`} variant="secondary">
            {t.payments.receipt}
          </ButtonLink>
        )}
        {(order.status === "failed" || (order.status === "expired" && !late)) && (
          <ButtonLink href={coursePath}>{t.checkout.tryAgain}</ButtonLink>
        )}
        {(order.status !== "paid" || refunded > 0) && (
          <ButtonLink
            href={`mailto:${LEGAL_EMAIL}?subject=${orderNumber(order.id)}`}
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

export default function OrderPage({ params, searchParams }: Props) {
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense
        fallback={<div className="bg-surface-2 mx-auto h-96 max-w-2xl animate-pulse rounded-3xl" />}
      >
        <OrderView params={params} searchParams={searchParams} />
      </Suspense>
    </section>
  );
}
