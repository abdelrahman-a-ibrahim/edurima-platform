/** What a group handed in for one homework, for its staff (#456): read and answer. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { RichText } from "@/components/community/rich-text";
import { AnswerWork } from "@/components/homework/answer-work";
import { HomeworkStatus } from "@/components/homework/homework-list";
import { Downloads } from "@/components/learning/downloads";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { formatDate, formatDateTime, formatNumber, interpolate } from "@/lib/format";
import { getWorks } from "@/lib/homework";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/teaching/[cohortId]/homework/[homeworkId]">;

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).homework.title, robots: { index: false } };
}

/** The homework and everybody's work (request-time data). */
async function Works({ params }: Props) {
  await connection();
  const { lang, cohortId, homeworkId } = await params;
  if (!isLocale(lang)) notFound();
  const up = `/${lang}/teaching/${cohortId}`;
  const user = await requireUser(lang, `${up}/homework/${homeworkId}`);
  const [t, result] = await Promise.all([getDictionary(lang), getWorks(homeworkId)]);
  const h = t.homework;
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{h.unavailable}</p>;
  const hw = result.data;
  if (hw.cohort_id !== cohortId) notFound();
  const n = (value: number) => formatNumber(value, lang);
  // Admins come from the group's page in the admin area.
  const back = user.role === "admin" ? `/${lang}/admin/cohorts/${cohortId}` : up;
  return (
    <div className="flex flex-col gap-8">
      <header>
        <Link href={back} className="text-accent text-sm font-semibold">
          {lang === "ar" ? hw.cohort_name_ar : hw.cohort_name_en}
        </Link>
        <h1 className="font-display mt-2 text-4xl font-extrabold [overflow-wrap:anywhere]">
          <bdi>{hw.title}</bdi>
        </h1>
        <p className="text-ink-muted mt-1">
          {interpolate(h.lastDay, { date: formatDate(hw.last_day, lang, "UTC") })} ·{" "}
          {interpolate(h.counts, { done: n(hw.handed_in), total: n(hw.students) })}
        </p>
        <details className="mt-4">
          <summary className="text-accent cursor-pointer font-semibold">{h.body}</summary>
          <div className="mt-2 [overflow-wrap:anywhere]">
            <RichText text={hw.body} />
          </div>
        </details>
      </header>

      {hw.works.length === 0 && <p className="text-ink-muted">{h.nobody}</p>}
      <ul className="flex flex-col gap-5">
        {hw.works.map((w) => {
          const clean = w.files.filter((f) => f.status === "clean");
          const checking = w.files.filter((f) => f.status === "scanning");
          return (
            <li
              // Another version or answer is another form.
              key={`${w.id}-${w.status}-${w.answered_at}`}
              className="border-ink bg-surface flex min-w-0 flex-col gap-4 rounded-3xl border-2 p-6 [overflow-wrap:anywhere]"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="font-display text-xl font-bold">
                    <bdi>{w.name}</bdi>
                  </h2>
                  <p className="text-ink-muted text-sm">
                    {interpolate(h.handedInAt, {
                      time: formatDateTime(w.handed_in_at, lang, hw.timezone),
                    })}
                  </p>
                </div>
                <HomeworkStatus status={w.status} t={h} />
              </div>
              {w.text && <RichText text={w.text} />}
              {w.links.length > 0 && <RichText text={w.links.join("\n")} />}
              {clean.length > 0 && (
                <Downloads compact of="homework" files={clean} locale={lang} t={t.learn} />
              )}
              {checking.map((f) => (
                <p key={f.id} className="text-ink-muted text-sm">
                  <bdi>{f.name}</bdi> · {h.scanning}
                </p>
              ))}
              {/* The last answer, also above a new try. */}
              {w.answered_at && (
                <div className="bg-surface-2 rounded-2xl p-4">
                  <h3 className="mb-1 text-sm font-semibold">{h.yourAnswer}</h3>
                  {w.comment ? (
                    <RichText text={w.comment} />
                  ) : (
                    <p className="text-ink-muted text-sm">{h.noAnswerText}</p>
                  )}
                </div>
              )}
              <AnswerWork work={w} t={{ homework: h, errors: t.errors }} />
            </li>
          );
        })}
      </ul>

      {hw.missing.length > 0 && (
        <section>
          <h2 className="font-display text-xl font-bold">{h.missing}</h2>
          <ul className="mt-3 flex flex-wrap gap-2 text-sm">
            {hw.missing.map((name, i) => (
              <li key={`${name}-${i}`} className="bg-surface-2 rounded-full px-3 py-1">
                <bdi>{name}</bdi>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

export default function WorksPage(props: Props) {
  return (
    <section className="mx-auto w-full max-w-4xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Works {...props} />
      </Suspense>
    </section>
  );
}
