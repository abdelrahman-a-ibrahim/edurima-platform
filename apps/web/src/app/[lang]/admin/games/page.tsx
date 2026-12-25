/** Every game, by section (#406). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { agesText } from "@/components/nextgen/ages";
import { ButtonLink } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listAdminGames } from "@/lib/admin";
import { cn } from "@/lib/cn";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/games">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminGames.title };
}

/** The list (request-time data). */
async function GameList({ locale }: { locale: Locale }) {
  await connection();
  const [t, result] = await Promise.all([getDictionary(locale), listAdminGames()]);
  const g = t.adminGames;
  if (!result.ok) return <p className="text-ink-muted">{g.unavailable}</p>;
  if (result.data.length === 0) return <p className="text-ink-muted">{g.empty}</p>;
  return (
    <ul className="flex flex-col gap-3">
      {result.data.map((game) => (
        <li key={game.id}>
          <Link
            href={`/${locale}/admin/games/${game.id}`}
            className="border-stroke bg-surface hover:border-ink flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 p-4 transition"
          >
            <span>
              <span className="block font-semibold">
                {locale === "ar" ? game.title_ar : game.title_en}
              </span>
              <span className="text-ink-muted text-sm">
                {t.games[game.subject]} · {agesText(game.age_min, game.age_max, locale, t)}
                {!game.file_name && ` · ${g.noFile}`}
              </span>
            </span>
            <span
              className={cn(
                "rounded-full border px-2.5 py-0.5 text-xs font-semibold",
                game.published
                  ? "border-success/40 bg-success/10 text-success"
                  : "border-stroke bg-surface-2",
              )}
            >
              {game.published ? g.published : g.draft}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export default async function AdminGamesPage({ params }: PageProps<"/[lang]/admin/games">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const g = (await getDictionary(lang)).adminGames;
  return (
    <div className="max-w-4xl">
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-extrabold">{g.title}</h1>
          <p className="text-ink-muted mt-1 max-w-2xl">{g.body}</p>
        </div>
        <ButtonLink href={`/${lang}/admin/games/new`}>{g.new}</ButtonLink>
      </div>
      <Suspense fallback={<div className="bg-surface-2 h-60 animate-pulse rounded-2xl" />}>
        <GameList locale={lang} />
      </Suspense>
    </div>
  );
}
