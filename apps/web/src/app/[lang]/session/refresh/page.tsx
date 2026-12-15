/**
 * /session/refresh?next=...: renews an expired access token, then continues
 * to `next` (see lib/session.ts requireUser and SessionRefresh). Not indexed.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { SessionRefresh } from "@/components/session/session-refresh";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export const metadata: Metadata = { robots: { index: false } };

export default async function SessionRefreshPage({ params }: PageProps<"/[lang]/session/refresh">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-xl px-4 py-24">
      {/* useSearchParams() is request data: inside Suspense. */}
      <Suspense fallback={<p className="text-ink-muted text-center">{t.session.refreshing}</p>}>
        <SessionRefresh locale={lang} text={t.session.refreshing} />
      </Suspense>
    </section>
  );
}
