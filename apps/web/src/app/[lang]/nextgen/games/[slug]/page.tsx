/** One game (#406): play it, and how to play. Request-time data inside <Suspense>. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { GamePlayer } from "@/components/games/game-player";
import { agesText } from "@/components/nextgen/ages";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getGame } from "@/lib/catalog";
import { gameUrl } from "@/lib/games";
import { publicApiUrl } from "@/lib/runtime-config";

type Params = PageProps<"/[lang]/nextgen/games/[slug]">["params"];

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang, slug } = await params;
  if (!isLocale(lang)) return {};
  const result = await getGame(slug);
  if (!result.ok) return {};
  const title = lang === "ar" ? result.data.title_ar : result.data.title_en;
  const description = lang === "ar" ? result.data.summary_ar : result.data.summary_en;
  const path = `/nextgen/games/${slug}`;
  return {
    title,
    description,
    alternates: { languages: { ar: `/ar${path}`, en: `/en${path}` } },
    openGraph: { title, description, type: "website" },
  };
}

async function GameView({ params }: { params: Params }) {
  await connection();
  const { lang, slug } = await params;
  if (!isLocale(lang)) notFound();
  const [t, result] = await Promise.all([getDictionary(lang), getGame(slug)]);
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{t.cohort.unavailableBody}</p>;
  const g = result.data;
  const ar = lang === "ar";
  const how = ar ? g.how_ar : g.how_en;
  const title = ar ? g.title_ar : g.title_en;
  return (
    <div className="flex flex-col gap-8">
      <header>
        <Link href={`/${lang}/nextgen/games`} className="text-accent text-sm font-semibold">
          {t.games.back}
        </Link>
        <p className="text-teal-ink mt-3 font-semibold">
          {t.games[g.subject]} · {agesText(g.age_min, g.age_max, lang, t)}
        </p>
        <h1 className="font-display text-4xl font-extrabold">{title}</h1>
        <p className="text-ink-muted mt-2 max-w-2xl text-lg">{ar ? g.summary_ar : g.summary_en}</p>
      </header>
      <GamePlayer
        src={gameUrl(`${publicApiUrl()}/games/${g.slug}/play`, g.version, lang)}
        title={title}
        t={t.games}
      />
      {how && (
        <section>
          <h2 className="font-display text-2xl font-bold">{t.games.how}</h2>
          <p className="mt-2 max-w-2xl whitespace-pre-line">{how}</p>
        </section>
      )}
    </div>
  );
}

export default function GamePage({ params }: PageProps<"/[lang]/nextgen/games/[slug]">) {
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <GameView params={params} />
      </Suspense>
    </section>
  );
}
