"use client";
/**
 * Everything one can do with a post or a comment (#360): like, reply, accept,
 * edit, delete, report, pin and lock. The API sends what the caller may do and
 * checks it again.
 */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ActionButton } from "@/components/community/action-button";
import { CommentForm } from "@/components/community/comment-form";
import { ReportForm } from "@/components/community/report-form";
import { useAction } from "@/components/community/use-action";
import { Alert } from "@/components/forms/alert";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { formatNumber } from "@/lib/format";

type T = Pick<Dictionary, "community" | "errors">;

/** Like or unlike; the count comes back from the API, so it is always right. */
function LikeButton({
  target,
  liked,
  count,
  locale,
  disabled,
  t,
}: {
  target: { postId: string } | { commentId: string };
  liked: boolean;
  count: number;
  locale: string;
  disabled: boolean;
  t: T;
}) {
  const [state, setState] = useState({ liked, count });
  const { busy, run } = useAction();

  async function toggle() {
    const answer = await run(() => {
      if ("postId" in target) {
        const path = { params: { path: { post_id: target.postId } } };
        return state.liked
          ? api.DELETE("/community/posts/{post_id}/like", path)
          : api.PUT("/community/posts/{post_id}/like", path);
      }
      const path = { params: { path: { comment_id: target.commentId } } };
      return state.liked
        ? api.DELETE("/community/comments/{comment_id}/like", path)
        : api.PUT("/community/comments/{comment_id}/like", path);
    });
    if (answer?.data) setState({ liked: !state.liked, count: answer.data.like_count });
  }

  return (
    <ActionButton
      onClick={toggle}
      // Taking a like back is always allowed, also while suspended.
      disabled={busy || (disabled && !state.liked)}
      aria-pressed={state.liked}
      aria-label={`${t.community.like} (${formatNumber(state.count, locale)})`}
      className={state.liked ? "text-accent" : undefined}
    >
      <span aria-hidden>{state.liked ? "♥" : "♡"}</span> {formatNumber(state.count, locale)}
    </ActionButton>
  );
}

type PostProps = {
  post: {
    id: string;
    liked: boolean;
    like_count: number;
    pinned: boolean;
    locked: boolean;
    can_edit: boolean;
    can_delete: boolean;
    can_moderate: boolean;
  };
  /** The caller wrote it (nobody reports their own post). */
  mine: boolean;
  /** Suspended members read, and may only delete. */
  readOnly: boolean;
  locale: string;
  t: T;
};

/** The row under a post. */
export function PostActions({ post, mine, readOnly, locale, t }: PostProps) {
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [reporting, setReporting] = useState(false);
  const path = { params: { path: { post_id: post.id } } };

  async function flag(body: { pinned?: boolean; locked?: boolean }) {
    if (await run(() => api.PATCH("/community/posts/{post_id}/flags", { ...path, body }))) {
      router.refresh();
    }
  }

  // The post's page is gone afterwards, so go back to the feed.
  async function remove() {
    if (!window.confirm(t.community.deletePost)) return;
    if (await run(() => api.DELETE("/community/posts/{post_id}", path))) {
      router.replace(`/${locale}/community`);
      router.refresh();
    }
  }

  return (
    <div className="mt-5">
      <div className="flex flex-wrap items-center gap-1">
        <LikeButton
          target={{ postId: post.id }}
          liked={post.liked}
          count={post.like_count}
          locale={locale}
          disabled={readOnly}
          t={t}
        />
        {post.can_edit && !readOnly && (
          <Link
            href={`/${locale}/community/${post.id}/edit`}
            className="text-ink-muted hover:text-ink hover:bg-surface-2 rounded-lg px-2.5 py-1.5 text-sm font-semibold"
          >
            {t.community.edit}
          </Link>
        )}
        {post.can_moderate && !readOnly && (
          <>
            <ActionButton disabled={busy} onClick={() => flag({ pinned: !post.pinned })}>
              {post.pinned ? t.community.unpin : t.community.pin}
            </ActionButton>
            <ActionButton disabled={busy} onClick={() => flag({ locked: !post.locked })}>
              {post.locked ? t.community.unlock : t.community.lock}
            </ActionButton>
          </>
        )}
        {!mine && !readOnly && (
          <ActionButton aria-expanded={reporting} onClick={() => setReporting(!reporting)}>
            {t.community.report}
          </ActionButton>
        )}
        {post.can_delete && (
          <ActionButton danger disabled={busy} onClick={remove}>
            {t.community.delete}
          </ActionButton>
        )}
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {reporting && <ReportForm target={{ post_id: post.id }} t={t} />}
    </div>
  );
}

type CommentProps = {
  comment: {
    id: string;
    body: string;
    liked: boolean;
    like_count: number;
    is_answer: boolean;
    can_edit: boolean;
    can_delete: boolean;
  };
  postId: string;
  mine: boolean;
  canAccept: boolean;
  /** Nobody can answer: the post is locked or the caller is suspended. */
  canReply: boolean;
  readOnly: boolean;
  locale: string;
  t: T;
};

/** The row under a comment; reply, edit and report open a form below it. */
export function CommentActions({
  comment,
  postId,
  mine,
  canAccept,
  canReply,
  readOnly,
  locale,
  t,
}: CommentProps) {
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [open, setOpen] = useState<"reply" | "edit" | "report" | null>(null);
  const toggle = (form: "reply" | "edit" | "report") => setOpen(open === form ? null : form);

  async function accept() {
    const answer = await run(() =>
      api.PUT("/community/posts/{post_id}/answer", {
        params: { path: { post_id: postId } },
        body: { comment_id: comment.is_answer ? null : comment.id },
      }),
    );
    if (answer) router.refresh();
  }

  async function remove() {
    if (!window.confirm(t.community.deleteComment)) return;
    const answer = await run(() =>
      api.DELETE("/community/comments/{comment_id}", {
        params: { path: { comment_id: comment.id } },
      }),
    );
    if (answer) router.refresh();
  }

  return (
    <div className="mt-2">
      <div className="-ms-2.5 flex flex-wrap items-center gap-1">
        <LikeButton
          target={{ commentId: comment.id }}
          liked={comment.liked}
          count={comment.like_count}
          locale={locale}
          disabled={readOnly}
          t={t}
        />
        {canReply && (
          <ActionButton aria-expanded={open === "reply"} onClick={() => toggle("reply")}>
            {t.community.reply}
          </ActionButton>
        )}
        {canAccept && !readOnly && (
          <ActionButton disabled={busy} onClick={accept}>
            {comment.is_answer ? t.community.unaccept : t.community.accept}
          </ActionButton>
        )}
        {comment.can_edit && !readOnly && (
          <ActionButton aria-expanded={open === "edit"} onClick={() => toggle("edit")}>
            {t.community.edit}
          </ActionButton>
        )}
        {!mine && !readOnly && (
          <ActionButton aria-expanded={open === "report"} onClick={() => toggle("report")}>
            {t.community.report}
          </ActionButton>
        )}
        {comment.can_delete && (
          <ActionButton danger disabled={busy} onClick={remove}>
            {t.community.delete}
          </ActionButton>
        )}
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {open === "reply" && (
        <CommentForm postId={postId} parentId={comment.id} onDone={() => setOpen(null)} t={t} />
      )}
      {open === "edit" && (
        <CommentForm
          postId={postId}
          commentId={comment.id}
          initial={comment.body}
          onDone={() => setOpen(null)}
          t={t}
        />
      )}
      {open === "report" && <ReportForm target={{ comment_id: comment.id }} t={t} />}
    </div>
  );
}
