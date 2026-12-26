/** Admin settings (#474): what the team changes by itself, without a developer. */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { TeamInboxForm } from "@/components/admin/team-inbox-form";
import { TransferSettingsForm } from "@/components/admin/transfer-settings-form";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getTeamInbox, getTransferSettings } from "@/lib/admin";

type Props = PageProps<"/[lang]/admin/settings">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminSettings.title };
}

/** The forms with what is set now (request-time data). */
async function Forms({ locale }: { locale: Locale }) {
  await connection();
  const [t, inbox, transfers] = await Promise.all([
    getDictionary(locale),
    getTeamInbox(),
    getTransferSettings(),
  ]);
  if (!inbox.ok || !transfers.ok)
    return <p className="text-ink-muted mt-8">{t.adminSettings.unavailable}</p>;
  return (
    <>
      <TransferSettingsForm
        initial={transfers.data}
        t={{ adminTransfers: t.adminTransfers, errors: t.errors }}
      />
      <TeamInboxForm
        initial={inbox.data}
        t={{ adminSettings: t.adminSettings, errors: t.errors }}
      />
    </>
  );
}

export default async function AdminSettings({ params }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = (await getDictionary(lang)).adminSettings;
  return (
    <div className="max-w-2xl">
      <h1 className="font-display text-3xl font-extrabold">{t.title}</h1>
      <p className="text-ink-muted mt-1">{t.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-96 animate-pulse rounded-3xl" />}>
        <Forms locale={lang} />
      </Suspense>
    </div>
  );
}
