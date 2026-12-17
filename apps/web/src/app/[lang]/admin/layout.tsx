/**
 * Admin area layout and guard (#112).
 *
 * Every /admin page requires the admin role: logged-out visitors go to login
 * (and come back), other users go to the home page. The API checks the role
 * again on every admin endpoint, so this guard is about UX, not the only line
 * of defence. The check reads the session, so it runs inside <Suspense>.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { type ReactNode, Suspense } from "react";

import { AdminNav } from "@/components/admin/admin-nav";
import { ADMIN_SECTIONS } from "@/components/admin/sections";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { requireRole } from "@/lib/session";

/** Private area: never indexed. */
export const metadata: Metadata = { robots: { index: false } };

/** Lets only admins through; renders the admin shell around the page. */
async function AdminGate({
  locale,
  t,
  children,
}: {
  locale: Locale;
  t: Dictionary;
  children: ReactNode;
}) {
  await connection();
  await requireRole(locale, `/${locale}/admin`, ["admin"]);
  const items = ADMIN_SECTIONS.filter((s) => s.ready).map((s) => ({
    href: `/${locale}/admin${s.path}`,
    label: t.admin[s.label],
    section: s,
  }));

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-8 lg:grid-cols-[220px_minmax(0,1fr)]">
      {/* Side navigation (a scrollable row on phones). */}
      <aside className="lg:sticky lg:top-24 lg:self-start">
        <Link href={`/${locale}/admin`} className="font-display text-lg font-bold">
          {t.admin.label}
        </Link>
        <nav
          aria-label={t.admin.label}
          className="mt-3 flex gap-1 overflow-x-auto pb-2 lg:flex-col lg:overflow-visible"
        >
          <AdminNav items={items} />
        </nav>
      </aside>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export default async function AdminLayout({ children, params }: LayoutProps<"/[lang]/admin">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-10">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <AdminGate locale={lang} t={t}>
          {children}
        </AdminGate>
      </Suspense>
    </section>
  );
}
