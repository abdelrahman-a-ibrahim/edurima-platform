/** Add a game (#406). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { GameForm } from "@/components/admin/game-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/games/new">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminGames.new };
}

export default async function NewGamePage({ params }: PageProps<"/[lang]/admin/games/new">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div className="max-w-4xl">
      <Link href={`/${lang}/admin/games`} className="text-accent text-sm font-semibold">
        {t.adminGames.back}
      </Link>
      <h1 className="font-display mt-2 mb-6 text-3xl font-extrabold">{t.adminGames.new}</h1>
      <GameForm locale={lang} t={{ adminGames: t.adminGames, errors: t.errors }} />
    </div>
  );
}
