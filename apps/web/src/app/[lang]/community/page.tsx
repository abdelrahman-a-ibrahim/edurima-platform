/**
 * The community's feed (#360): spaces, filters, search and the posts, latest
 * activity first. Filters are plain links and a GET form, so every view has its
 * own address and works before JavaScript loads.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { PostCard } from "@/components/community/post-card";
import { SuspendedNote } from "@/components/community/suspended-note";
import { ButtonLink, buttonClass } from "@/components/ui/button";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { getFeed, getMe, getSpaces } from "@/lib/community";
import { feedHref, feedQuery, VIEWS } from "@/lib/community-view";
import { formatNumber, interpolate } from "@/lib/format";
import { requestTime } from "@/lib/learning";
import { requireUser } from "@/lib/session";

type Query = PageProps<"/[lang]/community">["searchParams"];

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/community">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).community.title };
}

/** One filter link; the chosen one is filled. */
const chip = (on: boolean) =>
  cn(
    "rounded-full border-2 px-3.5 py-1.5 text-sm font-semibold whitespace-nowrap",
    on ? "border-ink bg-ink text-page" : "border-stroke hover:border-ink",
  );

/** Shown instead of the community to an account that belongs to someone under 18. */
function AdultsOnly({ locale, t }: { locale: Locale; t: Dictionary }) {
  return (
    <div className="border-ink bg-surface flex flex-col items-start gap-4 rounded-2xl border-2 p-6 shadow-[var(--shadow-chunky-sm)]">
      <h1 className="font-display text-3xl font-extrabold">{t.community.title}</h1>
      <p>{t.community.adultsOnly}</p>
      <ButtonLink href={`/${locale}/dashboard`}>{t.nav.dashboard}</ButtonLink>
    </div>
  );
}

/** The visitor's community (request-time data). */
async function Community({ locale, searchParams }: { locale: Locale; searchParams: Query }) {
  await connection();
  const query = feedQuery(await searchParams);
  await requireUser(locale, feedHref(locale, query));
  const [dictionary, spaces, feed, me] = await Promise.all([
    getDictionary(locale),
    getSpaces(),
    getFeed(query),
    getMe(),
  ]);
  const t = dictionary.community;
  // Under 18: say why, and where their courses are (#375).
  if (!spaces.ok && spaces.reason === "missing")
    return <AdultsOnly locale={locale} t={dictionary} />;
  // A space that is closed, or that belongs to a course they don't have.
  if (!feed.ok && feed.reason === "missing") notFound();
  if (!spaces.ok || !feed.ok) return <p className="text-ink-muted">{t.unavailable}</p>;

  const name = (s: { title_ar: string; title_en: string }) =>
    locale === "ar" ? s.title_ar : s.title_en;
  const current = spaces.data.find((s) => s.id === query.space);
  const names = new Map(spaces.data.map((s) => [s.id, name(s)]));
  const canPost = current ? current.can_post : spaces.data.some((s) => s.can_post);
  const suspended = me.ok && me.data.suspended;
  const unread = me.ok ? me.data.unread : 0;
  const now = requestTime();
  const posts = [...feed.data.pinned, ...feed.data.items];

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-4xl font-extrabold">{t.title}</h1>
          <p className="text-ink-muted mt-1">{t.intro}</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Link href={`/${locale}/community/notifications`} className={buttonClass("pill")}>
            {t.notices}
            {unread > 0 && (
              <span className="bg-accent text-accent-ink rounded-full px-2 text-xs">
                <span aria-hidden>{formatNumber(unread, locale)}</span>
                <span className="sr-only">
                  {interpolate(t.unread, { n: formatNumber(unread, locale) })}
                </span>
              </span>
            )}
          </Link>
          {canPost && !suspended && (
            <ButtonLink
              href={`/${locale}/community/new${current ? `?space=${current.id}` : ""}`}
              prefetch={false}
            >
              {t.newPost}
            </ButtonLink>
          )}
        </div>
      </header>
      {me.ok && <SuspendedNote me={me.data} locale={locale} t={t} />}

      <div className="mt-8 grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[14rem_minmax(0,1fr)]">
        {/* Spaces: a row that scrolls on phones, a list on wide screens. */}
        <nav aria-label={t.spaces}>
          <ul className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 lg:mx-0 lg:flex-col lg:items-start lg:px-0">
            {[null, ...spaces.data].map((s) => {
              const on = (s?.id ?? undefined) === current?.id;
              return (
                <li key={s?.id ?? "all"} className="shrink-0">
                  <Link
                    href={feedHref(locale, { ...query, space: s?.id, cursor: undefined })}
                    aria-current={on ? "page" : undefined}
                    className={cn(chip(on), "block")}
                  >
                    {s ? name(s) : t.allSpaces}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="min-w-0">
          {current && (
            <p className="text-ink-muted mb-4 text-sm">
              {locale === "ar" ? current.description_ar : current.description_en}
              {current.course_id && <strong className="ms-1">{t.courseSpace}</strong>}
            </p>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <nav aria-label={t.post} className="flex flex-wrap gap-2">
              {VIEWS.map((view) => (
                <Link
                  key={view}
                  href={feedHref(locale, { ...query, view, cursor: undefined })}
                  aria-current={query.view === view ? "page" : undefined}
                  className={chip(query.view === view)}
                >
                  {t.views[view]}
                </Link>
              ))}
            </nav>
            <form
              action={`/${locale}/community`}
              role="search"
              className="flex w-full gap-2 sm:w-auto"
            >
              {query.space && <input type="hidden" name="space" value={query.space} />}
              {query.view !== "all" && <input type="hidden" name="view" value={query.view} />}
              <input
                type="search"
                name="q"
                defaultValue={query.q}
                maxLength={100}
                dir="auto"
                aria-label={t.search}
                placeholder={t.search}
                className="border-stroke bg-surface focus:border-ink min-w-0 flex-1 rounded-xl border-2 px-3 py-1.5 text-sm focus:outline-none"
              />
              <button type="submit" className={buttonClass("pill")}>
                {t.searchButton}
              </button>
            </form>
          </div>

          {posts.length === 0 ? (
            <p className="border-stroke text-ink-muted mt-6 rounded-2xl border-2 border-dashed p-8 text-center">
              {query.q ? t.emptySearch : t.empty}
            </p>
          ) : (
            <ul className="mt-6 flex flex-col gap-4">
              {posts.map((post) => (
                <PostCard
                  key={post.id}
                  post={post}
                  spaceName={current ? null : (names.get(post.space_id) ?? null)}
                  now={now}
                  locale={locale}
                  t={t}
                />
              ))}
            </ul>
          )}
          <div className="mt-6 flex flex-wrap gap-6 text-sm font-semibold">
            {query.cursor && (
              <Link
                href={feedHref(locale, { ...query, cursor: undefined })}
                className="py-2 underline"
              >
                {t.first}
              </Link>
            )}
            {feed.data.next_cursor && (
              <Link
                href={feedHref(locale, { ...query, cursor: feed.data.next_cursor })}
                className="py-2 underline"
              >
                {t.older}
              </Link>
            )}
          </div>
        </div>
      </div>
    </>
  );
}

export default async function CommunityPage({
  params,
  searchParams,
}: PageProps<"/[lang]/community">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  return (
    <section className="mx-auto w-full max-w-5xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Community locale={lang} searchParams={searchParams} />
      </Suspense>
    </section>
  );
}
