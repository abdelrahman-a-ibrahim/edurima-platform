/**
 * Admin overview (#112): one card per section, linking to the built ones.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ADMIN_SECTIONS } from "@/components/admin/sections";
import { StatusBadge } from "@/components/catalog/status-badge";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export async function generateMetadata({ params }: PageProps<"/[lang]/admin">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).admin.title };
}

export default async function AdminHome({ params }: PageProps<"/[lang]/admin">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);

  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.admin.overviewTitle}</h1>
      <p className="text-ink-muted mt-1">{t.admin.overviewBody}</p>
      <div className="mt-8 grid gap-4 sm:grid-cols-2">
        {ADMIN_SECTIONS.map((s) => {
          const card = (
            <>
              <div className="flex items-center justify-between gap-2">
                <h2 className="font-display text-xl font-bold">{t.admin[s.label]}</h2>
                {!s.ready && <StatusBadge status="soon" label={t.admin.soon} />}
              </div>
              <p className="text-ink-muted mt-2 text-sm">{t.admin[s.body]}</p>
            </>
          );
          // Built sections are links; the rest are plain cards.
          return s.ready ? (
            <Link
              key={s.path}
              href={`/${lang}/admin${s.path}`}
              className="border-ink bg-surface press rounded-2xl border-2 p-5"
            >
              {card}
            </Link>
          ) : (
            <div key={s.path} className="border-stroke rounded-2xl border-2 border-dashed p-5">
              {card}
            </div>
          );
        })}
      </div>
    </div>
  );
}
