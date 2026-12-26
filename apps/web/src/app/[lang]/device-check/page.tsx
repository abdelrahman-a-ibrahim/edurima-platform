/**
 * Device check (#467): sound, microphone, camera and connection, before a lecture.
 * Public, because the link in the reminder must work on a phone where nobody is
 * signed in. Of all pages only this one and the lecture may use the camera (lib/csp.ts).
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { DeviceCheck } from "@/components/device-check/device-check";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { jitsiDomain } from "@/lib/runtime-config";

type Props = PageProps<"/[lang]/device-check">;

/** A tool for students, not a page to find: never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).deviceCheck.title, robots: { index: false } };
}

/** The lecture server's address is known when the server runs, not when it is built. */
async function Checks({ params }: Props) {
  await connection();
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return <DeviceCheck domain={jitsiDomain()} locale={lang} t={t.deviceCheck} />;
}

export default async function DeviceCheckPage(props: Props) {
  const { lang } = await props.params;
  if (!isLocale(lang)) notFound();
  const t = (await getDictionary(lang)).deviceCheck;
  return (
    <section className="mx-auto flex w-full max-w-4xl flex-col gap-6 px-4 py-12">
      <header className="flex flex-col gap-3">
        <h1 className="font-display text-4xl font-extrabold">{t.title}</h1>
        <p className="text-ink-muted max-w-2xl">{t.body}</p>
        <p className="border-teal bg-teal/10 max-w-2xl rounded-xl border-2 p-3 font-semibold">
          {t.private}
        </p>
      </header>
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Checks {...props} />
      </Suspense>
      <p className="text-ink-muted text-sm">
        {t.still}{" "}
        <Link href={`/${lang}/help#ask`} className="text-accent font-semibold">
          {t.ask}
        </Link>
      </p>
    </section>
  );
}
