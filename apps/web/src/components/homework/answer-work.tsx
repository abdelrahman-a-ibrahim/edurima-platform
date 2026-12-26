"use client";
/**
 * The instructor's answer to one student's work (#456): a comment, then "accept"
 * or "ask for another try". An answer that was already sent can be changed until
 * the student hands in again.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { TextArea } from "@/components/admin/textarea";
import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { HomeworkWorks } from "@/lib/homework";

type Work = HomeworkWorks["works"][number];

export function AnswerWork({
  work,
  t,
}: {
  work: Work;
  t: Pick<Dictionary, "homework" | "errors">;
}) {
  const h = t.homework;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [open, setOpen] = useState(work.status === "handed_in");
  const [comment, setComment] = useState(work.status === "handed_in" ? "" : work.comment);
  const [empty, setEmpty] = useState(false);

  async function send(result: "accepted" | "again") {
    // "Try again" without a word helps nobody.
    if (result === "again" && !comment.trim()) return setEmpty(true);
    const answer = await run(() =>
      api.PUT("/homework-works/{work_id}/answer", {
        params: { path: { work_id: work.id } },
        body: { result, comment, seen: work.handed_in_at },
      }),
    );
    if (answer) setOpen(false);
    // Also after a refusal: the student may have changed the work meanwhile.
    router.refresh();
  }

  if (!open) {
    return (
      <Button type="button" variant="pill" onClick={() => setOpen(true)} className="self-start">
        {h.change}
      </Button>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <TextArea
        label={h.comment}
        hint={h.commentHint}
        rows={3}
        maxLength={5000}
        dir="auto"
        value={comment}
        error={empty ? h.needComment : undefined}
        onChange={(e) => {
          setComment(e.target.value);
          setEmpty(false);
        }}
      />
      <div className="flex flex-wrap gap-2">
        <Button type="button" disabled={busy} onClick={() => send("accepted")}>
          {h.accept}
        </Button>
        <Button type="button" variant="secondary" disabled={busy} onClick={() => send("again")}>
          {h.again}
        </Button>
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
