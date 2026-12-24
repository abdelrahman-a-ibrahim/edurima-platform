/** Create a series of courses (#324). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { SeriesForm } from "@/components/admin/series-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/series/new">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminSeries.newTitle };
}

export default async function NewSeriesPage({ params }: PageProps<"/[lang]/admin/series/new">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div className="max-w-4xl">
      <Link href={`/${lang}/admin/series`} className="text-accent text-sm font-semibold">
        {t.adminSeries.back}
      </Link>
      <h1 className="font-display mt-2 mb-6 text-3xl font-extrabold">{t.adminSeries.newTitle}</h1>
      <SeriesForm
        locale={lang}
        t={{ adminSeries: t.adminSeries, adminCourses: t.adminCourses, errors: t.errors }}
      />
    </div>
  );
}
