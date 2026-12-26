/**
 * Admin orders (#114): the InstaPay confirmation queue and order history.
 *
 * Tabs filter by status (?status=pending by default). Each order card shows
 * the student, the course, the amount, the code the student wrote in the
 * transfer note and the transfer reference they sent, so the admin can match
 * it in the bank app and confirm. Expired orders can be confirmed too (money
 * that arrived late). Paid orders can be refunded, in part too (#421). A screenshot opens only after its antivirus scan (#152).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ConfirmPayment } from "@/components/admin/confirm-payment";
import { RefundAsked } from "@/components/admin/refund-asked";
import { RefundOrder } from "@/components/admin/refund-order";
import { ViewProof } from "@/components/admin/view-proof";
import { RefundPolicyLines } from "@/components/checkout/refund-policy-lines";
import { buttonClass } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import {
  type AdminOrder,
  listOrders,
  ORDER_STATUSES,
  type OrderTab,
  orderTab,
  type RefundReason,
} from "@/lib/admin";
import { formatDateTime, formatMoney, formatNumber, interpolate } from "@/lib/format";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/orders">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminOrders.title };
}

/** Tab label for each status. */
const STATUS_LABEL: Record<
  OrderTab,
  Extract<keyof Dictionary["adminOrders"], `status${string}`>
> = {
  pending: "statusPending",
  paid: "statusPaid",
  expired: "statusExpired",
  failed: "statusFailed",
  refunded: "statusRefunded",
  refund_requests: "statusAsked",
};

/** One order, as a card (readable on phones, scannable on desktop). */
function OrderCard({ order, locale, t }: { order: AdminOrder; locale: Locale; t: Dictionary }) {
  const ar = locale === "ar";
  const amount = formatMoney(order.amount_minor, order.currency, locale);
  const tz = "Africa/Cairo";
  // The courses this order gave, and which of them were returned (#421).
  const parts = order.item?.contents?.length ? order.item.contents : order.item ? [order.item] : [];
  const courses = parts.map((x) => ({
    id: x.item_id ?? "",
    name: [ar ? x.course_title_ar : x.course_title_en, ar ? x.name_ar : x.name_en]
      .filter(Boolean)
      .join(" · "),
  }));
  const refunds = order.refunds ?? [];
  const returned = new Set(refunds.flatMap((r) => r.item_ids));
  const leftMinor = order.amount_minor - (order.refunded_minor ?? 0);
  const open = courses.filter((c) => !returned.has(c.id));
  const canRefund =
    (order.status === "paid" || order.status === "refunded") && (leftMinor > 0 || open.length > 0);
  const asked = order.refund_request;
  const canConfirm = order.status === "pending" || order.status === "expired";

  return (
    <li className="border-stroke bg-surface rounded-2xl border-2 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        {/* Who and what. */}
        <div>
          <p className="font-semibold">{order.customer_name ?? "—"}</p>
          <p className="text-ink-muted text-sm">
            <bdi dir="ltr">{order.customer_email}</bdi>
          </p>
          {order.student_name && (
            <p className="text-sm">
              {t.checkout.student.label}: <bdi>{order.student_name}</bdi>
            </p>
          )}
          {order.item && (
            <p className="mt-1 text-sm">
              {ar ? order.item.course_title_ar : order.item.course_title_en} ·{" "}
              {order.item_type === "course"
                ? t.adminCourses.kindRecorded
                : order.item_type === "series"
                  ? t.checkout.series.name
                  : ar
                    ? order.item.name_ar
                    : order.item.name_en}
            </p>
          )}
          {/* What a series order contains (#326). */}
          {order.item?.contents && order.item.contents.length > 0 && (
            <ul className="text-ink-muted mt-1 list-disc ps-5 text-sm">
              {order.item.contents.map((x) => (
                <li key={x.slug}>
                  {ar ? x.course_title_ar : x.course_title_en}
                  {x.name_en && <> · {ar ? x.name_ar : x.name_en}</>}
                </li>
              ))}
            </ul>
          )}
        </div>
        {/* How much, and the order number support will hear. */}
        <div className="text-end">
          <p className="font-display text-xl font-extrabold">{amount}</p>
          <p className="text-ink-muted font-mono text-xs">
            <bdi dir="ltr">#{order.order_number}</bdi>
          </p>
        </div>
      </div>

      {/* What to match in the bank app. */}
      <dl className="mt-4 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-ink-muted">{t.adminOrders.code}</dt>
          <dd className="font-mono font-semibold">
            <bdi dir="ltr">{order.provider_ref ?? "—"}</bdi>
          </dd>
        </div>
        <div>
          <dt className="text-ink-muted">{t.adminOrders.reference}</dt>
          <dd
            className={cn(order.customer_reference ? "font-mono font-semibold" : "text-ink-muted")}
          >
            {order.customer_reference ? (
              <bdi dir="ltr">{order.customer_reference}</bdi>
            ) : (
              t.adminOrders.noReference
            )}
          </dd>
        </div>
        <div>
          <dt className="text-ink-muted">{t.adminOrders.proof}</dt>
          <dd>
            <ViewProof
              orderId={order.id}
              status={order.proof_status ?? null}
              t={{ adminOrders: t.adminOrders }}
            />
          </dd>
        </div>
        <div>
          <dt className="text-ink-muted">{t.adminOrders.created}</dt>
          <dd>{formatDateTime(order.created_at, locale, tz)}</dd>
        </div>
        {order.status === "pending" && order.expires_at && (
          <div>
            <dt className="text-ink-muted">{t.adminOrders.holdUntil}</dt>
            <dd>{formatDateTime(order.expires_at, locale, tz)}</dd>
          </div>
        )}
        {order.paid_at && (
          <div>
            <dt className="text-ink-muted">{t.adminOrders.paidAt}</dt>
            <dd>{formatDateTime(order.paid_at, locale, tz)}</dd>
          </div>
        )}
      </dl>

      {/* Confirm (with a second step) for waiting or late payments. */}
      {canConfirm && (
        <div className="mt-4">
          {order.status === "expired" && (
            <p className="text-ink-muted mb-2 text-xs">{t.adminOrders.lateNote}</p>
          )}
          <ConfirmPayment
            orderId={order.id}
            question={interpolate(t.adminOrders.confirmQuestion, {
              amount,
              name: order.customer_name ?? order.customer_email ?? "",
              code: order.provider_ref ?? "—",
            })}
            t={{ adminOrders: t.adminOrders, errors: t.errors }}
          />
        </div>
      )}

      {/* What was given back so far, oldest first (#421). */}
      {refunds.length > 0 && (
        <ul className="border-stroke mt-4 flex flex-col gap-2 border-t-2 pt-4 text-sm">
          {refunds.map((r) => (
            <li key={r.created_at}>
              <span className="font-semibold">
                {t.adminOrders.refunded}: {formatMoney(r.amount_minor, order.currency, locale)}
              </span>{" "}
              <span className="text-ink-muted">
                · {t.adminOrders.refundReasons[r.reason as RefundReason]} ·{" "}
                {formatDateTime(r.created_at, locale, tz)}
                {r.reference && (
                  <>
                    {" "}
                    · <bdi dir="ltr">{r.reference}</bdi>
                  </>
                )}
              </span>
              {r.item_ids.length > 0 && (
                <span className="block">
                  {interpolate(t.adminOrders.refundClosed, {
                    courses: courses
                      .filter((c) => r.item_ids.includes(c.id))
                      .map((c) => c.name)
                      .join(ar ? "، " : ", "),
                  })}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {/* The student waits for an answer (#487): decline here, or record the refund below. */}
      {asked && (
        <RefundAsked
          orderId={order.id}
          asked={interpolate(t.adminOrders.asked, {
            when: formatDateTime(asked.created_at, locale, tz),
          })}
          reason={asked.reason}
          promise={
            asked.policy.inside === "none"
              ? t.adminOrders.askedNone
              : interpolate(t.adminOrders.askedPromise, {
                  amount: formatMoney(asked.policy.amount_minor, order.currency, locale),
                })
          }
          t={{ adminOrders: t.adminOrders, errors: t.errors }}
        >
          <RefundPolicyLines
            policy={asked.policy}
            names={Object.fromEntries(courses.map((c) => [c.id, c.name]))}
            locale={locale}
            t={t.refundRequest}
          />
        </RefundAsked>
      )}
      {canRefund && (
        <div className="mt-4">
          <RefundOrder
            orderId={order.id}
            // Inside the policy the form starts with what it promises; outside, a person writes it.
            suggest={asked?.policy.inside !== "none"}
            reason={asked?.policy.inside === "none" ? "goodwill" : "window"}
            promise={
              asked && asked.policy.inside !== "none"
                ? {
                    amountMinor: Math.min(asked.policy.amount_minor, leftMinor),
                    courses: asked.policy.courses
                      .filter((c) => c.inside && open.some((o) => o.id === c.item_id))
                      .map((c) => c.item_id),
                  }
                : undefined
            }
            leftMinor={leftMinor}
            currency={order.currency}
            courses={open}
            locale={locale}
            t={{ adminOrders: t.adminOrders, errors: t.errors }}
          />
        </div>
      )}
    </li>
  );
}

/** Tabs and the list for the chosen status (request-time data). */
async function Orders({
  locale,
  searchParams,
}: {
  locale: Locale;
  searchParams: PageProps<"/[lang]/admin/orders">["searchParams"];
}) {
  await connection();
  const query = await searchParams;
  const status = orderTab(query.status);
  // A valid 8-character order number searches all statuses.
  const raw = typeof query.order_number === "string" ? query.order_number.trim() : "";
  const orderNumber = /^[0-9a-fA-F]{8}$/.test(raw) ? raw : undefined;
  const [t, result, requests] = await Promise.all([
    getDictionary(locale),
    listOrders(status, orderNumber),
    listOrders("refund_requests"),
  ]);
  const asking = requests.ok ? requests.data.length : 0;

  return (
    <>
      {/* Find one order by the number a student quotes to support. */}
      <form action={`/${locale}/admin/orders`} className="mt-6 flex max-w-md items-end gap-2">
        <label className="flex flex-1 flex-col gap-1.5 text-sm font-semibold">
          {t.adminOrders.search}
          <input
            name="order_number"
            defaultValue={raw}
            placeholder={t.adminOrders.searchHint}
            dir="ltr"
            autoComplete="off"
            className="border-stroke bg-surface focus:border-ink rounded-xl border-2 px-3 py-2 font-mono font-normal uppercase focus:outline-none"
          />
        </label>
        <button type="submit" className={buttonClass("secondary")}>
          {t.adminOrders.find}
        </button>
      </form>

      <nav aria-label={t.adminOrders.title} className="mt-4 flex flex-wrap gap-2">
        {([...ORDER_STATUSES, "refund_requests"] as OrderTab[]).map((s) => (
          <Link
            key={s}
            href={`/${locale}/admin/orders?status=${s}`}
            aria-current={!orderNumber && s === status ? "page" : undefined}
            className={cn(
              "rounded-full border-2 px-3.5 py-1.5 text-sm font-semibold",
              !orderNumber && s === status
                ? "border-ink bg-ink text-page"
                : "border-stroke hover:border-ink",
            )}
          >
            {t.adminOrders[STATUS_LABEL[s]]}
            {/* How many students wait, so nobody has to open the tab to know. */}
            {s === "refund_requests" && asking > 0 && ` (${formatNumber(asking, locale)})`}
          </Link>
        ))}
      </nav>

      {!result.ok ? (
        <p className="text-ink-muted mt-8">{t.adminOrders.unavailable}</p>
      ) : result.data.length === 0 ? (
        <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
          {t.adminOrders.empty}
        </p>
      ) : (
        <ul className="mt-6 flex flex-col gap-4">
          {result.data.map((o) => (
            <OrderCard key={o.id} order={o} locale={locale} t={t} />
          ))}
        </ul>
      )}
    </>
  );
}

export default async function AdminOrdersPage({
  params,
  searchParams,
}: PageProps<"/[lang]/admin/orders">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminOrders.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminOrders.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <Orders locale={lang} searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
