/**
 * Opens an instructor's account (#482): the link of an invitation, or of an
 * approved application, lands here. The shell is static; the rest is a client component.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AuthCard } from "@/components/auth/auth-card";
import { OpenAccount } from "@/components/teach/open-account";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

type Props = PageProps<"/[lang]/instructor-invitation">;

/** Personal page: titled, never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).teach.openTitle, robots: { index: false } };
}

export default async function Page({ params }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  // Only the strings the form needs are sent to the browser.
  const text = { auth: t.auth, errors: t.errors, teach: t.teach };

  return (
    <AuthCard title={t.teach.openTitle} sideTitle={t.teach.heroTitle} sideBody={t.teach.openSide}>
      {/* Reads the token in the URL, which is request data: render inside Suspense. */}
      <Suspense fallback={null}>
        <OpenAccount locale={lang} t={text} />
      </Suspense>
    </AuthCard>
  );
}
