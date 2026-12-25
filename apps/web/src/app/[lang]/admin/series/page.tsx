/** Admin list of series (#324): price, number of courses and status; a button to create one. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ButtonLink } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listSeries } from "@/lib/admin";
import { cn } from "@/lib/cn";
import { formatMoney, formatNumber, interpolate } from "@/lib/format";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/series">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminSeries.title };
}

/** The list (request-time data). */
async function SeriesList({ locale }: { locale: Locale }) {
  await connection();
  const [t, result] = await Promise.all([getDictionary(locale), listSeries()]);
  const s = t.adminSeries;
  const c = t.adminCourses;
  if (!result.ok) return <p className="text-ink-muted mt-8">{s.unavailable}</p>;
  if (result.data.length === 0) return <p className="text-ink-muted mt-8">{s.empty}</p>;
  return (
    <ul className="mt-6 flex flex-col gap-3">
      {result.data.map((x) => {
        // "Published" alone would hide that a course took the series off sale.
        const label = x.on_sale
          ? s.onSale
          : { draft: c.statusDraft, archived: c.statusArchived }[x.status];
        return (
          <li key={x.id}>
            <Link
              href={`/${locale}/admin/series/${x.id}`}
              className="border-stroke bg-surface hover:border-ink flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 p-4 transition"
            >
              <div>
                <p className="font-semibold">{locale === "ar" ? x.title_ar : x.title_en}</p>
                <p className="text-ink-muted text-sm">
                  {interpolate(s.count, { n: formatNumber(x.courses.length, locale) })} ·{" "}
                  {formatMoney(x.price_egp_minor, "EGP", locale)}
                </p>
              </div>
              <span
                className={cn(
                  "rounded-full border px-2.5 py-0.5 text-xs font-semibold",
                  x.on_sale
                    ? "border-success/40 bg-success/10 text-success"
                    : "border-stroke bg-surface-2",
                )}
              >
                {label ?? s.hidden}
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export default async function AdminSeriesPage({ params }: PageProps<"/[lang]/admin/series">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-extrabold">{t.adminSeries.title}</h1>
          <p className="text-ink-muted mt-1 max-w-2xl">{t.adminSeries.body}</p>
        </div>
        <ButtonLink href={`/${lang}/admin/series/new`}>{t.adminSeries.new}</ButtonLink>
      </div>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <SeriesList locale={lang} />
      </Suspense>
    </div>
  );
}
