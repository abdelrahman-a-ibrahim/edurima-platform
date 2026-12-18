/**
 * /live/[sessionId] (#129): the live lecture room for an enrolled student.
 * Login is checked on the server; the API checks enrollment and the join
 * window when it issues the personal Jitsi ticket (see LiveRoom). The
 * instructor and admins also get the lecture controls (#133).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { LiveRoom } from "@/components/learning/live-room";
import { StaffControls } from "@/components/learning/staff-controls";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { requireUser } from "@/lib/session";

type Params = PageProps<"/[lang]/live/[sessionId]">["params"];

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return { title: t.live.title, robots: { index: false } };
}

/** Checks login, then hands over to the client room. */
async function Room({ params }: { params: Params }) {
  await connection();
  const { lang, sessionId } = await params;
  if (!isLocale(lang)) notFound();
  const locale: Locale = lang;
  const user = await requireUser(locale, `/${locale}/live/${sessionId}`);
  const t = await getDictionary(locale);
  return (
    <div className="flex flex-col gap-3">
      <Link href={`/${locale}/dashboard`} className="text-accent text-sm font-semibold">
        {t.live.back}
      </Link>
      {/* Start and end buttons for staff; the API checks they teach this cohort. */}
      {user.role !== "student" && (
        <StaffControls sessionId={sessionId} locale={locale} t={{ live: t.live }} />
      )}
      <LiveRoom sessionId={sessionId} locale={locale} t={{ live: t.live }} />
    </div>
  );
}

export default function LivePage({ params }: PageProps<"/[lang]/live/[sessionId]">) {
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-6">
      <Suspense fallback={<div className="bg-surface-2 h-[70vh] animate-pulse rounded-3xl" />}>
        <Room params={params} />
      </Suspense>
    </section>
  );
}
