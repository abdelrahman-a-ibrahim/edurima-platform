/**
 * Edurima NextGen (#371): programming and AI for ages 9 to 17.
 *
 * The first thing on the page is the choice itself: an age, or the secondary
 * school track, which needs no age. The rest answers a parent's questions.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ArrowForwardIcon, CheckIcon, GameIcon } from "@/components/icons";
import { agesText } from "@/components/nextgen/ages";
import { ButtonLink } from "@/components/ui/button";
import { AGE_GROUPS, SECONDARY, SUBJECTS } from "@/config/nextgen";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { formatNumber } from "@/lib/format";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/nextgen">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const n = (await getDictionary(lang)).nextgen;
  return {
    title: n.name,
    description: n.body,
    alternates: { languages: { ar: "/ar/nextgen", en: "/en/nextgen" } },
    openGraph: { title: n.name, description: n.body, type: "website" },
  };
}

export default async function NextGenPage({ params }: PageProps<"/[lang]/nextgen">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  const n = t.nextgen;
  return (
    <>
      <section className="relative overflow-hidden">
        <div className="bg-blueprint pointer-events-none absolute inset-0" aria-hidden="true" />
        <div className="relative mx-auto w-full max-w-6xl px-4 py-14">
          <p className="text-teal-ink font-semibold">{n.name}</p>
          <h1 className="font-display mt-2 max-w-3xl text-4xl font-extrabold sm:text-5xl">
            {n.titleBefore} <span className="marker">{n.titleHighlight}</span> {n.titleAfter}
          </h1>
          <p className="text-ink-muted mt-4 max-w-2xl text-lg">{n.body}</p>

          {/* The choice: one card per age group. */}
          <h2 className="font-display mt-10 text-2xl font-extrabold">{n.chooseTitle}</h2>
          <ul className="mt-5 grid gap-5 md:grid-cols-3">
            {AGE_GROUPS.map((g) => (
              <li key={g.slug} className="flex">
                <Link
                  href={`/${lang}/nextgen/${g.slug}`}
                  className="group border-ink bg-surface flex flex-1 flex-col overflow-hidden rounded-2xl border-2 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-1 hover:shadow-[var(--shadow-chunky)]"
                >
                  {/* The ages as a big number block; read once, from the heading below. */}
                  <span
                    aria-hidden="true"
                    className={cn(
                      "border-ink font-display border-b-2 px-6 py-4 text-5xl font-extrabold text-[#00132f]",
                      g.tone,
                      g.slug === "15-17" && "text-accent-ink",
                    )}
                  >
                    {/* Always smaller age first from the left, in Arabic too. */}
                    <bdi dir="ltr">
                      {formatNumber(g.min, lang)}–{formatNumber(g.max, lang)}
                    </bdi>
                  </span>
                  <span className="flex flex-1 flex-col gap-2 p-6">
                    <span className="font-display text-xl font-bold">
                      {agesText(g.min, g.max, lang, t)}
                    </span>
                    <span className="text-ink-muted text-sm">{n.groups[g.slug].card}</span>
                    <span className="text-accent mt-auto inline-flex items-center gap-1 pt-2 text-sm font-semibold">
                      {n.seeCourses}
                      <ArrowForwardIcon />
                    </span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>

          {/* Secondary school students: no age to choose. */}
          <Link
            href={`/${lang}/nextgen/${SECONDARY}`}
            className="border-ink bg-ink text-page mt-5 flex flex-col gap-3 rounded-2xl border-2 p-6 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-1 sm:flex-row sm:items-center sm:justify-between"
          >
            <span className="flex flex-col gap-1">
              <span className="font-display text-xl font-bold">{n.secondaryName}</span>
              <span className="max-w-2xl text-sm opacity-85">{n.secondaryCard}</span>
            </span>
            <span className="inline-flex shrink-0 items-center gap-1 text-sm font-semibold">
              {n.secondaryOpen}
              <ArrowForwardIcon />
            </span>
          </Link>
        </div>
      </section>

      {/* Games, open to everyone: the lightest way to try (#406). */}
      <section className="mx-auto w-full max-w-6xl px-4 py-14">
        <h2 className="font-display text-3xl font-extrabold">{t.games.title}</h2>
        <p className="text-ink-muted mt-1 max-w-2xl">{t.games.body}</p>
        <ul className="mt-6 grid gap-5 md:grid-cols-2">
          {SUBJECTS.map((subject) => (
            <li key={subject} className="flex">
              <Link
                href={`/${lang}/nextgen/games#games-${subject}`}
                className="border-ink bg-surface flex flex-1 items-start gap-4 rounded-2xl border-2 p-6 shadow-[var(--shadow-chunky-sm)] transition hover:-translate-y-1 hover:shadow-[var(--shadow-chunky)]"
              >
                <span
                  aria-hidden="true"
                  className={cn(
                    "border-ink grid size-12 shrink-0 place-items-center rounded-xl border-2 text-[#00132f]",
                    subject === "ai" ? "bg-teal" : "bg-sun",
                  )}
                >
                  <GameIcon width={26} height={26} />
                </span>
                <span className="flex flex-col gap-1">
                  <span className="font-display text-xl font-bold">{t.games[subject]}</span>
                  <span className="text-ink-muted text-sm">{t.games.about[subject]}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {/* How the courses are taught. */}
      <section className="border-stroke bg-surface-2/60 border-y">
        <div className="mx-auto w-full max-w-6xl px-4 py-14">
          <h2 className="font-display text-3xl font-extrabold">{n.howTitle}</h2>
          <ul className="mt-6 grid gap-6 md:grid-cols-3">
            {n.how.map((item) => (
              <li key={item.title} className="border-ink border-t-4 pt-4">
                <h3 className="font-display text-lg font-bold">{item.title}</h3>
                <p className="text-ink-muted mt-1">{item.body}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* What a parent can check before paying. */}
      <section className="mx-auto w-full max-w-6xl px-4 py-14">
        <h2 className="font-display text-3xl font-extrabold">{n.parentsTitle}</h2>
        <ul className="mt-6 grid gap-x-10 gap-y-4 md:grid-cols-2">
          {n.parents.map((line) => (
            <li key={line} className="flex items-start gap-3">
              <CheckIcon className="text-teal-ink mt-1 shrink-0" />
              {line}
            </li>
          ))}
        </ul>
        <p className="mt-6">
          <Link href={`/${lang}/legal/young`} className="text-accent font-semibold underline">
            {n.safetyLink}
          </Link>
        </p>
        {/* A parent creates the account and looks after it. */}
        <div className="border-ink bg-surface mt-10 flex flex-col items-start gap-4 rounded-2xl border-2 p-6 shadow-[var(--shadow-chunky-sm)] sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="font-display text-xl font-bold">{n.familyTitle}</h3>
            <p className="text-ink-muted mt-1 max-w-2xl text-sm">{n.familyBody}</p>
          </div>
          <ButtonLink href={`/${lang}/family`}>{n.familyOpen}</ButtonLink>
        </div>
      </section>
    </>
  );
}
