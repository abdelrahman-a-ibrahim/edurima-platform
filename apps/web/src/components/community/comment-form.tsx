"use client";
/** Writes a comment or a reply, or changes one (#360). */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { ActionButton } from "@/components/community/action-button";
import { CodeTextArea } from "@/components/community/code-textarea";
import { useAction } from "@/components/community/use-action";
import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

type Props = {
  postId: string;
  /** Set for a reply. */
  parentId?: string;
  /** Set when changing an existing comment. */
  commentId?: string;
  initial?: string;
  /** Closes the form (replies and edits open under a comment). */
  onDone?: () => void;
  t: Pick<Dictionary, "community" | "errors">;
};

export function CommentForm({ postId, parentId, commentId, initial = "", onDone, t }: Props) {
  const c = t.community;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [body, setBody] = useState(initial);
  const [empty, setEmpty] = useState(false);

  async function send(event: FormEvent) {
    event.preventDefault();
    setEmpty(!body.trim());
    if (!body.trim()) return;
    const answer = await run<unknown>(() =>
      commentId
        ? api.PUT("/community/comments/{comment_id}", {
            params: { path: { comment_id: commentId } },
            body: { body },
          })
        : api.POST("/community/posts/{post_id}/comments", {
            params: { path: { post_id: postId } },
            body: { body, parent_id: parentId ?? null },
          }),
    );
    if (!answer) return;
    setBody("");
    onDone?.();
    router.refresh();
  }

  return (
    <form onSubmit={send} className="mt-3 flex flex-col gap-3">
      <CodeTextArea
        label={commentId ? c.edit : parentId ? c.replyLabel : c.commentLabel}
        insertCode={c.insertCode}
        value={body}
        onText={setBody}
        error={empty ? c.required : undefined}
        rows={commentId || parentId ? 3 : 4}
        maxLength={5000}
        // Opened by pressing "Reply" or "Edit": typing can start at once.
        autoFocus={Boolean(onDone)}
      />
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={busy}>
          {busy ? c.saving : commentId ? c.save : parentId ? c.replySend : c.commentSend}
        </Button>
        {onDone && <ActionButton onClick={onDone}>{c.cancel}</ActionButton>}
      </div>
    </form>
  );
}
