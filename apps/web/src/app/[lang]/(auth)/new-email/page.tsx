/**
 * Confirm the new email of an account (#435): the link from the email lands here.
 * The page shell is static; the button is a client component.
 */
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AuthCard } from "@/components/auth/auth-card";
import { ConfirmNewEmail } from "@/components/auth/confirm-new-email";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export default async function Page({ params }: PageProps<"/[lang]/new-email">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  // Only the strings the button needs are sent to the browser.
  const text = { auth: t.auth, errors: t.errors };

  return (
    <AuthCard title={t.auth.newEmailTitle} sideTitle={t.auth.sideTitle} sideBody={t.auth.sideBody}>
      <p className="text-ink-muted mb-4 text-sm">{t.auth.newEmailBody}</p>
      {/* Reads the URL query (?token), which is request data: render inside Suspense. */}
      <Suspense fallback={null}>
        <ConfirmNewEmail locale={lang} t={text} />
      </Suspense>
    </AuthCard>
  );
}
