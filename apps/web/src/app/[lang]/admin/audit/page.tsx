/**
 * Admin audit log (#153): who changed what and when, newest first.
 * Each entry shows the action, the admin, the time, the client address and
 * each changed field as before → after. Filter by kind of target; page back
 * with the "older" link (keyset on the entry id). Read-only by design: the
 * database refuses to change or delete entries.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary, type Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import {
  AUDIT_TARGETS,
  auditTarget,
  listAuditLog,
  type AuditEntry,
  type AuditTarget,
} from "@/lib/admin";
import { formatDateTime, interpolate } from "@/lib/format";

const PAGE_SIZE = 50;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

type Search = PageProps<"/[lang]/admin/audit">["searchParams"];

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/audit">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminAudit.title };
}

/** A stored value as text: strings as they are, empty as a marker, the rest as JSON. */
function show(value: unknown, empty: string): string {
  if (value === null || value === undefined || value === "") return empty;
  return typeof value === "string" ? value : JSON.stringify(value);
}

/** Link to this page with the given filter and cursor. */
function href(locale: Locale, target?: AuditTarget, before?: string): string {
  const query = new URLSearchParams();
  if (target) query.set("target", target);
  if (before) query.set("before", before);
  const qs = query.toString();
  return `/${locale}/admin/audit${qs ? `?${qs}` : ""}`;
}

/** One entry: what happened, who did it, and the changed fields. */
function Entry({
  entry,
  locale,
  a,
}: {
  entry: AuditEntry;
  locale: Locale;
  a: Dictionary["adminAudit"];
}) {
  // Dictionary keys use "_" (a "." would read as nesting): order.mark_paid → order_mark_paid.
  const actions: Record<string, string> = a.actions;
  // Every field that appears on either side, in a stable order.
  const fields = [...new Set([...Object.keys(entry.before), ...Object.keys(entry.after)])].sort();
  return (
    <li className="bg-surface border-stroke flex flex-col gap-3 rounded-2xl border-2 p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="font-semibold">{actions[entry.action.replace(".", "_")] ?? entry.action}</p>
        <time dateTime={entry.created_at} className="text-ink-muted text-sm">
          {formatDateTime(entry.created_at, locale, "Africa/Cairo")}
        </time>
      </div>
      <p className="text-ink-muted text-sm">
        {/* Who, and from where (emails and addresses read left to right). */}
        {interpolate(a.by, { who: "⁨" + entry.actor_email + "⁩" })}
        {entry.ip && <> · {interpolate(a.from, { ip: "⁨" + entry.ip + "⁩" })}</>}
        {" · "}
        <bdi dir="ltr" className="font-mono text-xs">
          {entry.target_id.slice(-8)}
        </bdi>
      </p>
      {fields.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-ink-muted text-start">
              <tr>
                <th className="py-1 pe-4 text-start font-medium">{a.field}</th>
                <th className="py-1 pe-4 text-start font-medium">{a.before}</th>
                <th className="py-1 text-start font-medium">{a.after}</th>
              </tr>
            </thead>
            <tbody>
              {fields.map((f) => (
                <tr key={f} className="border-stroke border-t align-top">
                  <td className="py-1 pe-4 font-mono text-xs">
                    <bdi dir="ltr">{f}</bdi>
                  </td>
                  <td className="text-ink-muted py-1 pe-4 break-all">
                    <bdi>{f in entry.before ? show(entry.before[f], a.emptyValue) : "—"}</bdi>
                  </td>
                  <td className="py-1 break-all">
                    <bdi>{f in entry.after ? show(entry.after[f], a.emptyValue) : "—"}</bdi>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </li>
  );
}

/** Filter, entries and paging (request-time data). */
async function Audit({ locale, searchParams }: { locale: Locale; searchParams: Search }) {
  await connection();
  const query = await searchParams;
  const target = auditTarget(query.target);
  // A malformed cursor would only be rejected by the API: drop it instead.
  const before = UUID.test(String(query.before ?? "")) ? String(query.before) : undefined;
  const [t, log] = await Promise.all([
    getDictionary(locale),
    listAuditLog({ before, target, limit: PAGE_SIZE }),
  ]);
  const a = t.adminAudit;

  return (
    <div className="mt-6 flex flex-col gap-6">
      <nav aria-label={a.title} className="flex flex-wrap gap-2">
        {/* Kind-of-target filter. */}
        {[undefined, ...AUDIT_TARGETS].map((k) => (
          <Link
            key={k ?? "all"}
            href={href(locale, k)}
            aria-current={k === target ? "page" : undefined}
            className={cn(
              "rounded-full border-2 px-3 py-1 text-sm font-semibold",
              k === target ? "border-ink bg-ink text-surface" : "border-stroke bg-surface",
            )}
          >
            {k ? a.targets[k] : a.filterAll}
          </Link>
        ))}
      </nav>

      {!log.ok ? (
        <p className="text-ink-muted">{a.unavailable}</p>
      ) : log.data.length === 0 ? (
        <p className="text-ink-muted">{a.empty}</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {log.data.map((e) => (
            <Entry key={e.id} entry={e} locale={locale} a={a} />
          ))}
        </ul>
      )}

      <div className="flex flex-wrap gap-4 text-sm font-semibold">
        {/* Paging: back to the top, and older entries when this page is full. */}
        {before && (
          <Link href={href(locale, target)} className="underline">
            {a.newest}
          </Link>
        )}
        {log.ok && log.data.length === PAGE_SIZE && (
          <Link href={href(locale, target, log.data.at(-1)!.id)} className="underline">
            {a.older}
          </Link>
        )}
      </div>
    </div>
  );
}

export default async function AdminAuditPage({
  params,
  searchParams,
}: PageProps<"/[lang]/admin/audit">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminAudit.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminAudit.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <Audit locale={lang} searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
