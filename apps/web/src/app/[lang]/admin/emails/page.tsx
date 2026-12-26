/**
 * Emails that failed after every try (#488), to anybody. The team's morning email
 * links here; one person's emails are on their own page.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { EmailList } from "@/components/admin/email-list";
import { RetryEmails } from "@/components/admin/retry-emails";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listFailedEmails } from "@/lib/admin";
import { formatNumber, interpolate } from "@/lib/format";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/emails">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminEmails.title };
}

/** The list (request-time data). */
async function Failed({ locale }: { locale: Locale }) {
  await connection();
  const [t, result] = await Promise.all([getDictionary(locale), listFailedEmails()]);
  const e = t.adminEmails;
  if (!result.ok) return <p className="text-ink-muted mt-8">{e.unavailable}</p>;
  if (result.data.length === 0) {
    return (
      <p className="border-stroke text-ink-muted mt-8 rounded-2xl border-2 border-dashed p-8 text-center">
        {e.empty}
      </p>
    );
  }
  const ids = result.data.filter((x) => x.can_retry).map((x) => x.id);
  const texts = { adminEmails: e, errors: t.errors };
  return (
    <div className="mt-6 flex flex-col gap-5">
      {/* After an outage many fail together. */}
      {ids.length > 1 && (
        <RetryEmails
          // A new list is a new button.
          key={ids.join()}
          ids={ids}
          label={interpolate(e.againAll, { n: formatNumber(ids.length, locale) })}
          t={texts}
        />
      )}
      <section className="border-stroke bg-surface rounded-2xl border-2 p-5">
        <EmailList emails={result.data} withRecipient locale={locale} t={texts} />
      </section>
    </div>
  );
}

export default async function AdminEmailsPage({ params }: PageProps<"/[lang]/admin/emails">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminEmails.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminEmails.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <Failed locale={lang} />
      </Suspense>
    </div>
  );
}
