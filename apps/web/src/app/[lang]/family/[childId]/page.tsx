/**
 * One child's progress, for their guardian (#378): the next lecture, attendance
 * of every lecture, homework (#456), recorded courses, exercises and points. Somebody else's
 * child is a 404: the API decides.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { NextLecture } from "@/components/family/next-lecture";
import { HomeworkList } from "@/components/homework/homework-list";
import { CourseProgress } from "@/components/learning/course-progress";
import { ButtonLink } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { attendanceOf, type StudentReport } from "@/lib/family";
import { getChildProgress } from "@/lib/family-server";
import { getChildHomework } from "@/lib/homework";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";
import { getMyReviews } from "@/lib/reviews";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/family/[childId]">;
type Group = StudentReport["groups"][number];

/** Private page: titled without the child's name, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).progress.meta, robots: { index: false } };
}

/** Colour of each lecture state; the word is always there too. */
const TONES: Record<Group["lectures"][number]["state"], string> = {
  attended: "border-success text-success",
  missed: "border-danger text-danger",
  open: "border-accent text-accent",
  coming: "border-stroke text-ink-muted",
  cancelled: "border-stroke text-ink-muted",
  unknown: "border-stroke text-ink-muted",
};

/** A live course: how many lectures were attended, then each one. */
function GroupCard({ group, locale, t }: { group: Group; locale: Locale; t: Dictionary }) {
  const p = t.progress;
  const ar = locale === "ar";
  const n = (value: number) => formatNumber(value, locale);
  return (
    <article className="border-ink bg-surface rounded-3xl border-2 p-6">
      <h3 className="font-display text-xl font-bold">
        {ar ? group.course_title_ar : group.course_title_en}
      </h3>
      <p className="text-ink-muted text-sm">{ar ? group.name_ar : group.name_en}</p>
      <p className="mt-3 font-semibold">
        {p.attendance}:{" "}
        {group.held > 0
          ? interpolate(p.attended, { n: n(group.attended), total: n(group.held) })
          : p.noneHeld}
      </p>
      <ol className="mt-4 flex flex-col gap-2" aria-label={p.lectures}>
        {group.lectures.map((x) => (
          <li
            key={x.id}
            className="border-stroke flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 p-4"
          >
            <div className="min-w-0">
              <p className="font-semibold">{ar ? x.title_ar : x.title_en}</p>
              <p className="text-ink-muted text-sm">
                <bdi>{formatDateTime(x.starts_at, locale, group.timezone)}</bdi>
              </p>
              {x.state === "attended" && (
                <p className="text-ink-muted text-sm">
                  {interpolate(p.minutes, { n: n(x.minutes) })}
                </p>
              )}
            </div>
            <span
              className={cn(
                "rounded-full border-2 px-3 py-1 text-sm font-semibold whitespace-nowrap",
                TONES[x.state],
              )}
            >
              {p.states[x.state]}
            </span>
          </li>
        ))}
      </ol>
      {group.lectures.some((x) => x.state === "unknown") && (
        <p className="text-ink-muted mt-3 text-sm">{p.unknownNote}</p>
      )}
    </article>
  );
}

/** The report (request-time data). */
async function Report({ locale, params }: { locale: Locale; params: Props["params"] }) {
  await connection();
  const { childId } = await params;
  await requireUser(locale, `/${locale}/family/${childId}`);
  const [t, result, homework, reviews] = await Promise.all([
    getDictionary(locale),
    getChildProgress(childId),
    getChildHomework(childId),
    getMyReviews(),
  ]);
  const p = t.progress;
  if (!result.ok) {
    if (result.reason === "missing") notFound();
    return <p className="text-ink-muted">{p.unavailable}</p>;
  }

  const report = result.data;
  const ar = locale === "ar";
  const n = (value: number) => formatNumber(value, locale);
  const { attended, held } = attendanceOf(report);
  const nothing = report.groups.length === 0 && report.courses.length === 0;
  const tile = "border-ink bg-surface rounded-3xl border-2 p-6";
  const h2 = "font-display mb-4 text-2xl font-extrabold";

  return (
    <div className="flex flex-col gap-10">
      <h1 className="font-display text-4xl font-extrabold">
        {/* Isolated, so a Latin name does not turn an Arabic title around. */}
        {interpolate(p.title, { name: `\u2068${report.full_name}\u2069` })}
      </h1>

      {nothing ? (
        <div className="border-stroke rounded-3xl border-2 border-dashed p-8">
          <p className="text-ink-muted">{p.empty}</p>
          <ButtonLink href={`/${locale}/nextgen`} className="mt-4">
            {p.find}
          </ButtonLink>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <section className={cn(tile, "bg-grid-lines sm:col-span-2")}>
            <h2 className="text-ink-muted mb-1 text-sm font-semibold">{p.next}</h2>
            {report.next_lecture ? (
              <NextLecture lecture={report.next_lecture} locale={locale} />
            ) : (
              <p>{p.noNext}</p>
            )}
          </section>
          <section className={tile}>
            <h2 className="text-ink-muted text-sm font-semibold">{p.attendance}</h2>
            <p className="font-display mt-1 text-2xl font-extrabold">
              {held > 0 ? interpolate(p.attended, { n: n(attended), total: n(held) }) : p.noneHeld}
            </p>
          </section>
          {report.points && (
            <section className={tile}>
              <h2 className="text-ink-muted text-sm font-semibold">{p.points}</h2>
              <p className="font-display mt-1 text-2xl font-extrabold">
                {n(report.points.this_week)}
              </p>
              <p className="text-ink-muted text-sm">
                {interpolate(p.pointsTotal, { n: n(report.points.total) })}
              </p>
            </section>
          )}
        </div>
      )}

      {/* The guardian writes about a course the child finished (#458). */}
      {reviews.ok && reviews.data.some((r) => r.child_id === childId && !r.review) && (
        <ButtonLink href={`/${locale}/reviews`} variant="secondary" className="self-start">
          {t.reviews.askChild}
        </ButtonLink>
      )}

      {report.groups.length > 0 && (
        <section>
          <h2 className={h2}>{p.groups}</h2>
          <div className="flex flex-col gap-5">
            {report.groups.map((group) => (
              <GroupCard key={group.id} group={group} locale={locale} t={t} />
            ))}
          </div>
        </section>
      )}

      {homework.length > 0 && (
        <section>
          <h2 className={h2}>{t.homework.title}</h2>
          <HomeworkList homework={homework} linked={false} locale={locale} t={t.homework} />
        </section>
      )}

      {report.courses.length > 0 && (
        <section>
          <h2 className={h2}>{p.recorded}</h2>
          <ul className="flex flex-col gap-4">
            {report.courses.map((course) => (
              <li key={course.id} className="border-stroke bg-surface rounded-2xl border-2 p-4">
                <p className="mb-3 font-semibold">{ar ? course.title_ar : course.title_en}</p>
                <CourseProgress
                  course={{
                    lessons_done: course.done,
                    lessons_total: course.lessons,
                    percent: course.percent,
                  }}
                  locale={locale}
                  t={t.learn}
                />
              </li>
            ))}
          </ul>
        </section>
      )}

      {report.exercises.length > 0 && (
        <section>
          <h2 className={h2}>{p.exercises}</h2>
          <ul className="flex flex-col gap-2">
            {report.exercises.map((e) => (
              <li key={e.id} className="border-stroke bg-surface rounded-2xl border-2 p-4">
                <p className="font-semibold">{ar ? e.title_ar : e.title_en}</p>
                <p className="text-ink-muted text-sm">
                  {ar ? e.course_title_ar : e.course_title_en}
                </p>
                <p className="mt-1 text-sm">
                  {e.best === null
                    ? p.notTried
                    : `${interpolate(p.best, { n: n(e.best), total: n(e.questions) })} · ${interpolate(p.tries, { n: n(e.tries_used), total: n(e.max_tries) })}`}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

export default async function ChildProgressPage({ params }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-3xl px-4 py-12">
      <Link href={`/${lang}/family`} className="text-ink-muted mb-3 inline-block underline">
        {t.progress.back}
      </Link>
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Report locale={lang} params={params} />
      </Suspense>
    </section>
  );
}
