/**
 * /recordings/[sessionId] (#163): watch a past lecture's recording.
 *
 * The server checks login and finds the lecture in the student's own cohorts
 * (for its title). The API checks enrollment again every time the player asks
 * for a streaming URL (see RecordingPlayer).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { RecordingPlayer } from "@/components/learning/recording-player";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { formatNumber, interpolate } from "@/lib/format";
import { getMyCohorts } from "@/lib/learning";
import { requireUser } from "@/lib/session";

type Params = PageProps<"/[lang]/recordings/[sessionId]">["params"];

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return { title: t.recording.title, robots: { index: false } };
}

/** Checks login, finds the lecture, then hands over to the client player. */
async function Recording({ params }: { params: Params }) {
  await connection();
  const { lang, sessionId } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  const user = await requireUser(locale, `/${locale}/recordings/${sessionId}`);
  const [t, cohorts] = await Promise.all([getDictionary(locale), getMyCohorts()]);

  // Only lectures of the student's own cohorts that have a recording.
  const found = cohorts.ok
    ? cohorts.data
        .flatMap((c) => c.sessions.map((s) => ({ cohort: c, lecture: s })))
        .find(({ lecture }) => lecture.id === sessionId && lecture.has_recording)
    : undefined;
  if (cohorts.ok && !found) notFound();
  const ar = locale === "ar";

  return (
    <div className="flex flex-col gap-4">
      <Link href={`/${locale}/dashboard`} className="text-accent text-sm font-semibold">
        {t.recording.back}
      </Link>
      {found && (
        <header>
          <p className="text-ink-muted text-sm">
            {ar ? found.cohort.name_ar : found.cohort.name_en} ·{" "}
            {interpolate(t.learning.lecture, { n: formatNumber(found.lecture.position, locale) })}
          </p>
          <h1 className="font-display text-3xl font-extrabold">
            {ar ? found.lecture.title_ar : found.lecture.title_en}
          </h1>
        </header>
      )}
      {/* The API refuses these to the web too (#170); admins can preview. */}
      {found?.cohort.app_only && user.role !== "admin" ? (
        <p className="border-stroke rounded-3xl border-2 border-dashed p-10 text-center">
          {t.recording.inApp}
        </p>
      ) : (
        <RecordingPlayer
          sessionId={sessionId}
          locale={locale}
          t={{ recording: t.recording, player: t.player }}
        />
      )}
    </div>
  );
}

export default function RecordingPage({ params }: PageProps<"/[lang]/recordings/[sessionId]">) {
  return (
    <section className="mx-auto w-full max-w-5xl px-4 py-6">
      <Suspense fallback={<div className="bg-surface-2 aspect-video animate-pulse rounded-3xl" />}>
        <Recording params={params} />
      </Suspense>
    </section>
  );
}
