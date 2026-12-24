/**
 * One post with its comments (#360). Emails and notices link here with
 * `#comment-<id>`. Opening the page marks its notices as read.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { Author, Badge, PostBadges } from "@/components/community/badges";
import { CommentForm } from "@/components/community/comment-form";
import { CommentActions, PostActions } from "@/components/community/content-actions";
import { ReadNotices } from "@/components/community/notice-controls";
import { PostImages } from "@/components/community/post-images";
import { RichText } from "@/components/community/rich-text";
import { SuspendedNote } from "@/components/community/suspended-note";
import { isLocale, type Locale } from "@/i18n/config";
import { type Dictionary, getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { type Comment, getMe, getPost, getSpaces, type Post } from "@/lib/community";
import { ago, isId, threads } from "@/lib/community-view";
import { formatDateTime, formatNumber } from "@/lib/format";
import { requestTime } from "@/lib/learning";
import { requireUser } from "@/lib/session";

/** The post's own title could tell an outsider something, so the tab only says "Post". */
export async function generateMetadata({
  params,
}: PageProps<"/[lang]/community/[postId]">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = (await getDictionary(lang)).community;
  return { title: `${t.post} · ${t.title}` };
}

/** "3 hours ago", with the exact time on hover. */
function When({ iso, now, locale }: { iso: string; now: number; locale: Locale }) {
  return (
    <time dateTime={iso} title={formatDateTime(iso, locale, "Africa/Cairo")}>
      {ago(iso, now, locale)}
    </time>
  );
}

type CommentViewProps = {
  comment: Comment;
  post: Post;
  suspended: boolean;
  now: number;
  locale: Locale;
  t: Dictionary;
};

/** One comment; a removed or hidden one only keeps its place. */
function CommentView({ comment, post, suspended, now, locale, t }: CommentViewProps) {
  const c = t.community;
  if (comment.author === null) {
    return (
      <p className="text-ink-muted border-stroke rounded-xl border border-dashed px-4 py-3 text-sm">
        {comment.removed ? c.removedComment : c.hiddenComment}
      </p>
    );
  }
  return (
    <article
      id={`comment-${comment.id}`}
      className={cn(
        "bg-surface target:border-accent scroll-mt-28 rounded-2xl border-2 p-4 sm:p-5",
        comment.is_answer ? "border-teal-ink" : "border-stroke",
      )}
    >
      <header className="text-ink-muted mb-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
        <span className="text-sm">
          <Author author={comment.author} t={c} />
        </span>
        <When iso={comment.created_at} now={now} locale={locale} />
        {comment.edited_at && <span>({c.edited})</span>}
        {comment.is_answer && (
          <Badge className="border-teal-ink text-teal-ink">✓ {c.acceptedAnswer}</Badge>
        )}
        {comment.hidden && <Badge className="border-danger text-danger">{c.hidden}</Badge>}
      </header>
      <RichText text={comment.body} />
      <CommentActions
        // A fresh copy after every change, so counts and labels follow the server.
        key={`${comment.liked}-${comment.like_count}`}
        comment={comment}
        postId={post.id}
        mine={comment.mine}
        canAccept={post.can_accept && !comment.hidden}
        canReply={!post.locked && !suspended && !comment.hidden}
        readOnly={suspended}
        locale={locale}
        t={{ community: c, errors: t.errors }}
      />
    </article>
  );
}

/** The post for this visitor (request-time data). */
async function PostView({ locale, postId }: { locale: Locale; postId: string }) {
  await connection();
  await requireUser(locale, `/${locale}/community/${postId}`);
  const [t, result, spaces, me] = await Promise.all([
    getDictionary(locale),
    getPost(postId),
    getSpaces(),
    getMe(),
  ]);
  const c = t.community;
  if (!result.ok) {
    if (result.reason === "missing") notFound();
    return <p className="text-ink-muted">{c.unavailable}</p>;
  }
  const post = result.data;
  const space = spaces.ok ? spaces.data.find((s) => s.id === post.space_id) : undefined;
  const suspended = me.ok && me.data.suspended;
  const now = requestTime();
  const answer = post.comments.find((x) => x.is_answer);
  const shared = { post, suspended, now, locale, t };

  return (
    <>
      <ReadNotices postId={postId} />
      <nav className="mb-6 text-sm font-semibold">
        <Link
          href={`/${locale}/community${space ? `?space=${space.id}` : ""}`}
          className="inline-block py-1 underline"
        >
          {space ? (locale === "ar" ? space.title_ar : space.title_en) : c.backTo}
        </Link>
      </nav>

      <article>
        <div className="flex flex-wrap items-center gap-2">
          <PostBadges post={post} t={c} />
        </div>
        <h1 className="font-display mt-3 text-3xl font-extrabold break-words" dir="auto">
          {post.title}
        </h1>
        <p className="text-ink-muted mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
          <Author author={post.author} t={c} />
          <When iso={post.created_at} now={now} locale={locale} />
          {post.edited_at && <span>({c.edited})</span>}
        </p>
        {post.hidden && (
          <p className="border-danger mt-4 rounded-xl border-2 px-4 py-3 text-sm">{c.hiddenNote}</p>
        )}
        {answer && (
          <p className="mt-4">
            <a href={`#comment-${answer.id}`} className="text-teal-ink font-semibold underline">
              {c.goToAnswer}
            </a>
          </p>
        )}
        <div className="mt-6">
          <RichText text={post.body} />
        </div>
        <PostImages images={post.images} locale={locale} t={c} />
        <PostActions
          key={`${post.liked}-${post.like_count}`}
          post={post}
          mine={post.mine}
          readOnly={suspended}
          locale={locale}
          t={{ community: c, errors: t.errors }}
        />
      </article>

      <section aria-labelledby="comments" className="border-stroke mt-8 border-t-2 pt-8">
        <h2 id="comments" className="font-display text-2xl font-bold">
          {c.commentsTitle} ({formatNumber(post.comment_count, locale)})
        </h2>
        {post.comments.length === 0 && <p className="text-ink-muted mt-3">{c.noComments}</p>}
        <ol className="mt-5 flex flex-col gap-5">
          {threads(post.comments).map(({ comment, replies }) => (
            <li key={comment.id} className="flex flex-col gap-3">
              <CommentView comment={comment} {...shared} />
              {replies.length > 0 && (
                <ol className="border-stroke ms-3 flex flex-col gap-3 border-s-2 ps-3 sm:ms-6 sm:ps-5">
                  {replies.map((reply) => (
                    <li key={reply.id}>
                      <CommentView comment={reply} {...shared} />
                    </li>
                  ))}
                </ol>
              )}
            </li>
          ))}
        </ol>
        <div className="mt-8">
          {me.ok && <SuspendedNote me={me.data} locale={locale} t={c} />}
          {post.locked && <p className="text-ink-muted font-semibold">{c.lockedNote}</p>}
          {!post.locked && !suspended && (
            <CommentForm postId={postId} t={{ community: c, errors: t.errors }} />
          )}
        </div>
      </section>
    </>
  );
}

export default async function PostPage({ params }: PageProps<"/[lang]/community/[postId]">) {
  const { lang, postId } = await params;
  if (!isLocale(lang) || !isId(postId)) notFound();
  return (
    <section className="mx-auto w-full max-w-3xl px-4 py-12">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <PostView locale={lang} postId={postId} />
      </Suspense>
    </section>
  );
}
