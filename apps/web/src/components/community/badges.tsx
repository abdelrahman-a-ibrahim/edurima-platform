/** Small labels of posts and people in the community (#360). */
import type { ReactNode } from "react";

import type { Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import type { PostSummary } from "@/lib/community";

/** One rounded label. */
export function Badge({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "border-stroke text-ink-muted rounded-full border px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap",
        className,
      )}
    >
      {children}
    </span>
  );
}

/** What kind of post it is, and its state. */
export function PostBadges({ post, t }: { post: PostSummary; t: Dictionary["community"] }) {
  return (
    <>
      <Badge className={post.kind === "question" ? "border-accent text-accent" : undefined}>
        {post.kind === "question" ? t.question : t.discussion}
      </Badge>
      {post.answered && <Badge className="border-teal-ink text-teal-ink">✓ {t.answered}</Badge>}
      {post.pinned && <Badge>{t.pinned}</Badge>}
      {post.locked && <Badge>{t.locked}</Badge>}
      {post.hidden && <Badge className="border-danger text-danger">{t.hidden}</Badge>}
    </>
  );
}

/** Who wrote it: a short name, and a label for the team. */
export function Author({
  author,
  t,
}: {
  author: { name: string; staff: boolean } | null;
  t: Dictionary["community"];
}) {
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <bdi className="text-ink font-semibold">{author?.name || t.deletedAccount}</bdi>
      {author?.staff && <Badge className="border-accent text-accent">{t.team}</Badge>}
    </span>
  );
}
