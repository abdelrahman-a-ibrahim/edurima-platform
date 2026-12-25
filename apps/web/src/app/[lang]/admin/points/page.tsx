/** Point values, and each age group's board with the names behind the nicknames (#377). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { PointSettings } from "@/components/admin/point-settings";
import { AGE_GROUPS } from "@/config/nextgen";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { formatNumber, interpolate } from "@/lib/format";
import { getAdminBoard, getPointSettings, type Week } from "@/lib/points";

type Props = PageProps<"/[lang]/admin/points">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminPoints.title };
}

/** Settings and one board (request-time data). */
async function Points({
  locale,
  searchParams,
}: {
  locale: Locale;
  searchParams: Props["searchParams"];
}) {
  await connection();
  const query = await searchParams;
  const group = AGE_GROUPS.find((g) => g.slug === query.group) ?? AGE_GROUPS[0];
  const week: Week = query.week === "last" ? "last" : "this";
  const [t, settings, rows] = await Promise.all([
    getDictionary(locale),
    getPointSettings(),
    getAdminBoard(group.slug, week),
  ]);
  const a = t.adminPoints;
  if (!settings || !rows) return <p className="text-ink-muted mt-8">{a.unavailable}</p>;
  const n = (value: number) => formatNumber(value, locale);
  const chip = (on: boolean) =>
    cn(
      "rounded-full border-2 px-3.5 py-1.5 text-sm font-semibold whitespace-nowrap",
      on ? "border-ink bg-ink text-page" : "border-stroke hover:border-ink",
    );
  const href = (g: string, w: Week) => `/${locale}/admin/points?group=${g}&week=${w}` as const;
  return (
    <>
      <PointSettings initial={settings} t={{ adminPoints: a, errors: t.errors }} />
      <h2 className="font-display mt-12 text-2xl font-extrabold">{a.boardTitle}</h2>
      <p className="text-ink-muted mt-1 max-w-2xl">{a.boardBody}</p>
      <nav aria-label={a.boardTitle} className="mt-4 flex flex-wrap gap-2">
        {AGE_GROUPS.map((g) => (
          <Link
            key={g.slug}
            href={href(g.slug, week)}
            aria-current={g === group ? "page" : undefined}
            className={chip(g === group)}
          >
            {interpolate(t.nextgen.ages, { min: n(g.min), max: n(g.max) })}
          </Link>
        ))}
        <span aria-hidden className="border-stroke mx-1 border-s-2" />
        {(["this", "last"] as const).map((w) => (
          <Link
            key={w}
            href={href(group.slug, w)}
            aria-current={w === week ? "page" : undefined}
            className={chip(w === week)}
          >
            {w === "this" ? t.points.weekThis : t.points.weekLast}
          </Link>
        ))}
      </nav>
      {rows.length === 0 ? (
        <p className="border-stroke text-ink-muted mt-4 rounded-2xl border-2 border-dashed p-8 text-center">
          {a.empty}
        </p>
      ) : (
        <div className="border-stroke bg-surface mt-4 overflow-x-auto rounded-2xl border-2">
          <table className="w-full min-w-[28rem] text-sm">
            <thead className="bg-surface-2">
              <tr>
                {[t.points.place, a.student, t.points.nickname, t.points.pointsHead].map((h) => (
                  <th key={h} scope="col" className="px-4 py-3 text-start font-semibold">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.user_id} className="border-stroke border-t">
                  <td className="px-4 py-3">{n(row.place)}</td>
                  <td className="px-4 py-3">
                    <bdi>{row.name}</bdi>
                  </td>
                  <td className="px-4 py-3">
                    <bdi>{locale === "ar" ? row.nickname_ar : row.nickname_en}</bdi>
                  </td>
                  <td className="px-4 py-3">{n(row.points)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

export default async function AdminPointsPage({ params, searchParams }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = (await getDictionary(lang)).adminPoints;
  return (
    <>
      <h1 className="font-display text-3xl font-extrabold">{t.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-6 h-96 animate-pulse rounded-2xl" />}>
        <Points locale={lang} searchParams={searchParams} />
      </Suspense>
    </>
  );
}
