/**
 * Admin requests (#32, #380): what schools, universities and companies asked for,
 * and the questions from the help page (#446). Tabs filter by who wrote and by status (unanswered ones first), newest on top, with a link to
 * older ones. Answering happens by email; the buttons only record the status.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { LeadStatus } from "@/components/admin/lead-status";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { type AdminLead, listLeads } from "@/lib/admin";
import { cn } from "@/lib/cn";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";
import { LEAD_SOURCES, LEAD_STATUSES, leadSource, leadStatus } from "@/lib/leads";

const PAGE_SIZE = 50;
const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/requests">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminLeads.title };
}

/** One request: who, what, and their own words. */
function LeadCard({ lead, locale, t }: { lead: AdminLead; locale: Locale; t: Dictionary }) {
  const a = t.adminLeads;
  return (
    <li className="border-stroke bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-semibold">
            <bdi>{lead.name}</bdi>
            {lead.company && (
              <>
                {" · "}
                <bdi>{lead.company}</bdi>
              </>
            )}
          </p>
          <p className="text-sm">
            <a href={`mailto:${lead.email}`} className="text-accent underline">
              <bdi dir="ltr">{lead.email}</bdi>
            </a>
            {lead.phone && (
              <>
                {" · "}
                <a href={`tel:${lead.phone.replace(/[^+0-9]/g, "")}`} className="underline">
                  <bdi dir="ltr">{lead.phone}</bdi>
                </a>
              </>
            )}
          </p>
        </div>
        <div className="text-end text-sm">
          <p className="font-semibold">
            {t.consulting.kinds[lead.kind]}
            {lead.org_type && ` · ${a.orgTypes[lead.org_type]}`}
          </p>
          <time dateTime={lead.created_at} className="text-ink-muted">
            {formatDateTime(lead.created_at, locale, "Africa/Cairo")}
          </time>
        </div>
      </div>
      <p className="break-words whitespace-pre-line" dir="auto">
        {lead.message}
      </p>
      <p className="text-ink-muted text-sm">
        {lead.team_size && (
          <>{interpolate(a.teamSize, { n: formatNumber(lead.team_size, locale) })} · </>
        )}
        {lead.students && (
          <>{interpolate(a.students, { n: formatNumber(lead.students, locale) })} · </>
        )}
        {lead.grades && (
          <>
            <bdi>{interpolate(a.grades, { list: lead.grades })}</bdi>
            {" · "}
          </>
        )}
        {lead.locale === "ar" ? a.writeInArabic : a.writeInEnglish}
      </p>
      <LeadStatus id={lead.id} status={lead.status} t={{ adminLeads: a, errors: t.errors }} />
    </li>
  );
}

/** Tabs, the list and paging (request-time data). */
async function Requests({
  locale,
  searchParams,
}: {
  locale: Locale;
  searchParams: PageProps<"/[lang]/admin/requests">["searchParams"];
}) {
  await connection();
  const query = await searchParams;
  const status = leadStatus(query.status);
  const source = leadSource(query.source);
  const href = (to: { status: string; source?: string; before?: string }) =>
    `/${locale}/admin/requests?${new URLSearchParams(
      Object.entries(to).filter((pair): pair is [string, string] => Boolean(pair[1])),
    )}`;
  // A malformed cursor would only be rejected by the API: drop it instead.
  const before = UUID.test(String(query.before ?? "")) ? String(query.before) : undefined;
  const [t, result] = await Promise.all([
    getDictionary(locale),
    listLeads({ status, source, before, limit: PAGE_SIZE }),
  ]);
  const a = t.adminLeads;

  return (
    <>
      <nav aria-label={a.from} className="mt-6 flex flex-wrap gap-x-5 gap-y-2">
        {[undefined, ...LEAD_SOURCES].map((s) => (
          <Link
            key={s ?? "all"}
            href={href({ status, source: s })}
            aria-current={s === source ? "page" : undefined}
            className={cn(
              "border-b-2 pb-1 font-semibold",
              s === source ? "border-ink" : "text-ink-muted hover:text-ink border-transparent",
            )}
          >
            {a.sources[s ?? "all"]}
          </Link>
        ))}
      </nav>
      <nav aria-label={a.title} className="mt-4 flex flex-wrap gap-2">
        {LEAD_STATUSES.map((s) => (
          <Link
            key={s}
            href={href({ status: s, source })}
            aria-current={s === status ? "page" : undefined}
            className={cn(
              "rounded-full border-2 px-3.5 py-1.5 text-sm font-semibold",
              s === status ? "border-ink bg-ink text-page" : "border-stroke hover:border-ink",
            )}
          >
            {a.status[s]}
          </Link>
        ))}
      </nav>
      {!result.ok ? (
        <p className="text-ink-muted mt-8">{a.unavailable}</p>
      ) : result.data.length === 0 ? (
        <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
          {a.empty}
        </p>
      ) : (
        <ul className="mt-6 flex flex-col gap-4">
          {result.data.map((lead) => (
            <LeadCard key={lead.id} lead={lead} locale={locale} t={t} />
          ))}
        </ul>
      )}
      {result.ok && result.data.length === PAGE_SIZE && (
        <Link
          href={href({ status, source, before: result.data.at(-1)!.id })}
          className="mt-6 inline-block text-sm font-semibold underline"
        >
          {a.older}
        </Link>
      )}
    </>
  );
}

export default async function AdminRequestsPage({
  params,
  searchParams,
}: PageProps<"/[lang]/admin/requests">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminLeads.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminLeads.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <Requests locale={lang} searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
