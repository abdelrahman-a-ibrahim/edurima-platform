/** Edit a game, upload its file, and try it (#406). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { GameFile } from "@/components/admin/game-file";
import { GameForm } from "@/components/admin/game-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getAdminGame } from "@/lib/admin";

type Params = PageProps<"/[lang]/admin/games/[id]">["params"];

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminGames.edit };
}

async function EditGame({ params }: { params: Params }) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  const [t, result] = await Promise.all([getDictionary(lang), getAdminGame(id)]);
  const g = t.adminGames;
  if (!result.ok && result.reason === "missing") notFound();
  if (!result.ok) return <p className="text-ink-muted">{g.unavailable}</p>;
  const game = result.data;
  return (
    <div className="max-w-4xl">
      <Link href={`/${lang}/admin/games`} className="text-accent text-sm font-semibold">
        {g.back}
      </Link>
      <h1 className="font-display mt-2 mb-6 text-3xl font-extrabold">
        {lang === "ar" ? game.title_ar : game.title_en}
      </h1>
      <GameForm game={game} locale={lang} t={{ adminGames: g, errors: t.errors }} />
      <GameFile game={game} locale={lang} t={{ adminGames: g, games: t.games, errors: t.errors }} />
    </div>
  );
}

export default function EditGamePage({ params }: PageProps<"/[lang]/admin/games/[id]">) {
  return (
    <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-2xl" />}>
      <EditGame params={params} />
    </Suspense>
  );
}
