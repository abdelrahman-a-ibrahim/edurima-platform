/**
 * Email confirmation (#90): the link from the verification email lands here.
 * The page shell is static; the form is a client component.
 */
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AuthCard } from "@/components/auth/auth-card";
import { VerifyEmail } from "@/components/auth/verify-email";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export default async function Page({ params }: PageProps<"/[lang]/verify-email">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  // Only the strings the form needs are sent to the browser.
  const text = { auth: t.auth, errors: t.errors };

  return (
    <AuthCard title={t.auth.verifyTitle} sideTitle={t.auth.sideTitle} sideBody={t.auth.sideBody}>
      {/* Reads the URL query (?token, ?next), which is request data: render inside Suspense. */}
      <Suspense fallback={null}>
        <VerifyEmail locale={lang} t={text} />
      </Suspense>
    </AuthCard>
  );
}
