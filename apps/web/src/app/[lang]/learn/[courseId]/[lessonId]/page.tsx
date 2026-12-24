/**
 * /learn/[courseId]/[lessonId] (#15): watch a lesson, download its files, go
 * on to the next one.
 *
 * The server finds the lesson in the student's own course. The API checks
 * access again for the stream, the progress and every download.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { LessonDownloads } from "@/components/learning/lesson-downloads";
import { lessonNote } from "@/components/learning/lesson-list";
import { LessonPlayer } from "@/components/learning/lesson-player";
import { ButtonLink } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { formatNumber, interpolate } from "@/lib/format";
import { getAttachments, getMyCourse } from "@/lib/learning";
import { requireUser } from "@/lib/session";

type Params = PageProps<"/[lang]/learn/[courseId]/[lessonId]">["params"];

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).learn.recorded, robots: { index: false } };
}

/** The lesson (request-time data). */
async function Lesson({ params }: { params: Params }) {
  await connection();
  const { lang, courseId, lessonId } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  const here = `/${locale}/learn/${courseId}`;
  await requireUser(locale, `${here}/${lessonId}`);
  const [t, result] = await Promise.all([getDictionary(locale), getMyCourse(courseId)]);
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{t.learn.unavailable}</p>;
  const course = result.data;
  const index = course.lessons.findIndex((l) => l.id === lessonId);
  const lesson = course.lessons[index];
  if (!lesson) notFound();
  const files = lesson.released ? await getAttachments(lesson.id) : [];
  const ar = locale === "ar";
  const before = course.lessons[index - 1];
  const after = course.lessons[index + 1];

  return (
    <div className="flex flex-col gap-6">
      <header>
        <Link href={here} className="text-accent text-sm font-semibold">
          {ar ? course.title_ar : course.title_en}
        </Link>
        <p className="text-ink-muted mt-3 text-sm">
          {interpolate(t.learn.lesson, { n: formatNumber(lesson.position, locale) })}
        </p>
        <h1 className="font-display text-3xl font-extrabold">
          {ar ? lesson.title_ar : lesson.title_en}
        </h1>
      </header>

      {lesson.playable ? (
        // The key gives every lesson its own player and progress.
        <LessonPlayer
          key={lesson.id}
          lessonId={lesson.id}
          position={lesson.position_seconds}
          duration={lesson.duration_seconds ?? 0}
          initiallyDone={lesson.completed}
          t={{ learn: t.learn, player: t.player }}
        />
      ) : (
        <p className="border-stroke rounded-3xl border-2 border-dashed p-10 text-center">
          {lessonNote(lesson, locale, t.learn)}
        </p>
      )}

      {files.length > 0 && <LessonDownloads files={files} locale={locale} t={t.learn} />}

      {/* Previous and next lesson; a locked one only says when it opens. */}
      <nav className="border-stroke flex flex-wrap items-center justify-between gap-3 border-t-2 pt-6">
        {before?.released ? (
          <ButtonLink href={`${here}/${before.id}`} variant="secondary">
            {t.learn.previous}
          </ButtonLink>
        ) : (
          <span />
        )}
        {after &&
          (after.released ? (
            <ButtonLink href={`${here}/${after.id}`}>{t.learn.next}</ButtonLink>
          ) : (
            <p className="text-ink-muted text-sm">
              {t.learn.next}: {lessonNote(after, locale, t.learn)}
            </p>
          ))}
      </nav>
    </div>
  );
}

export default function LessonPage({ params }: PageProps<"/[lang]/learn/[courseId]/[lessonId]">) {
  return (
    <section className="mx-auto w-full max-w-5xl px-4 py-8">
      <Suspense fallback={<div className="bg-surface-2 aspect-video animate-pulse rounded-3xl" />}>
        <Lesson params={params} />
      </Suspense>
    </section>
  );
}
