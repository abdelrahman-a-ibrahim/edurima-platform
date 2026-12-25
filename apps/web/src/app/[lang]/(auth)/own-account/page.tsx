/**
 * An account becomes its student's own at 18 (#412): the link from the email
 * lands here. The guardian or school may know the old password, so the student
 * chooses a new one.
 * The page shell is static; the form is a client component.
 */
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AuthCard } from "@/components/auth/auth-card";
import { ResetPasswordForm } from "@/components/auth/reset-password-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export default async function Page({ params }: PageProps<"/[lang]/own-account">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  // Only the strings the form needs are sent to the browser.
  const text = { auth: t.auth, errors: t.errors };

  return (
    <AuthCard title={t.auth.ownTitle} sideTitle={t.auth.sideTitle} sideBody={t.auth.sideBody}>
      <p className="text-ink-muted mb-4 text-sm">{t.auth.ownBody}</p>
      {/* Reads the URL query (?token, ?next), which is request data: render inside Suspense. */}
      <Suspense fallback={null}>
        <ResetPasswordForm locale={lang} ownAccount t={text} />
      </Suspense>
    </AuthCard>
  );
}
