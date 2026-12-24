/** Changes one's own post (#360). Anyone else is sent back to the post. */
import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { PostForm } from "@/components/community/post-form";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getPost } from "@/lib/community";
import { isId } from "@/lib/community-view";
import { requireUser } from "@/lib/session";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/community/[postId]/edit">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).community.editTitle };
}

/** The form with the post as it is now. */
async function EditPost({ locale, postId }: { locale: Locale; postId: string }) {
  await connection();
  await requireUser(locale, `/${locale}/community/${postId}/edit`);
  const [t, post] = await Promise.all([getDictionary(locale), getPost(postId)]);
  if (!post.ok) {
    if (post.reason === "missing") notFound();
    return <p className="text-ink-muted">{t.community.unavailable}</p>;
  }
  if (!post.data.can_edit) redirect(`/${locale}/community/${postId}`);
  return (
    <PostForm
      spaces={[]}
      post={{
        id: postId,
        title: post.data.title,
        body: post.data.body,
        images: post.data.images.map((i) => ({
          key: i.id,
          id: i.id,
          preview: i.url,
          alt: i.alt,
          percent: 100,
        })),
      }}
      locale={locale}
      t={{ community: t.community, errors: t.errors }}
    />
  );
}

export default async function EditPostPage({
  params,
}: PageProps<"/[lang]/community/[postId]/edit">) {
  const { lang, postId } = await params;
  if (!isLocale(lang) || !isId(postId)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-2xl px-4 py-12">
      <h1 className="font-display mb-8 text-3xl font-extrabold">{t.community.editTitle}</h1>
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <EditPost locale={lang} postId={postId} />
      </Suspense>
    </section>
  );
}
