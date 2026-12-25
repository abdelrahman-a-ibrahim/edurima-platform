/**
 * Admin sales (#436): what was paid, given back and kept in a range of days,
 * in total, per month and per course, and a file for the accountant.
 *
 * Each currency has its own lines: they are never added together. A refund
 * counts on its own day, so a month can be below zero.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { type ReactNode, Suspense } from "react";

import { DownloadSales } from "@/components/admin/download-sales";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { buttonClass } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { getSales, type Sales } from "@/lib/admin";
import { cn } from "@/lib/cn";
import { cairoToday } from "@/lib/family";
import { formatMoney, formatMonth, formatNumber } from "@/lib/format";
import { salesPresets, salesRange } from "@/lib/sales";

type Money = Sales["totals"][number];

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/sales">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminSales.title };
}

/** Lines of sums under a heading; scrolls sideways on phones. */
function SumsTable({
  title,
  first,
  rows,
  locale,
  s,
}: {
  title: string;
  /** Heading of the first column. */
  first: string;
  rows: { key: string; name: ReactNode; money: Money }[];
  locale: Locale;
  s: Dictionary["adminSales"];
}) {
  const heads = [s.orders, s.paid, s.refunded, s.net];
  return (
    <section className="mt-8">
      <h2 className="font-display text-xl font-extrabold">{title}</h2>
      <div
        className="border-stroke bg-surface mt-3 overflow-x-auto rounded-2xl border-2"
        // Reachable by keyboard, because it scrolls.
        tabIndex={0}
        role="region"
        aria-label={title}
      >
        <table className="w-full min-w-[620px] text-sm">
          <thead className="bg-surface-2 text-ink-muted">
            <tr>
              <th scope="col" className="px-4 py-3 text-start font-semibold">
                {first}
              </th>
              {heads.map((h) => (
                <th key={h} scope="col" className="px-4 py-3 text-end font-semibold">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ key, name, money: m }) => (
              <tr key={key} className="border-stroke border-t">
                <th scope="row" className="px-4 py-3 text-start font-semibold">
                  {name}
                </th>
                <td className="px-4 py-3 text-end tabular-nums">
                  {formatNumber(m.orders, locale)}
                </td>
                {[m.paid_minor, m.refunded_minor, m.net_minor].map((x, i) => (
                  <td
                    key={heads[i + 1]}
                    className={cn("px-4 py-3 text-end tabular-nums", i === 2 && "font-semibold")}
                  >
                    {formatMoney(x, m.currency, locale)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/** The range, the sums and the file (request-time data). */
async function SalesReport({
  locale,
  searchParams,
}: {
  locale: Locale;
  searchParams: PageProps<"/[lang]/admin/sales">["searchParams"];
}) {
  await connection();
  const today = cairoToday();
  const { from, to, valid } = salesRange(await searchParams, today);
  const presets = salesPresets(today);
  const [t, found] = await Promise.all([getDictionary(locale), getSales(from, to)]);
  const s = t.adminSales;
  const ar = locale === "ar";

  return (
    <>
      <nav aria-label={s.range} className="mt-6 flex flex-wrap gap-2">
        {(["thisMonth", "lastMonth", "thisYear"] as const).map((name) => {
          const active = presets[name].from === from && presets[name].to === to;
          return (
            <Link
              key={name}
              href={`/${locale}/admin/sales?from=${presets[name].from}&to=${presets[name].to}`}
              aria-current={active ? "page" : undefined}
              className={cn(
                "rounded-full border-2 px-3.5 py-1.5 text-sm font-semibold",
                active ? "border-ink bg-ink text-page" : "border-stroke hover:border-ink",
              )}
            >
              {s[name]}
            </Link>
          );
        })}
      </nav>
      {/* A plain form, so a range has its own address. The key resets it with the range. */}
      <form
        key={`${from}/${to}`}
        action={`/${locale}/admin/sales`}
        className="mt-4 flex flex-wrap items-end gap-3"
      >
        <Field label={s.from} name="from" type="date" defaultValue={from} max={today} required />
        <Field label={s.to} name="to" type="date" defaultValue={to} max={today} required />
        <button type="submit" className={buttonClass("secondary")}>
          {s.show}
        </button>
      </form>
      {!valid && (
        <div className="mt-4">
          <Alert tone="error">{s.badRange}</Alert>
        </div>
      )}

      {!found.ok ? (
        <p className="text-ink-muted mt-8">{s.unavailable}</p>
      ) : found.data.totals.length === 0 ? (
        <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
          {s.empty}
        </p>
      ) : (
        <>
          {/* One card per currency. */}
          <ul className="mt-6 grid gap-4 sm:grid-cols-2">
            {found.data.totals.map((m) => (
              <li key={m.currency} className="border-ink bg-surface rounded-2xl border-2 p-5">
                <p className="text-ink-muted text-sm font-semibold">
                  {s.net} · <bdi>{m.currency}</bdi>
                </p>
                <p className="font-display mt-1 text-3xl font-extrabold">
                  {formatMoney(m.net_minor, m.currency, locale)}
                </p>
                <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm">
                  {(
                    [
                      [s.orders, formatNumber(m.orders, locale)],
                      [s.paid, formatMoney(m.paid_minor, m.currency, locale)],
                      [s.refunded, formatMoney(m.refunded_minor, m.currency, locale)],
                    ] as const
                  ).map(([label, value]) => (
                    <div key={label} className="flex gap-1.5">
                      <dt className="text-ink-muted">{label}</dt>
                      <dd className="font-semibold">{value}</dd>
                    </div>
                  ))}
                </dl>
              </li>
            ))}
          </ul>
          <SumsTable
            title={s.byMonth}
            first={s.month}
            rows={found.data.months.map((m) => ({
              key: `${m.month}-${m.currency}`,
              name: formatMonth(m.month, locale),
              money: m,
            }))}
            locale={locale}
            s={s}
          />
          <SumsTable
            title={s.byCourse}
            first={s.course}
            rows={found.data.courses.map((c, i) => ({
              key: `${i}-${c.currency}`,
              name: (
                <>
                  <bdi>{(ar ? c.title_ar : c.title_en) || s.deleted}</bdi>
                  {c.kind === "series" && (
                    <span className="text-ink-muted font-normal"> · {s.series}</span>
                  )}
                </>
              ),
              money: c,
            }))}
            locale={locale}
            s={s}
          />
          <section className="mt-8 flex flex-col items-start gap-3">
            <h2 className="font-display text-xl font-extrabold">{s.fileTitle}</h2>
            <p className="text-ink-muted max-w-2xl text-sm">{s.fileBody}</p>
            <DownloadSales
              from={from}
              to={to}
              locale={locale}
              t={{ adminSales: s, errors: t.errors }}
            />
          </section>
        </>
      )}
    </>
  );
}

export default async function AdminSalesPage({
  params,
  searchParams,
}: PageProps<"/[lang]/admin/sales">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminSales.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminSales.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <SalesReport locale={lang} searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
