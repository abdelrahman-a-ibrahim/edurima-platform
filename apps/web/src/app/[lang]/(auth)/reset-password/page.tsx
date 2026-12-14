/**
 * Reset password (#91): the link from the reset email lands here.
 * The page shell is static; the form is a client component.
 */
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AuthCard } from "@/components/auth/auth-card";
import { ResetPasswordForm } from "@/components/auth/reset-password-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export default async function Page({ params }: PageProps<"/[lang]/reset-password">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  // Only the strings the form needs are sent to the browser.
  const text = { auth: t.auth, errors: t.errors };

  return (
    <AuthCard title={t.auth.resetTitle} sideTitle={t.auth.sideTitle} sideBody={t.auth.sideBody}>
      {/* Reads the URL query (?token, ?next), which is request data: render inside Suspense. */}
      <Suspense fallback={null}>
        <ResetPasswordForm locale={lang} t={text} />
      </Suspense>
    </AuthCard>
  );
}
