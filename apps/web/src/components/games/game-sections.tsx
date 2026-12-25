/** The two sections of games (#406): programming, then AI. They say so while they are empty. */
import Link from "next/link";

import { agesText } from "@/components/nextgen/ages";
import { SUBJECTS } from "@/config/nextgen";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { Game } from "@/lib/catalog";
import { cn } from "@/lib/cn";

const TONE = { programming: "bg-sun", ai: "bg-teal" } as const;

function GameCard({ game: g, locale, t }: { game: Game; locale: Locale; t: Dictionary }) {
  const ar = locale === "ar";
  return (
    <Link
      href={`/${locale}/nextgen/games/${g.slug}`}
      className="border-ink bg-surface flex flex-1 flex-col overflow-hidden rounded-2xl border-2 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-1 hover:shadow-[var(--shadow-chunky)]"
    >
      <span className={cn("border-ink h-3 border-b-2", TONE[g.subject])} aria-hidden="true" />
      <span className="flex flex-1 flex-col gap-2 p-5">
        <span className="font-display text-lg font-bold">{ar ? g.title_ar : g.title_en}</span>
        <span className="text-ink-muted text-sm">{ar ? g.summary_ar : g.summary_en}</span>
        <span className="mt-auto flex items-center justify-between gap-3 pt-2 text-sm font-semibold">
          <span>{agesText(g.age_min, g.age_max, locale, t)}</span>
          <span className="text-accent">{t.games.play}</span>
        </span>
      </span>
    </Link>
  );
}

export function GameSections({
  games,
  locale,
  t,
}: {
  games: Game[];
  locale: Locale;
  t: Dictionary;
}) {
  return (
    <div className="flex flex-col gap-12">
      {SUBJECTS.map((subject) => {
        const list = games.filter((g) => g.subject === subject);
        return (
          <section key={subject} aria-labelledby={`games-${subject}`}>
            <h3 id={`games-${subject}`} className="font-display text-2xl font-extrabold">
              {t.games[subject]}
            </h3>
            <p className="text-ink-muted mt-1 max-w-2xl">{t.games.about[subject]}</p>
            {list.length > 0 ? (
              <ul className="mt-5 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
                {list.map((g) => (
                  <li key={g.id} className="flex">
                    <GameCard game={g} locale={locale} t={t} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="border-stroke text-ink-muted mt-5 rounded-2xl border-2 border-dashed p-6">
                {t.games.soon}
              </p>
            )}
          </section>
        );
      })}
    </div>
  );
}
