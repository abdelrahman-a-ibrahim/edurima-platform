/** One homework, for its student (#456): what to do, the answer, and the student's work. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { RichText } from "@/components/community/rich-text";
import { HandIn } from "@/components/homework/hand-in";
import { HomeworkStatus } from "@/components/homework/homework-list";
import { Downloads } from "@/components/learning/downloads";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { formatDate, formatDateTime, interpolate } from "@/lib/format";
import { getHomework } from "@/lib/homework";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/homework/[id]">;

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).homework.title, robots: { index: false } };
}

/** The homework (request-time data). */
async function Homework({ params }: Props) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  await requireUser(lang, `/${lang}/homework/${id}`);
  const [t, result] = await Promise.all([getDictionary(lang), getHomework(id)]);
  const h = t.homework;
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{h.unavailable}</p>;
  const hw = result.data;
  const h2 = "font-display mb-3 text-2xl font-bold";
  return (
    <div className="flex flex-col gap-8">
      <header>
        <Link
          href={`/${lang}/dashboard#group-${hw.cohort_id}`}
          className="text-accent text-sm font-semibold"
        >
          {h.back}
        </Link>
        <h1 className="font-display mt-2 text-4xl font-extrabold [overflow-wrap:anywhere]">
          <bdi>{hw.title}</bdi>
        </h1>
        <p className="text-ink-muted mt-1">
          {lang === "ar" ? hw.cohort_name_ar : hw.cohort_name_en}
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <HomeworkStatus status={hw.status} t={h} />
          <span className="text-ink-muted text-sm">
            {interpolate(h.lastDay, { date: formatDate(hw.last_day, lang, "UTC") })}
          </span>
        </div>
      </header>

      <div className="[overflow-wrap:anywhere]">
        <RichText text={hw.body} />
      </div>

      {/* The answer stays while the student works on the next try. */}
      {(hw.status === "accepted" || hw.comment) && (
        <section className="border-ink bg-surface-2 rounded-3xl border-2 p-6">
          <h2 className={h2}>{h.answer}</h2>
          {hw.status === "accepted" && <p className="mb-2 font-semibold">{h.accepted}</p>}
          {hw.comment && <RichText text={hw.comment} />}
        </section>
      )}

      <section>
        <h2 className={h2}>{h.yourWork}</h2>
        {hw.handed_in_at && (
          <p className="text-ink-muted mb-3 text-sm">
            {interpolate(h.handedInAt, {
              time: formatDateTime(hw.handed_in_at, lang, "Africa/Cairo"),
            })}
            {hw.status === "handed_in" && ` · ${hw.open ? h.canChange : h.waitClosed}`}
          </p>
        )}
        {hw.open ? (
          <HandIn
            homework={hw}
            locale={lang}
            t={{ homework: h, adminFiles: t.adminFiles, errors: t.errors }}
          />
        ) : hw.handed_in_at ? (
          <div className="border-stroke bg-surface flex flex-col gap-4 rounded-3xl border-2 p-6 [overflow-wrap:anywhere]">
            {hw.text && <RichText text={hw.text} />}
            {hw.links.length > 0 && <RichText text={hw.links.join("\n")} />}
            {hw.files.length > 0 && (
              <Downloads
                compact
                of="homework"
                files={hw.files.filter((f) => f.status === "clean")}
                locale={lang}
                t={t.learn}
              />
            )}
          </div>
        ) : (
          <p className="text-ink-muted">{h.closed}</p>
        )}
      </section>
    </div>
  );
}

export default function HomeworkPage(props: Props) {
  return (
    <section className="mx-auto w-full max-w-3xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Homework {...props} />
      </Suspense>
    </section>
  );
}
