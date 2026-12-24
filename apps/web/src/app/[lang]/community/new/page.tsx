/** Writes a new post (#360). `?space=` preselects the space the visitor came from. */
import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { PostForm } from "@/components/community/post-form";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getMe, getSpaces } from "@/lib/community";
import { feedQuery } from "@/lib/community-view";
import { requireUser } from "@/lib/session";

type Query = PageProps<"/[lang]/community/new">["searchParams"];

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/community/new">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).community.newTitle };
}

/** The form with the spaces this member may write in. */
async function NewPost({ locale, searchParams }: { locale: Locale; searchParams: Query }) {
  await connection();
  await requireUser(locale, `/${locale}/community/new`);
  const { space } = feedQuery(await searchParams);
  const [t, spaces, me] = await Promise.all([getDictionary(locale), getSpaces(), getMe()]);
  // Suspended, or under 18 (#375): the feed explains it.
  const closed = me.ok ? me.data.suspended : me.reason === "missing";
  if (closed) redirect(`/${locale}/community`);
  if (!spaces.ok) return <p className="text-ink-muted">{t.community.unavailable}</p>;
  const open = spaces.data.filter((s) => s.can_post);
  if (open.length === 0) return <p className="text-ink-muted">{t.community.noSpace}</p>;
  return (
    <PostForm
      spaces={open.map((s) => ({ id: s.id, name: locale === "ar" ? s.title_ar : s.title_en }))}
      spaceId={open.find((s) => s.id === space)?.id}
      locale={locale}
      t={{ community: t.community, errors: t.errors }}
    />
  );
}

export default async function NewPostPage({
  params,
  searchParams,
}: PageProps<"/[lang]/community/new">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-2xl px-4 py-12">
      <h1 className="font-display mb-8 text-3xl font-extrabold">{t.community.newTitle}</h1>
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <NewPost locale={lang} searchParams={searchParams} />
      </Suspense>
    </section>
  );
}
