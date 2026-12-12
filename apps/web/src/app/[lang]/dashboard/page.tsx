/**
 * Student dashboard (placeholder until #129). Demonstrates the route guard:
 * the page shell is static, and the user-specific part renders inside
 * <Suspense> because it reads the visitor's cookies (dynamic data).
 */
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { isLocale, type Locale } from "@/i18n/config";
import { requireUser } from "@/lib/session";

async function Greeting({ locale }: { locale: Locale }) {
  // Redirects to /{locale}/login?next=... when logged out.
  const user = await requireUser(locale, `/${locale}/dashboard`);
  return <p className="text-lg">{user.full_name}</p>;
}

export default async function DashboardPage({ params }: PageProps<"/[lang]/dashboard">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense fallback={<p className="text-ink-muted">…</p>}>
        <Greeting locale={lang} />
      </Suspense>
    </section>
  );
}
