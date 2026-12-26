/**
 * What a cancelled group leaves to do (#465): each paid place to refund or to move
 * to another group, and transfers that nobody confirmed. A line disappears when the
 * refund is recorded or the student has moved.
 */
import Link from "next/link";

import type { Dictionary } from "@/i18n/get-dictionary";
import type { components } from "@/lib/api/schema";
import { formatMoney, interpolate } from "@/lib/format";

import { RefundOrder } from "./refund-order";

export function MoneyToReturn({
  cancellation,
  groupName,
  locale,
  t,
}: {
  cancellation: components["schemas"]["CancellationOut"];
  groupName: string;
  locale: string;
  t: Pick<Dictionary, "adminOrders" | "cancelGroup" | "errors">;
}) {
  const c = t.cancelGroup;
  const { reason, to_return: places, sent } = cancellation;
  return (
    <section className="flex max-w-3xl flex-col gap-4">
      <h2 className="font-display text-xl font-bold">{c.returnTitle}</h2>
      {reason && (
        <div>
          <p className="text-ink-muted text-sm">{c.told}</p>
          <p dir="auto" className="whitespace-pre-line">
            {reason}
          </p>
        </div>
      )}

      {places.length === 0 ? (
        <p className="font-semibold">{c.returnNone}</p>
      ) : (
        <>
          <p className="text-sm">{c.returnBody}</p>
          <ul className="flex flex-col gap-3">
            {places.map((x) => (
              <li
                key={`${x.order_id}-${x.user_id}`}
                className="border-stroke flex flex-col gap-3 rounded-2xl border-2 p-4"
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <span className="font-semibold">
                    {x.student}
                    {x.payer && (
                      <span className="text-ink-muted font-normal">
                        {" · "}
                        {interpolate(c.payer, { name: x.payer })}
                      </span>
                    )}
                  </span>
                  <span className="text-sm">
                    <bdi dir="ltr">{x.order_number}</bdi>
                    {" · "}
                    {formatMoney(x.left_minor, x.currency, locale)}
                  </span>
                </div>
                {x.series && <p className="text-ink-muted text-sm">{c.series}</p>}
                <Link
                  href={`/${locale}/admin/people/${x.user_id}`}
                  className="text-accent self-start text-sm font-semibold"
                >
                  {c.move}
                </Link>
                {/* The button keeps its own width; the open form takes the whole line. */}
                <div className="flex flex-col [&>button]:self-start">
                  <RefundOrder
                    orderId={x.order_id}
                    leftMinor={x.left_minor}
                    currency={x.currency}
                    courses={[{ id: x.item_id, name: groupName }]}
                    reason="not_delivered"
                    // Part of a series: how much is a person's decision.
                    suggest={!x.series}
                    locale={locale}
                    t={t}
                  />
                </div>
              </li>
            ))}
          </ul>
        </>
      )}

      {sent.length > 0 && (
        <div className="flex flex-col gap-2">
          <h3 className="font-semibold">{c.sentTitle}</h3>
          <p className="text-sm">{c.sentBody}</p>
          <ul className="flex flex-col gap-1 text-sm">
            {sent.map((x) => (
              <li key={x.order_id}>
                {x.payer} · <bdi dir="ltr">{x.order_number}</bdi> ·{" "}
                {formatMoney(x.amount_minor, x.currency, locale)}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
