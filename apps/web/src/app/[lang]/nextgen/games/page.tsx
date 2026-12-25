/** All games of Edurima NextGen (#406), for every age. No account needed. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CohortListSkeleton } from "@/components/catalog/cohort-list";
import { GameSections } from "@/components/games/game-sections";
import { GroupTabs } from "@/components/nextgen/group-tabs";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { listGames } from "@/lib/catalog";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/nextgen/games">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const g = (await getDictionary(lang)).games;
  return {
    title: g.title,
    description: g.body,
    alternates: { languages: { ar: "/ar/nextgen/games", en: "/en/nextgen/games" } },
    openGraph: { title: g.title, description: g.body, type: "website" },
  };
}

/** The lists (request-time data). */
async function Games({ locale, t }: { locale: Locale; t: Dictionary }) {
  await connection();
  const result = await listGames();
  if (!result.ok) return <p className="text-ink-muted">{t.cohort.unavailableBody}</p>;
  return <GameSections games={result.data} locale={locale} t={t} />;
}

export default async function GamesPage({ params }: PageProps<"/[lang]/nextgen/games">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Link href={`/${lang}/nextgen`} className="text-accent text-sm font-semibold">
        {t.nextgen.name}
      </Link>
      <h1 className="font-display mt-2 text-4xl font-extrabold sm:text-5xl">{t.games.title}</h1>
      <p className="text-ink-muted mt-3 max-w-2xl text-lg">{t.games.body}</p>
      <div className="mt-6 mb-10">
        <GroupTabs active="games" locale={lang} t={t} />
      </div>
      <h2 className="sr-only">{t.games.title}</h2>
      <Suspense fallback={<CohortListSkeleton />}>
        <Games locale={lang} t={t} />
      </Suspense>
    </section>
  );
}
