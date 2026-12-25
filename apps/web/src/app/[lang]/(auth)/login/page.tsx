/**
 * Log in (#89). Redirects to the safe `next` page after success.
 * Offers Google sign-in when it is configured (#82).
 * The page shell is static; the form is a client component.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AuthCard } from "@/components/auth/auth-card";
import { GoogleSignIn } from "@/components/auth/google-sign-in";
import { LoginForm } from "@/components/auth/login-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { pageMetadata } from "@/lib/page-info";

export async function generateMetadata({ params }: PageProps<"/[lang]/login">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata("/login", lang);
}

export default async function Page({ params, searchParams }: PageProps<"/[lang]/login">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  // Only the strings the form needs are sent to the browser.
  const text = { auth: t.auth, errors: t.errors };

  return (
    <AuthCard title={t.auth.loginTitle} sideTitle={t.auth.sideTitle} sideBody={t.auth.sideBody}>
      <GoogleSignIn locale={lang} t={text} query={await searchParams} />
      {/* Reads the URL query (?token, ?next), which is request data: render inside Suspense. */}
      <Suspense fallback={null}>
        <LoginForm locale={lang} t={text} />
      </Suspense>
    </AuthCard>
  );
}
