/**
 * Log in (#89), as a student or as an instructor (#482, `?as=instructor`).
 * Redirects to the safe `next` page after success. Offers students Google sign-in
 * when it is configured (#82); instructors always use a password and a second step.
 * The page shell is static; the form is a client component.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AuthCard } from "@/components/auth/auth-card";
import { GoogleSignIn } from "@/components/auth/google-sign-in";
import { LoginAs } from "@/components/auth/login-as";
import { LoginForm } from "@/components/auth/login-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { loginSide } from "@/lib/login-side";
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
  const query = await searchParams;
  const side = loginSide(query, lang);

  return (
    <AuthCard title={t.auth.loginTitle} sideTitle={t.auth.sideTitle} sideBody={t.auth.sideBody}>
      <LoginAs locale={lang} t={text} side={side} next={query.next} />
      {side === "student" && <GoogleSignIn locale={lang} t={text} query={query} />}
      {/* Reads the URL query (?token, ?next), which is request data: render inside Suspense. */}
      <Suspense fallback={null}>
        {/* A new form for each side, so an error of one doesn't stay on the other. */}
        <LoginForm key={side} locale={lang} side={side} teach={t.teach.title} t={text} />
      </Suspense>
    </AuthCard>
  );
}
