/** How a class is doing (#384), for its teachers and the organisation's managers. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import {
  ClassNumbers,
  ExerciseTable,
  StudentPanel,
  StudentTable,
} from "@/components/organisations/class-progress";
import { buttonClass } from "@/components/ui/button";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getClassProgress, secondStepPath } from "@/lib/organisations";
import { publicApiUrl } from "@/lib/runtime-config";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/organisations/[id]/classes/[classId]/progress">;

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).classProgress.title, robots: { index: false } };
}

/** The numbers (request-time data). */
async function Progress({ params, searchParams }: Props) {
  await connection();
  const [{ lang, id, classId }, { student }] = await Promise.all([params, searchParams]);
  if (!isLocale(lang)) notFound();
  const up = `/${lang}/organisations/${id}/classes/${classId}`;
  await requireUser(lang, `${up}/progress`);
  const [t, result] = await Promise.all([getDictionary(lang), getClassProgress(classId)]);
  const p = t.classProgress;
  if (!result.ok && result.reason === "missing") notFound();
  // Staff show who they are twice before they see students (#402).
  if (!result.ok && result.reason === "second_step")
    redirect(secondStepPath(lang, `${up}/progress`));
  if (!result.ok) return <p className="text-ink-muted">{t.organisation.unavailable}</p>;
  const found = result.data;
  // The address names both: a class of another organisation doesn't belong here.
  if (found.organisation_id !== id) notFound();
  const chosen = found.students.find((s) => s.member_id === student);
  const shared = { data: found, locale: lang, t: p };
  return (
    <div className="flex flex-col gap-10">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <Link href={up} className="text-accent text-sm font-semibold">
            <bdi>{found.organisation_name}</bdi> · <bdi>{found.name}</bdi>
          </Link>
          <h1 className="font-display mt-2 text-4xl font-extrabold">{p.title}</h1>
        </div>
        {found.students.length > 0 && (
          <a
            href={`${publicApiUrl()}/classes/${classId}/progress.csv?locale=${lang}`}
            className={buttonClass("secondary")}
          >
            {p.export}
          </a>
        )}
      </header>
      {found.students.length === 0 ? (
        <p className="border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-6">
          {p.noStudents}
        </p>
      ) : (
        <>
          <ClassNumbers {...shared} />
          {chosen && <StudentPanel {...shared} student={chosen} />}
          <StudentTable {...shared} chosen={chosen?.member_id} />
          <ExerciseTable {...shared} />
        </>
      )}
    </div>
  );
}

export default function ClassProgressPage(props: Props) {
  return (
    <section className="mx-auto w-full max-w-5xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Progress {...props} />
      </Suspense>
    </section>
  );
}
