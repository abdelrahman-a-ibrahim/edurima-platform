/** The groups an instructor teaches (#405). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { formatDate, formatNumber, interpolate } from "@/lib/format";
import { requireUser } from "@/lib/session";
import { getTaughtGroups } from "@/lib/teaching";

type Props = PageProps<"/[lang]/teaching">;

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).teaching.title, robots: { index: false } };
}

/** One card for each group (request-time data). */
async function Groups({ params }: Props) {
  await connection();
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const user = await requireUser(lang, `/${lang}/teaching`);
  // Nothing here is for a student.
  if (user.role === "student") redirect(`/${lang}/dashboard`);
  const [t, groups] = await Promise.all([getDictionary(lang), getTaughtGroups()]);
  const g = t.teaching;
  const ar = lang === "ar";
  const n = (value: number) => formatNumber(value, lang);
  const note = "border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-6";
  return (
    <>
      <div className="mb-8 flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-display text-4xl font-extrabold">{g.title}</h1>
        {/* What visitors read about them (#466). */}
        <Link href={`/${lang}/teaching/profile`} className="text-accent font-semibold">
          {t.instructors.mine}
        </Link>
      </div>
      {!groups.ok && <p className={note}>{g.unavailable}</p>}
      {groups.ok && groups.data.length === 0 && <p className={note}>{g.none}</p>}
      {groups.ok && groups.data.length > 0 && (
        <ul className="grid gap-4 sm:grid-cols-2">
          {groups.data.map((x) => (
            <li key={x.id}>
              <Link
                href={`/${lang}/teaching/${x.id}`}
                className="border-stroke bg-surface hover:border-ink block h-full rounded-2xl border-2 p-5"
              >
                <span className="text-ink-muted block text-sm">
                  {ar ? x.course_title_ar : x.course_title_en}
                </span>
                <span className="font-display block text-lg font-bold">
                  {ar ? x.name_ar : x.name_en}
                </span>
                <span className="text-ink-muted mt-2 block text-sm">
                  {interpolate(g.startsOn, { date: formatDate(x.starts_on, lang, "UTC") })}
                </span>
                <span className="text-ink-muted block text-sm">
                  {interpolate(g.counts, { students: n(x.students), exercises: n(x.exercises) })}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export default function TeachingPage(props: Props) {
  return (
    <section className="mx-auto w-full max-w-5xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Groups {...props} />
      </Suspense>
    </section>
  );
}
