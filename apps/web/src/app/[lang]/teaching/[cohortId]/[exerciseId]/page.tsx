/** One exercise in one group: best tries, who is still missing, hard questions (#405). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { ExerciseResultsView } from "@/components/exercises/results";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { requireUser } from "@/lib/session";
import { getGroupExercise } from "@/lib/teaching";

type Props = PageProps<"/[lang]/teaching/[cohortId]/[exerciseId]">;

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).teaching.title, robots: { index: false } };
}

/** The results (request-time data). */
async function Exercise({ params }: Props) {
  await connection();
  const { lang, cohortId, exerciseId } = await params;
  if (!isLocale(lang)) notFound();
  const up = `/${lang}/teaching/${cohortId}`;
  await requireUser(lang, `${up}/${exerciseId}`);
  const [t, result] = await Promise.all([
    getDictionary(lang),
    getGroupExercise(cohortId, exerciseId),
  ]);
  const g = t.teaching;
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{g.unavailable}</p>;
  const found = result.data;
  const ar = lang === "ar";
  return (
    <>
      <Link href={up} className="text-accent text-sm font-semibold">
        {ar ? found.group_name_ar : found.group_name_en}
      </Link>
      <h1 className="font-display mt-2 text-4xl font-extrabold">
        {ar ? found.title_ar : found.title_en}
      </h1>
      <ExerciseResultsView results={found} locale={lang} t={t.adminExercises} />
      {found.waiting.length > 0 && (
        <section className="mt-10">
          <h2 className="font-display text-xl font-bold">{g.waiting}</h2>
          <ul className="mt-3 flex flex-wrap gap-2 text-sm">
            {found.waiting.map((name, i) => (
              <li key={`${name}-${i}`} className="bg-surface-2 rounded-full px-3 py-1">
                <bdi>{name}</bdi>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

export default function GroupExercisePage(props: Props) {
  return (
    <section className="mx-auto w-full max-w-5xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Exercise {...props} />
      </Suspense>
    </section>
  );
}
