/**
 * What the instructors wrote to a group (#433), newest first. The newest one is
 * open; the older ones wait behind a line that opens them.
 */
import { RichText } from "@/components/community/rich-text";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { components } from "@/lib/api/schema";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";

export type GroupMessage = components["schemas"]["CohortMessageOut"];

/** One message; `action` is what its staff can do with it. */
export function MessageItem({
  message: m,
  locale,
  timeZone,
  action,
}: {
  message: GroupMessage;
  locale: Locale;
  timeZone: string;
  action?: React.ReactNode;
}) {
  return (
    <li className="border-stroke min-w-0 rounded-2xl border-2 p-4">
      <p className="font-semibold">
        <bdi>{m.title}</bdi>
      </p>
      <p className="text-ink-muted text-sm">
        <bdi>{m.author}</bdi> · <bdi>{formatDateTime(m.sent_at, locale, timeZone)}</bdi>
      </p>
      <div className="mt-2 text-sm [overflow-wrap:anywhere]">
        <RichText text={m.body} />
      </div>
      {action}
    </li>
  );
}

export function GroupMessages({
  messages,
  locale,
  timeZone,
  t,
}: {
  messages: GroupMessage[];
  locale: Locale;
  timeZone: string;
  t: Dictionary["groupMessages"];
}) {
  const [newest, ...older] = messages;
  if (!newest) return null;
  return (
    <section className="mt-5">
      <h3 className="text-ink-muted text-sm font-semibold">{t.title}</h3>
      <ul className="mt-2">
        <MessageItem message={newest} locale={locale} timeZone={timeZone} />
      </ul>
      {older.length > 0 && (
        <details className="mt-2">
          <summary className="text-accent cursor-pointer text-sm font-semibold">
            {interpolate(t.older, { n: formatNumber(older.length, locale) })}
          </summary>
          <ul className="mt-2 flex flex-col gap-2">
            {older.map((m) => (
              <MessageItem key={m.id} message={m} locale={locale} timeZone={timeZone} />
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
