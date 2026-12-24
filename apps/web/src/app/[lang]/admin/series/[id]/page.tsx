/** Edit a series (#324): its texts, price and status, then its courses. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { SeriesCourses } from "@/components/admin/series-courses";
import { SeriesForm } from "@/components/admin/series-form";
import { Alert } from "@/components/forms/alert";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listCourses, listSeries } from "@/lib/admin";

type Params = PageProps<"/[lang]/admin/series/[id]">["params"];

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminSeries.title };
}

/** The form and the courses (request-time data). */
async function EditSeries({ params }: { params: Params }) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  // All series, not only this one: a course of another series can't be added here.
  const [t, all, courses] = await Promise.all([getDictionary(locale), listSeries(), listCourses()]);
  const s = t.adminSeries;
  if (!all.ok || !courses.ok) return <p className="text-ink-muted">{s.unavailable}</p>;
  const series = all.data.find((x) => x.id === id);
  if (!series) notFound();

  const elsewhere = new Set(
    all.data.filter((x) => x.id !== id).flatMap((x) => x.courses.map((c) => c.course_id)),
  );
  const free = courses.data
    .filter((c) => c.status !== "archived" && c.audience === "adult" && !elsewhere.has(c.id))
    .map(({ id: course_id, kind, status, title_en, title_ar, ...c }) => ({
      course_id,
      kind,
      status,
      title_en,
      title_ar,
      price_egp_minor: c.price_egp_minor,
      price_usd_minor: c.price_usd_minor,
      level_en: "",
      level_ar: "",
    }));
  const text = { adminSeries: s, adminCourses: t.adminCourses, errors: t.errors };
  return (
    <div className="max-w-4xl">
      <Link href={`/${locale}/admin/series`} className="text-accent text-sm font-semibold">
        {s.back}
      </Link>
      <h1 className="font-display mt-2 mb-6 text-3xl font-extrabold">
        {locale === "ar" ? series.title_ar : series.title_en}
      </h1>
      {/* Published, but a course in it was unpublished or archived since. */}
      {series.status === "published" && !series.on_sale && (
        <div className="mb-6">
          <Alert tone="error">{s.hidden}</Alert>
        </div>
      )}
      <SeriesForm locale={locale} series={series} t={text} />
      <SeriesCourses series={series} free={free} locale={locale} t={text} />
    </div>
  );
}

export default function EditSeriesPage({ params }: PageProps<"/[lang]/admin/series/[id]">) {
  return (
    <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-2xl" />}>
      <EditSeries params={params} />
    </Suspense>
  );
}
