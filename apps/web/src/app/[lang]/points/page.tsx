/** A young student's points, and the weekly board of their age group (#377). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { BoardChoice } from "@/components/points/board-choice";
import { BoardTable } from "@/components/points/board-table";
import { AGE_GROUPS } from "@/config/nextgen";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { formatNumber, interpolate } from "@/lib/format";
import { getMyBoard, getMyPoints, type Week } from "@/lib/points";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/points">;

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).points.title, robots: { index: false } };
}

/** The visitor's points and board (request-time data). */
async function Points({
  locale,
  searchParams,
}: {
  locale: Locale;
  searchParams: Props["searchParams"];
}) {
  await connection();
  const week: Week = (await searchParams).week === "last" ? "last" : "this";
  await requireUser(locale, `/${locale}/points`);
  const [t, mine, board] = await Promise.all([
    getDictionary(locale),
    getMyPoints(),
    getMyBoard(week),
  ]);
  const p = t.points;
  // Adults, or points are switched off.
  if (!mine || !board) return <p className="text-ink-muted">{p.notForYou}</p>;

  const n = (value: number) => formatNumber(value, locale);
  const group = AGE_GROUPS.find((g) => g.slug === mine.group)!;
  const nickname = locale === "ar" ? mine.nickname_ar : mine.nickname_en;
  const shown = mine.on_board && mine.guardian_allows;
  const worth = [
    [p.forLecture, mine.values.lecture],
    [p.forExercise, mine.values.exercise],
    [p.forLesson, mine.values.lesson],
  ] as const;

  return (
    <div className="flex flex-col gap-10">
      {/* The student's own numbers. */}
      <div className="border-ink bg-surface flex flex-wrap gap-x-12 gap-y-4 rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)]">
        {(
          [
            [p.thisWeek, mine.this_week],
            [p.total, mine.total],
          ] as const
        ).map(([label, value]) => (
          <div key={label}>
            <p className="text-ink-muted text-sm font-semibold">{label}</p>
            <p className="font-display text-4xl font-extrabold">{n(value)}</p>
          </div>
        ))}
        {nickname && (
          <div>
            <p className="text-ink-muted text-sm font-semibold">{p.yourNickname}</p>
            <p className="font-display text-2xl leading-10 font-bold">
              <bdi>{nickname}</bdi>
            </p>
          </div>
        )}
      </div>

      {/* The board. */}
      <section>
        <h2 className="font-display text-2xl font-extrabold">
          {interpolate(p.boardTitle, { min: n(group.min), max: n(group.max) })}
        </h2>
        <p className="text-ink-muted mt-1">{p.boardBody}</p>
        <nav aria-label={p.weeks} className="mt-4 flex gap-2">
          {(["this", "last"] as const).map((w) => (
            <Link
              key={w}
              href={`/${locale}/points${w === "last" ? "?week=last" : ""}`}
              aria-current={w === week ? "page" : undefined}
              className={cn(
                "rounded-full border-2 px-3.5 py-1.5 text-sm font-semibold",
                w === week ? "border-ink bg-ink text-page" : "border-stroke hover:border-ink",
              )}
            >
              {w === "this" ? p.weekThis : p.weekLast}
            </Link>
          ))}
        </nav>
        <div className="mt-4">
          {board.rows.length > 0 ? (
            <BoardTable rows={board.rows} locale={locale} t={p} />
          ) : (
            <p className="border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-6">
              {p.emptyBoard}
            </p>
          )}
        </div>
        {!mine.guardian_allows && <p className="mt-4 font-semibold">{p.guardianStopped}</p>}
        {mine.guardian_allows && !mine.on_board && (
          <p className="mt-4 font-semibold">{p.youLeft}</p>
        )}
        {nickname && mine.guardian_allows && (
          <div className="mt-4">
            <BoardChoice onBoard={shown} t={{ points: p, errors: t.errors }} />
          </div>
        )}
      </section>

      {/* How points are earned; a value of 0 is not worth a line. */}
      <section>
        <h2 className="font-display text-2xl font-extrabold">{p.howTitle}</h2>
        <ul className="mt-3 flex flex-col gap-2">
          {worth
            .filter(([, value]) => value > 0)
            .map(([label, value]) => (
              <li key={label} className="flex items-baseline gap-3">
                <span className="text-accent font-display w-10 text-xl font-extrabold">
                  {n(value)}
                </span>
                {label}
              </li>
            ))}
        </ul>
        <p className="text-ink-muted mt-3 text-sm">{p.howNote}</p>
      </section>
    </div>
  );
}

export default async function PointsPage({ params, searchParams }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-3xl px-4 py-12">
      <Link href={`/${lang}/dashboard`} className="text-accent text-sm font-semibold">
        {t.nav.dashboard}
      </Link>
      <h1 className="font-display mt-2 mb-8 text-4xl font-extrabold">{t.points.title}</h1>
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Points locale={lang} searchParams={searchParams} />
      </Suspense>
    </section>
  );
}
