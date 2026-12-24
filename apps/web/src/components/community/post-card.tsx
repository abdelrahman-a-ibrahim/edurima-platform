/** One post in the feed (#360): labels, title, the start of the text, a small image, counts. */
import Link from "next/link";

import { Author, PostBadges } from "@/components/community/badges";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { PostSummary } from "@/lib/community";
import { ago } from "@/lib/community-view";
import { formatNumber, interpolate } from "@/lib/format";

type Props = {
  post: PostSummary;
  spaceName: string | null;
  now: number;
  locale: string;
  t: Dictionary["community"];
};

export function PostCard({ post, spaceName, now, locale, t }: Props) {
  const image = post.images.find((i) => i.url);
  return (
    <li className="border-stroke bg-surface hover:border-ink focus-within:border-ink relative flex gap-4 rounded-2xl border-2 p-5 transition">
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <PostBadges post={post} t={t} />
          {spaceName && <span className="text-ink-muted text-xs font-semibold">{spaceName}</span>}
        </div>
        <h2 className="text-lg font-bold break-words" dir="auto">
          {/* The link covers the card, so all of it can be pressed on a phone. */}
          <Link
            href={`/${locale}/community/${post.id}`}
            className="after:absolute after:inset-0 after:rounded-2xl"
          >
            {post.title}
          </Link>
        </h2>
        <p className="text-ink-muted line-clamp-2 text-sm break-words" dir="auto">
          {/* Backticks mark code in the full text; here they are only noise. */}
          {post.excerpt.replace(/`+/g, "")}
        </p>
        <div className="text-ink-muted mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
          <Author author={post.author} t={t} />
          <time dateTime={post.last_activity_at}>{ago(post.last_activity_at, now, locale)}</time>
          <span>{interpolate(t.comments, { n: formatNumber(post.comment_count, locale) })}</span>
          <span>{interpolate(t.likes, { n: formatNumber(post.like_count, locale) })}</span>
        </div>
      </div>
      {image?.url && (
        // eslint-disable-next-line @next/next/no-img-element -- signed, short-lived address
        <img
          src={image.url}
          alt={image.alt}
          className="border-stroke size-20 shrink-0 rounded-xl border object-cover sm:size-24"
        />
      )}
    </li>
  );
}
