/**
 * Admin list of accounts (#422): search by name, email or username, filter by
 * role. A child's account shows its username and who answers for it.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { PersonStateBadge } from "@/components/admin/person-state";
import { buttonClass } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listPeople, type Role, ROLES } from "@/lib/admin";
import { cn } from "@/lib/cn";
import { formatDateTime } from "@/lib/format";

const PAGE_SIZE = 50;
const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

type Search = PageProps<"/[lang]/admin/people">["searchParams"];

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/people">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminPeople.title };
}

/** Link to this page with a search, a role and a place in the list. */
function href(locale: Locale, q: string, role?: Role, before?: string): string {
  const query = new URLSearchParams();
  if (q) query.set("q", q);
  if (role) query.set("role", role);
  if (before) query.set("before", before);
  const text = query.toString();
  return `/${locale}/admin/people${text ? `?${text}` : ""}`;
}

/** The search box, role tabs and results (request-time data). */
async function People({ locale, searchParams }: { locale: Locale; searchParams: Search }) {
  await connection();
  const query = await searchParams;
  // Drop what the API would only refuse: unknown roles and malformed cursors.
  const q = typeof query.q === "string" ? query.q.trim().slice(0, 100) : "";
  const role = ROLES.find((r) => r === query.role);
  const before = UUID.test(String(query.before ?? "")) ? String(query.before) : undefined;
  const [t, result] = await Promise.all([
    getDictionary(locale),
    listPeople({ q, role, before, limit: PAGE_SIZE }),
  ]);
  const a = t.adminPeople;
  return (
    <>
      <form action={`/${locale}/admin/people`} className="mt-6 flex max-w-lg items-end gap-2">
        <label className="flex min-w-0 flex-1 flex-col gap-1.5 text-sm font-semibold">
          {a.search}
          <input
            name="q"
            defaultValue={q}
            maxLength={100}
            autoComplete="off"
            className="border-stroke bg-surface focus:border-ink w-full rounded-xl border-2 px-3 py-2 font-normal focus:outline-none"
          />
        </label>
        {role && <input type="hidden" name="role" value={role} />}
        <button type="submit" className={buttonClass("secondary")}>
          {a.find}
        </button>
      </form>
      <nav aria-label={a.title} className="mt-4 flex flex-wrap gap-2">
        {[undefined, ...ROLES].map((r) => (
          <Link
            key={r ?? "all"}
            href={href(locale, q, r)}
            aria-current={r === role ? "page" : undefined}
            className={cn(
              "rounded-full border-2 px-3.5 py-1.5 text-sm font-semibold",
              r === role ? "border-ink bg-ink text-page" : "border-stroke hover:border-ink",
            )}
          >
            {r ? a.roles[r] : a.allRoles}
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
        <ul className="mt-6 flex flex-col gap-3">
          {result.data.map((p) => (
            <li key={p.id}>
              <Link
                href={`/${locale}/admin/people/${p.id}`}
                className="border-stroke bg-surface hover:border-ink flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 p-4"
              >
                <span className="min-w-0">
                  <bdi className="font-semibold">{p.full_name}</bdi>
                  <span className="text-ink-muted block text-sm break-all">
                    <bdi dir="ltr">{p.email ?? p.username}</bdi>
                    {p.guardian_name && (
                      <>
                        {" · "}
                        {a.guardian}: <bdi>{p.guardian_name}</bdi>
                      </>
                    )}
                  </span>
                </span>
                <span className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="text-ink-muted">
                    {formatDateTime(p.created_at, locale, "Africa/Cairo")}
                  </span>
                  <span className="bg-surface-2 rounded-full px-3 py-1 text-xs font-semibold">
                    {a.roles[p.role]}
                  </span>
                  <PersonStateBadge state={p.state} label={a.states[p.state]} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {result.ok && result.data.length === PAGE_SIZE && (
        <Link
          href={href(locale, q, role, result.data.at(-1)!.id)}
          className="mt-6 inline-block text-sm font-semibold underline"
        >
          {a.older}
        </Link>
      )}
    </>
  );
}

export default async function AdminPeoplePage({
  params,
  searchParams,
}: PageProps<"/[lang]/admin/people">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminPeople.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminPeople.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <People locale={lang} searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
