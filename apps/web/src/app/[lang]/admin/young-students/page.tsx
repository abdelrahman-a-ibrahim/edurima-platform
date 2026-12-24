/**
 * Admin list of young students (#373): who looks after each one, and whether the
 * guardian's agreement is in force. Guardians change it, not admins.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listYoungStudents } from "@/lib/admin";
import { formatDateTime, formatNumber } from "@/lib/format";

const PAGE_SIZE = 50;
const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/young-students">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminFamily.title };
}

/** The table and paging (request-time data). */
async function Students({
  locale,
  searchParams,
}: {
  locale: Locale;
  searchParams: PageProps<"/[lang]/admin/young-students">["searchParams"];
}) {
  await connection();
  const query = await searchParams;
  // A malformed cursor would only be rejected by the API: drop it instead.
  const before = UUID.test(String(query.before ?? "")) ? String(query.before) : undefined;
  const [t, result] = await Promise.all([
    getDictionary(locale),
    listYoungStudents({ before, limit: PAGE_SIZE }),
  ]);
  const a = t.adminFamily;
  if (!result.ok) return <p className="text-ink-muted mt-8">{a.unavailable}</p>;
  if (result.data.length === 0) {
    return (
      <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
        {a.empty}
      </p>
    );
  }
  return (
    <>
      <div className="border-stroke bg-surface mt-6 overflow-x-auto rounded-2xl border-2">
        <table className="w-full min-w-[46rem] text-sm">
          <thead className="bg-surface-2">
            <tr>
              {[a.name, a.age, a.account, a.contact, a.consent, a.status].map((h) => (
                <th key={h} className="px-4 py-3 text-start font-semibold">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {result.data.map((s) => (
              <tr key={s.id} className="border-stroke border-t">
                <td className="px-4 py-3 font-semibold">
                  <bdi>{s.full_name}</bdi>
                </td>
                <td className="px-4 py-3">{formatNumber(s.age, locale)}</td>
                <td className="px-4 py-3">
                  {s.username ? (
                    <bdi dir="ltr" className="font-mono">
                      {s.username}
                    </bdi>
                  ) : (
                    a.ownAccount
                  )}
                </td>
                <td className="px-4 py-3">
                  <bdi dir="ltr">{s.email}</bdi>
                </td>
                <td className="px-4 py-3">
                  {s.consent_at ? formatDateTime(s.consent_at, locale, "Africa/Cairo") : a.none}
                </td>
                <td className="px-4 py-3">{s.active ? a.active : a.stopped}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {result.data.length === PAGE_SIZE && (
        <Link
          href={`/${locale}/admin/young-students?before=${result.data.at(-1)!.id}`}
          className="mt-6 inline-block text-sm font-semibold underline"
        >
          {a.older}
        </Link>
      )}
    </>
  );
}

export default async function AdminYoungStudentsPage({
  params,
  searchParams,
}: PageProps<"/[lang]/admin/young-students">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminFamily.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminFamily.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <Students locale={lang} searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
