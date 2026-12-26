/**
 * What the refund policy says about each course of an order (#487), for the
 * student and for the admin. The server works it out; a person decides.
 */
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { components } from "@/lib/api/schema";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";

type Policy = components["schemas"]["RefundPolicyOut"];

export function RefundPolicyLines({
  policy,
  names,
  locale,
  t,
}: {
  policy: Policy;
  /** Titles of the courses, by item id. */
  names: Record<string, string>;
  locale: Locale;
  t: Dictionary["refundRequest"];
}) {
  return (
    <ul className="flex flex-col gap-2 text-sm">
      {policy.courses.map((c) => (
        <li key={c.item_id}>
          {/* One course needs no title: the page shows it already. */}
          {policy.courses.length > 1 && (
            <span className="block font-semibold">{names[c.item_id]}</span>
          )}
          <span
            className={c.inside ? "text-success font-semibold" : "text-ink-muted font-semibold"}
          >
            {c.inside ? t.inside : t.outside}
          </span>{" "}
          {interpolate(t.rules[c.rule], {
            when: c.until ? formatDateTime(c.until, locale, "Africa/Cairo") : "",
            percent: formatNumber(c.percent ?? 0, locale),
          })}
        </li>
      ))}
    </ul>
  );
}
