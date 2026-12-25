/**
 * Admin enrollments (#115): pick a group, see who is in it, download a CSV.
 *
 * The group picker is a plain GET form (?cohort=id), so it works without
 * JavaScript. The CSV comes straight from the API (UTF-8 with BOM so Excel
 * shows Arabic names; formula-like cells neutralised).
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { Select } from "@/components/admin/select";
import { buttonClass } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { listCohorts, listEnrollments } from "@/lib/admin";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";
import { publicApiUrl } from "@/lib/runtime-config";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/enrollments">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminEnrollments.title };
}

/** Translate stored codes ("active", "paid"…) for display. */
function label(t: Dictionary, prefix: "status" | "source", value: string): string {
  const key =
    `${prefix}${value[0]?.toUpperCase()}${value.slice(1)}` as keyof Dictionary["adminEnrollments"];
  return t.adminEnrollments[key] ?? value;
}

/** Picker and list for the chosen group (request-time data). */
async function Enrollments({
  locale,
  searchParams,
}: {
  locale: Locale;
  searchParams: PageProps<"/[lang]/admin/enrollments">["searchParams"];
}) {
  await connection();
  const [t, cohorts] = await Promise.all([getDictionary(locale), listCohorts()]);
  const e = t.adminEnrollments;
  if (!cohorts.ok) return <p className="text-ink-muted mt-8">{e.unavailable}</p>;
  if (cohorts.data.length === 0) return <p className="text-ink-muted mt-8">{e.noCohorts}</p>;

  const ar = locale === "ar";
  const wanted = (await searchParams).cohort;
  const cohort = cohorts.data.find((c) => c.id === wanted) ?? cohorts.data[0]!;
  const rows = await listEnrollments(cohort.id);

  return (
    <>
      {/* Group picker (GET form) and the CSV download. */}
      <div className="mt-6 flex flex-wrap items-end gap-3">
        <form action={`/${locale}/admin/enrollments`} className="flex flex-wrap items-end gap-2">
          <Select label={e.cohort} name="cohort" defaultValue={cohort.id} className="min-w-72">
            {cohorts.data.map((c) => (
              <option key={c.id} value={c.id}>
                {ar ? c.name_ar : c.name_en}
              </option>
            ))}
          </Select>
          <button type="submit" className={buttonClass("secondary")}>
            {e.show}
          </button>
        </form>
        <a
          href={`${publicApiUrl()}/admin/cohorts/${cohort.id}/enrollments.csv`}
          className={buttonClass("primary")}
        >
          {e.download}
        </a>
      </div>

      {!rows.ok ? (
        <p className="text-ink-muted mt-8">{e.unavailable}</p>
      ) : rows.data.length === 0 ? (
        <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
          {e.empty}
        </p>
      ) : (
        <>
          <p className="text-ink-muted mt-6 text-sm">
            {interpolate(e.count, { n: formatNumber(rows.data.length, locale) })}
          </p>
          {/* Scrolls sideways on phones. */}
          <div className="border-stroke bg-surface mt-2 overflow-x-auto rounded-2xl border-2">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="bg-surface-2 text-ink-muted text-start">
                <tr>
                  {[e.name, e.email, e.status, e.source, e.order, e.enrolledAt].map((h) => (
                    <th key={h} className="px-4 py-3 text-start font-semibold">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.data.map((r) => (
                  <tr key={`${r.user_id}-${r.enrolled_at}`} className="border-stroke border-t">
                    <td className="px-4 py-3 font-semibold">{r.name}</td>
                    <td className="px-4 py-3">
                      <bdi dir="ltr">{r.email}</bdi>
                    </td>
                    <td className="px-4 py-3">{label(t, "status", r.status)}</td>
                    <td className="px-4 py-3">{label(t, "source", r.source)}</td>
                    <td className="px-4 py-3 font-mono">
                      <bdi dir="ltr">{r.order_number ?? "—"}</bdi>
                    </td>
                    <td className="px-4 py-3">
                      {formatDateTime(r.enrolled_at, locale, cohort.timezone)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}

export default async function AdminEnrollmentsPage({
  params,
  searchParams,
}: PageProps<"/[lang]/admin/enrollments">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminEnrollments.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminEnrollments.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <Enrollments locale={lang} searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
