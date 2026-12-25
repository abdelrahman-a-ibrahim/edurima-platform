/**
 * Courses of one age group, or of the secondary school track (#371): programming
 * first, then AI, then the games for the same ages (#406). The list is request-time data inside <Suspense>.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CohortListSkeleton } from "@/components/catalog/cohort-list";
import { GameSections } from "@/components/games/game-sections";
import { agesText } from "@/components/nextgen/ages";
import { GroupTabs } from "@/components/nextgen/group-tabs";
import { YoungCourseCard } from "@/components/nextgen/young-course-card";
import { AGE_GROUPS, groupPage, listedOn, SECONDARY, SUBJECTS } from "@/config/nextgen";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { listGames, listYoungCourses } from "@/lib/catalog";

type Slug = NonNullable<ReturnType<typeof groupPage>>;

/** Title and introduction of a page. */
function texts(slug: Slug, locale: Locale, t: Dictionary): { title: string; intro: string } {
  const n = t.nextgen;
  if (slug === SECONDARY) return { title: n.secondaryName, intro: n.secondaryIntro };
  const group = AGE_GROUPS.find((g) => g.slug === slug)!;
  return { title: agesText(group.min, group.max, locale, t), intro: n.groups[slug].intro };
}

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/nextgen/[group]">): Promise<Metadata> {
  const { lang, group } = await params;
  const slug = groupPage(group);
  if (!isLocale(lang) || !slug) return {};
  const t = await getDictionary(lang);
  const { title, intro } = texts(slug, lang, t);
  const path = `/nextgen/${slug}`;
  return {
    title: `${title} · ${t.nextgen.subjectsShort}`,
    description: intro,
    alternates: { languages: { ar: `/ar${path}`, en: `/en${path}` } },
    openGraph: { title, description: intro, type: "website" },
  };
}

/** Programming and AI courses of the page (request-time data). */
async function Courses({ slug, locale, t }: { slug: Slug; locale: Locale; t: Dictionary }) {
  await connection();
  const n = t.nextgen;
  const [result, games] = await Promise.all([listYoungCourses(), listGames()]);
  if (!result.ok) {
    return (
      <div className="border-stroke rounded-3xl border-2 border-dashed p-8">
        <h2 className="font-display text-xl font-bold">{t.cohort.unavailableTitle}</h2>
        <p className="text-ink-muted mt-2">{t.cohort.unavailableBody}</p>
      </div>
    );
  }
  const courses = result.data.filter((c) => listedOn(c, slug));
  return (
    <div className="flex flex-col gap-14">
      {SUBJECTS.map((subject) => {
        const list = courses.filter((c) => c.subject === subject);
        return (
          <section key={subject} aria-labelledby={`subject-${subject}`}>
            <h2 id={`subject-${subject}`} className="font-display text-3xl font-extrabold">
              {n[subject]}
            </h2>
            <p className="text-ink-muted mt-1 max-w-2xl">{n.subjectBody[subject]}</p>
            {list.length > 0 ? (
              <div className="mt-6 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
                {list.map((c) => (
                  <YoungCourseCard key={c.id} course={c} locale={locale} t={t} />
                ))}
              </div>
            ) : (
              <p className="border-stroke text-ink-muted mt-6 rounded-2xl border-2 border-dashed p-6">
                {n.noCourses}
              </p>
            )}
          </section>
        );
      })}
      {games.ok && (
        <section aria-labelledby="games">
          <h2 id="games" className="font-display mb-6 text-3xl font-extrabold">
            {t.games.title}
          </h2>
          <GameSections games={games.data.filter((g) => listedOn(g, slug))} locale={locale} t={t} />
        </section>
      )}
    </div>
  );
}

export default async function GroupPage({ params }: PageProps<"/[lang]/nextgen/[group]">) {
  const { lang, group } = await params;
  const slug = groupPage(group);
  if (!isLocale(lang) || !slug) notFound();
  const t = await getDictionary(lang);
  const { title, intro } = texts(slug, lang, t);
  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-12">
      <Link href={`/${lang}/nextgen`} className="text-accent text-sm font-semibold">
        {t.nextgen.name}
      </Link>
      <h1 className="font-display mt-2 text-4xl font-extrabold sm:text-5xl">{title}</h1>
      <p className="text-ink-muted mt-3 max-w-2xl text-lg">{intro}</p>
      <div className="mt-6 mb-10">
        <GroupTabs active={slug} locale={lang} t={t} />
      </div>
      <Suspense fallback={<CohortListSkeleton />}>
        <Courses slug={slug} locale={lang} t={t} />
      </Suspense>
    </section>
  );
}
