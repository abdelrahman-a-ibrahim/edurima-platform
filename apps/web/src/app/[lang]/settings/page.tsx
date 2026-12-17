/**
 * Account settings (#226): name and email language, and changing the
 * password (#251). Login required; linked
 * from the account menu and from the footer of every email.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { PasswordForm } from "@/components/settings/password-form";
import { SettingsForm } from "@/components/settings/settings-form";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { requireUser } from "@/lib/session";

/** Private page: titled, never indexed. */
export async function generateMetadata({
  params,
}: PageProps<"/[lang]/settings">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).settings.title, robots: { index: false } };
}

/** The form with the visitor's own data (request-time). */
async function Settings({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const user = await requireUser(locale, `/${locale}/settings`);
  return (
    <div className="flex flex-col gap-8">
      <SettingsForm user={user} t={{ settings: t.settings, errors: t.errors }} />
      <PasswordForm t={{ settings: t.settings, errors: t.errors, auth: t.auth }} />
    </div>
  );
}

export default async function SettingsPage({ params }: PageProps<"/[lang]/settings">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-2xl px-4 py-12">
      <h1 className="font-display text-4xl font-extrabold">{t.settings.title}</h1>
      <p className="text-ink-muted mt-1 mb-8">{t.settings.body}</p>
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Settings locale={lang} t={t} />
      </Suspense>
    </section>
  );
}
