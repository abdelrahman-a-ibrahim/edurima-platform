/**
 * Forgot password (#91): emails a reset link.
 * The page shell is static; the form is a client component.
 */
import { notFound } from "next/navigation";

import { AuthCard } from "@/components/auth/auth-card";
import { ForgotPasswordForm } from "@/components/auth/forgot-password-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export default async function Page({ params }: PageProps<"/[lang]/forgot-password">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  // Only the strings the form needs are sent to the browser.
  const text = { auth: t.auth, errors: t.errors };

  return (
    <AuthCard title={t.auth.forgotTitle} sideTitle={t.auth.sideTitle} sideBody={t.auth.sideBody}>
      <ForgotPasswordForm t={text} />
    </AuthCard>
  );
}
