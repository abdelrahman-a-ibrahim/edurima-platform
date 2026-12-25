/**
 * Invitations of schools, universities and companies (#382). The email links
 * here without a secret: the API shows only those sent to the visitor's own,
 * confirmed email.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { AnswerInvitation } from "@/components/organisations/answer-invitation";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cairoToday } from "@/lib/family";
import { listChildren } from "@/lib/family-server";
import { interpolate } from "@/lib/format";
import { getMyInvitations } from "@/lib/organisations";
import { requireUser } from "@/lib/session";

/** Private page: titled, never indexed. */
export async function generateMetadata({ params }: PageProps<"/[lang]/join">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).join.title, robots: { index: false } };
}

/** The visitor's invitations (request-time data). */
async function Invitations({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const user = await requireUser(locale, `/${locale}/join`);
  const [invitations, children] = await Promise.all([getMyInvitations(), listChildren()]);
  const note = "border-stroke text-ink-muted rounded-2xl border-2 border-dashed p-6";
  if (!invitations.ok) return <p className={note}>{t.join.unavailable}</p>;
  if (invitations.data.length === 0) {
    return (
      <p className={note}>
        {interpolate(t.join.none, { login: user.email ?? user.username ?? "" })}
      </p>
    );
  }
  return (
    <ul className="flex flex-col gap-5">
      {invitations.data.map((i) => (
        <AnswerInvitation
          key={i.id}
          invitation={i}
          childAccounts={
            children.ok ? children.data.map(({ id, full_name }) => ({ id, full_name })) : []
          }
          locale={locale}
          today={cairoToday()}
          t={{ join: t.join, organisation: t.organisation, errors: t.errors }}
        />
      ))}
    </ul>
  );
}

export default async function JoinPage({ params }: PageProps<"/[lang]/join">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-2xl px-4 py-12">
      <h1 className="font-display text-4xl font-extrabold">{t.join.title}</h1>
      <p className="text-ink-muted mt-1 mb-8">{t.join.body}</p>
      <Suspense fallback={<div className="bg-surface-2 h-48 animate-pulse rounded-3xl" />}>
        <Invitations locale={lang} t={t} />
      </Suspense>
    </section>
  );
}
