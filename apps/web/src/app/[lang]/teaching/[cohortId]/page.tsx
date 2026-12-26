/**
 * One group, for its instructor: its lectures with their files (#424) and what
 * the students said about them (#437),
 * messages to its students (#433), its homework (#456), its exercises and its students in numbers (#405).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { GiveHomework } from "@/components/homework/give-homework";
import { LectureFeedback } from "@/components/teaching/lecture-feedback";
import { LectureFiles } from "@/components/teaching/lecture-files";
import { WriteToGroup } from "@/components/teaching/write-to-group";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";
import { getGroupHomework } from "@/lib/homework";
import { getMyCohorts } from "@/lib/learning";
import { requireUser } from "@/lib/session";
import { getGroupFeedback, getGroupResults } from "@/lib/teaching";

type Props = PageProps<"/[lang]/teaching/[cohortId]">;

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).teaching.title, robots: { index: false } };
}

/** Heads of a table; the cells follow in the same order. */
function Heads({ labels }: { labels: string[] }) {
  return (
    <thead>
      <tr className="border-stroke border-b-2">
        {labels.map((label) => (
          <th key={label} scope="col" className="px-3 py-2 text-start font-semibold">
            {label}
          </th>
        ))}
      </tr>
    </thead>
  );
}

/** Both tables (request-time data). */
async function Group({ params }: Props) {
  await connection();
  const { lang, cohortId } = await params;
  if (!isLocale(lang)) notFound();
  const here = `/${lang}/teaching/${cohortId}`;
  await requireUser(lang, here);
  const [t, result, mine, feedback, homework] = await Promise.all([
    getDictionary(lang),
    getGroupResults(cohortId),
    getMyCohorts(),
    getGroupFeedback(cohortId),
    getGroupHomework(cohortId),
  ]);
  const g = t.teaching;
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{g.unavailable}</p>;
  const group = result.data;
  // The schedule comes with "my groups"; taught groups are among them.
  const own = mine.ok ? mine.data.find((c) => c.id === cohortId) : undefined;
  const lectures = own?.sessions ?? [];
  const said = new Map(feedback.ok ? feedback.data.map((x) => [x.session_id, x]) : []);
  const ar = lang === "ar";
  const n = (value: number) => formatNumber(value, lang);
  const of = (value: number, total: number) =>
    interpolate(t.adminExercises.outOf, { n: n(value), total: n(total) });
  return (
    <div className="flex flex-col gap-10">
      <header>
        <Link href={`/${lang}/teaching`} className="text-accent text-sm font-semibold">
          {g.title}
        </Link>
        <h1 className="font-display mt-2 text-4xl font-extrabold">
          {ar ? group.name_ar : group.name_en}
        </h1>
        <p className="text-ink-muted mt-1">{ar ? group.course_title_ar : group.course_title_en}</p>
      </header>

      {/* Lectures: add the slides and code students download. */}
      <section>
        <h2 className="font-display text-2xl font-bold">{g.lectures}</h2>
        {!mine.ok && <p className="text-ink-muted mt-2">{g.unavailable}</p>}
        {mine.ok && lectures.length === 0 && <p className="text-ink-muted mt-2">{g.noLectures}</p>}
        <ol className="mt-3 flex flex-col gap-2">
          {lectures.map((s) => (
            <li key={s.id} className="border-stroke bg-surface rounded-2xl border-2 p-4">
              <p className="font-semibold">
                {n(s.position)}. {ar ? s.title_ar : s.title_en}
              </p>
              <p className="text-ink-muted text-sm">
                {formatDateTime(s.starts_at, lang, group.timezone)}
                {s.status === "cancelled" ? ` · ${t.adminCohorts.statusCancelled}` : ""}
              </p>
              {s.status !== "cancelled" && (
                <LectureFiles
                  sessionId={s.id}
                  locale={lang}
                  t={{ adminFiles: t.adminFiles, errors: t.errors }}
                />
              )}
              {said.has(s.id) && (
                <LectureFeedback feedback={said.get(s.id)!} locale={lang} f={t.feedback} />
              )}
            </li>
          ))}
        </ol>
      </section>

      {/* Messages to all its students (#433). */}
      {own && (
        <section>
          <h2 className="font-display mb-3 text-2xl font-bold">{t.groupMessages.write}</h2>
          <WriteToGroup
            cohortId={cohortId}
            initial={own.messages}
            locale={lang}
            timeZone={group.timezone}
            t={{ groupMessages: t.groupMessages, errors: t.errors }}
          />
        </section>
      )}

      {/* Homework: give it, and read what came in (#456). */}
      <section id="homework" className="scroll-mt-24">
        <h2 className="font-display mb-3 text-2xl font-bold">{t.homework.give}</h2>
        {homework ? (
          <GiveHomework
            cohortId={cohortId}
            initial={homework}
            locale={lang}
            t={{ homework: t.homework, errors: t.errors }}
          />
        ) : (
          <p className="text-ink-muted">{t.homework.unavailable}</p>
        )}
      </section>

      {/* Exercises: how many of the group tried and solved each one. */}
      <section>
        <h2 className="font-display text-2xl font-bold">{g.exercises}</h2>
        {group.exercise_rows.length === 0 && <p className="text-ink-muted mt-2">{g.noExercises}</p>}
        {group.exercise_rows.length > 0 && (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <Heads labels={[g.exercise, g.opens, g.tried, g.solved]} />
              <tbody>
                {group.exercise_rows.map((e) => (
                  <tr key={e.id} className="border-stroke border-b">
                    <td className="px-3 py-2">
                      <Link href={`${here}/${e.id}`} className="text-accent font-semibold">
                        {ar ? e.title_ar : e.title_en}
                      </Link>
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {e.after_lecture === null
                        ? g.fromStart
                        : interpolate(t.adminExercises.lectureShort, { n: n(e.after_lecture) })}
                    </td>
                    <td className="px-3 py-2">{of(e.tried, group.students)}</td>
                    <td className="px-3 py-2">{of(e.solved, group.students)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Students: how far each one is over all the exercises. */}
      <section>
        <h2 className="font-display text-2xl font-bold">{g.students}</h2>
        {group.student_rows.length === 0 && <p className="text-ink-muted mt-2">{g.noStudents}</p>}
        {group.student_rows.length > 0 && (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <Heads labels={[t.adminExercises.student, g.tried, g.solved, g.lastActivity]} />
              <tbody>
                {group.student_rows.map((s) => (
                  <tr key={s.user_id} className="border-stroke border-b">
                    <td className="px-3 py-2">
                      <bdi>{s.name}</bdi>
                    </td>
                    <td className="px-3 py-2">{of(s.tried, group.exercises)}</td>
                    <td className="px-3 py-2">{of(s.solved, group.exercises)}</td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {s.last_at ? formatDateTime(s.last_at, lang, group.timezone) : g.notYet}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

export default function GroupPage(props: Props) {
  return (
    <section className="mx-auto w-full max-w-5xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Group {...props} />
      </Suspense>
    </section>
  );
}
