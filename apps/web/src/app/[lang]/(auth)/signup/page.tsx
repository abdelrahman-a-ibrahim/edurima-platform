/**
 * Create an account (#88). Shows "check your email" after submitting.
 * Offers Google sign-in when it is configured (#82).
 * The page shell is static; the form is a client component.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { AgeNote } from "@/components/auth/age-note";
import { AuthCard } from "@/components/auth/auth-card";
import { GoogleSignIn } from "@/components/auth/google-sign-in";
import { SignupForm } from "@/components/auth/signup-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getFamilyRules } from "@/lib/family-server";
import { pageMetadata } from "@/lib/page-info";

export async function generateMetadata({ params }: PageProps<"/[lang]/signup">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata("/signup", lang);
}

export default async function Page({ params, searchParams }: PageProps<"/[lang]/signup">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  // Only the strings the form needs are sent to the browser.
  const text = { auth: t.auth, errors: t.errors };

  // The API refuses a missing tick; the age itself is only text here, so a
  // default is fine while the API can't be reached.
  const age = (await getFamilyRules())?.consent_age ?? 15;

  return (
    <AuthCard title={t.auth.signupTitle} sideTitle={t.auth.sideTitle} sideBody={t.auth.sideBody}>
      <GoogleSignIn locale={lang} t={text} query={await searchParams} />
      <SignupForm locale={lang} age={age} t={text} />
      <AgeNote locale={lang} age={age} t={text} />
    </AuthCard>
  );
}
