/**
 * Emails with their state (#488), on a person's page and on the page of failed ones.
 * Never what an email said: the API doesn't tell.
 */
import Link from "next/link";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { components } from "@/lib/api/schema";
import { cn } from "@/lib/cn";
import { formatDateTime, interpolate } from "@/lib/format";

import { RetryEmails } from "./retry-emails";

type Email = components["schemas"]["PersonEmailOut"] & { recipient?: string | null };

const TONE: Record<Email["state"], string> = {
  sent: "text-success",
  waiting: "text-ink",
  failed: "text-danger",
};

export function EmailList({
  emails,
  withRecipient = false,
  locale,
  t,
}: {
  emails: Email[];
  /** The list is about several people. */
  withRecipient?: boolean;
  locale: Locale;
  t: Pick<Dictionary, "adminEmails" | "errors">;
}) {
  const e = t.adminEmails;
  const kinds: Record<string, string> = e.kinds;
  return (
    <ul className="divide-stroke flex flex-col divide-y-2">
      {emails.map((x) => (
        <li
          key={x.id}
          className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm first:pt-0 last:pb-0"
        >
          <div className="min-w-0">
            <p className="font-semibold">{kinds[x.kind] ?? x.kind}</p>
            {withRecipient &&
              (x.recipient ? (
                // The people list searches by address too.
                <Link
                  href={`/${locale}/admin/people?q=${encodeURIComponent(x.recipient)}`}
                  className="text-accent break-all"
                >
                  <bdi dir="ltr">{x.recipient}</bdi>
                </Link>
              ) : (
                <p className="text-ink-muted">{e.team}</p>
              ))}
            <p className={cn("font-semibold", TONE[x.state])}>
              {interpolate(e.states[x.state], {
                when: formatDateTime(x.at, locale, "Africa/Cairo"),
              })}
            </p>
            {x.state === "failed" && !x.can_retry && (
              <p className="text-ink-muted max-w-xl">{e.tooLate}</p>
            )}
          </div>
          {x.can_retry && <RetryEmails ids={[x.id]} label={e.again} t={t} />}
        </li>
      ))}
    </ul>
  );
}
