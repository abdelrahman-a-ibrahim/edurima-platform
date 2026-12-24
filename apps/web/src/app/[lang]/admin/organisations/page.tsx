/** Schools, universities and companies we have agreements with (#381), current or archived. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ButtonLink } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listOrganisations } from "@/lib/admin";
import { cn } from "@/lib/cn";
import { formatNumber, interpolate } from "@/lib/format";

const PAGE_SIZE = 50;
const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/organisations">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminOrganisations.title };
}

/** Tabs, the list and paging (request-time data). */
async function Organisations({
  locale,
  searchParams,
}: {
  locale: Locale;
  searchParams: PageProps<"/[lang]/admin/organisations">["searchParams"];
}) {
  await connection();
  const query = await searchParams;
  const archived = query.show === "archived";
  // A malformed cursor would only be rejected by the API: drop it instead.
  const before = UUID.test(String(query.before ?? "")) ? String(query.before) : undefined;
  const [t, result] = await Promise.all([
    getDictionary(locale),
    listOrganisations({ archived, before, limit: PAGE_SIZE }),
  ]);
  const a = t.adminOrganisations;
  const here = `/${locale}/admin/organisations`;
  return (
    <>
      <nav aria-label={a.title} className="mt-6 flex flex-wrap gap-2">
        {[
          { href: here, label: a.current, active: !archived },
          { href: `${here}?show=archived`, label: a.archivedTab, active: archived },
        ].map((tab) => (
          <Link
            key={tab.href}
            href={tab.href}
            aria-current={tab.active ? "page" : undefined}
            className={cn(
              "rounded-full border-2 px-3.5 py-1.5 text-sm font-semibold",
              tab.active ? "border-ink bg-ink text-page" : "border-stroke hover:border-ink",
            )}
          >
            {tab.label}
          </Link>
        ))}
      </nav>
      {!result.ok ? (
        <p className="text-ink-muted mt-8">{a.unavailable}</p>
      ) : result.data.length === 0 ? (
        <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
          {archived ? a.emptyArchived : a.empty}
        </p>
      ) : (
        <ul className="mt-6 flex flex-col gap-3">
          {result.data.map((o) => (
            <li key={o.id}>
              <Link
                href={`${here}/${o.id}`}
                className="border-stroke bg-surface hover:border-ink flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 p-4 transition"
              >
                <div>
                  <p className="font-semibold">
                    <bdi>{o.name}</bdi>
                  </p>
                  <p className="text-ink-muted text-sm">
                    {a.types[o.org_type]}
                    {o.contact_name && (
                      <>
                        {" · "}
                        <bdi>{o.contact_name}</bdi>
                      </>
                    )}
                  </p>
                </div>
                <span
                  className={cn(
                    "rounded-full border px-2.5 py-0.5 text-xs font-semibold",
                    o.running > 0
                      ? "border-success/40 bg-success/10 text-success"
                      : "border-stroke bg-surface-2",
                  )}
                >
                  {o.running > 0
                    ? interpolate(a.running, { n: formatNumber(o.running, locale) })
                    : a.noRunning}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {result.ok && result.data.length === PAGE_SIZE && (
        <Link
          href={`${here}?${archived ? "show=archived&" : ""}before=${result.data.at(-1)!.id}`}
          className="mt-6 inline-block text-sm font-semibold underline"
        >
          {a.older}
        </Link>
      )}
    </>
  );
}

export default async function AdminOrganisationsPage({
  params,
  searchParams,
}: PageProps<"/[lang]/admin/organisations">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const a = (await getDictionary(lang)).adminOrganisations;
  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-extrabold">{a.title}</h1>
          <p className="text-ink-muted mt-1 max-w-2xl">{a.body}</p>
        </div>
        <ButtonLink href={`/${lang}/admin/organisations/new`}>{a.new}</ButtonLink>
      </div>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <Organisations locale={lang} searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
