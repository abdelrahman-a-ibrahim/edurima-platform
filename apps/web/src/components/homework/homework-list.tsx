/**
 * The student's homework of one group (#456), on the dashboard and, without
 * links, on the guardian's page. What needs work comes first; finished homework
 * waits behind a line that opens it.
 */
import Link from "next/link";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { formatDate, formatNumber, interpolate } from "@/lib/format";
import type { MyHomework } from "@/lib/homework";

/** Colour of each status; the word is always there too. */
const TONES: Record<MyHomework["status"], string> = {
  todo: "border-accent text-accent",
  again: "border-accent text-accent",
  handed_in: "border-stroke text-ink-muted",
  accepted: "border-success text-success",
  missed: "border-danger text-danger",
};

/** Where the student stands, as a small label. */
export function HomeworkStatus({
  status,
  t,
}: {
  status: MyHomework["status"];
  t: Dictionary["homework"];
}) {
  return (
    <span
      className={cn(
        "rounded-full border-2 px-3 py-1 text-sm font-semibold whitespace-nowrap",
        TONES[status],
      )}
    >
      {t.status[status]}
    </span>
  );
}

/** One homework; a link when `href` is given. */
function Row({
  homework: h,
  href,
  locale,
  t,
}: {
  homework: MyHomework;
  href?: string;
  locale: Locale;
  t: Dictionary["homework"];
}) {
  return (
    <li className="border-stroke flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 p-4">
      <div className="min-w-0 [overflow-wrap:anywhere]">
        {href ? (
          <Link href={href} className="text-accent font-semibold underline">
            <bdi>{h.title}</bdi>
          </Link>
        ) : (
          <p className="font-semibold">
            <bdi>{h.title}</bdi>
          </p>
        )}
        <p className="text-ink-muted text-sm">
          {interpolate(t.lastDay, { date: formatDate(h.last_day, locale, "UTC") })}
        </p>
        {!href && h.comment && (
          <p dir="auto" className="mt-1 text-sm whitespace-pre-line">
            {h.comment}
          </p>
        )}
      </div>
      <HomeworkStatus status={h.status} t={t} />
    </li>
  );
}

export function HomeworkList({
  homework,
  linked = true,
  locale,
  t,
}: {
  homework: MyHomework[];
  /** Off for a guardian: only the student opens it. */
  linked?: boolean;
  locale: Locale;
  t: Dictionary["homework"];
}) {
  const over = (h: MyHomework) => h.status === "accepted" || h.status === "missed";
  const now = homework.filter((h) => !over(h));
  const done = homework.filter(over);
  const rows = (list: MyHomework[]) => (
    <ul className="mt-2 flex flex-col gap-2">
      {list.map((h) => (
        <Row
          key={h.id}
          homework={h}
          href={linked ? `/${locale}/homework/${h.id}` : undefined}
          locale={locale}
          t={t}
        />
      ))}
    </ul>
  );
  return (
    <>
      {now.length > 0 && rows(now)}
      {done.length > 0 && (
        <details className="mt-2">
          <summary className="text-accent cursor-pointer text-sm font-semibold">
            {interpolate(t.older, { n: formatNumber(done.length, locale) })}
          </summary>
          {rows(done)}
        </details>
      )}
    </>
  );
}
