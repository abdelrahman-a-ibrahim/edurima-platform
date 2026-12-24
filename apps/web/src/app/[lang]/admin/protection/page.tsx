/**
 * Accounts to review (#169): people whose app reported several attempts to
 * record paid videos. The admin decides what to do; "Reviewed" takes the
 * account off the list, and new attempts start counting from zero.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CaptureReviewed } from "@/components/admin/capture-reviewed";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listCaptureReviews } from "@/lib/admin";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";

/** Product names: the same in both languages. */
const PLATFORMS: Record<string, string> = {
  ios: "iOS",
  android: "Android",
  windows: "Windows",
  macos: "macOS",
};

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/protection">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminProtection.title };
}

/** The list (request-time data). */
async function Accounts({ locale }: { locale: Locale }) {
  await connection();
  const [t, result] = await Promise.all([getDictionary(locale), listCaptureReviews()]);
  const a = t.adminProtection;
  if (!result.ok) return <p className="text-ink-muted mt-8">{a.unavailable}</p>;
  if (result.data.length === 0) {
    return (
      <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
        {a.empty}
      </p>
    );
  }
  const when = (iso: string) => formatDateTime(iso, locale, "Africa/Cairo");
  return (
    <ul className="mt-6 flex flex-col gap-4">
      {result.data.map((row) => (
        <li
          key={row.user_id}
          className="border-stroke bg-surface flex flex-wrap items-center justify-between gap-4 rounded-2xl border-2 p-5"
        >
          <div className="flex min-w-0 flex-col gap-1">
            <p className="font-semibold">
              <bdi>{row.name}</bdi>
            </p>
            <p className="text-ink-muted text-sm break-all">
              <bdi dir="ltr">{row.email}</bdi>
            </p>
            <p className="text-sm font-semibold">
              {interpolate(a.attempts, { n: formatNumber(row.attempts, locale) })}
              {" · "}
              <bdi dir="ltr">{row.platforms.map((p) => PLATFORMS[p] ?? p).join(", ")}</bdi>
            </p>
            <p className="text-ink-muted text-sm">
              {interpolate(a.between, { first: when(row.first_at), last: when(row.last_at) })}
            </p>
          </div>
          <CaptureReviewed
            userId={row.user_id}
            t={{ adminProtection: t.adminProtection, errors: t.errors }}
          />
        </li>
      ))}
    </ul>
  );
}

export default async function AdminProtectionPage({
  params,
}: PageProps<"/[lang]/admin/protection">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminProtection.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminProtection.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <Accounts locale={lang} />
      </Suspense>
    </div>
  );
}
