"use client";
/** Decide about reported content: keep it, take it down, or suspend its writer (#361). */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { useAction } from "@/components/community/use-action";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

import { Select } from "../select";

type Texts = Pick<Dictionary, "adminCommunity" | "errors">;

type Props = {
  /** The reported post, or the reported comment. */
  target: { post_id: string } | { comment_id: string };
  authorId: string;
  suspended: boolean;
  t: Texts;
};

export function ReportActions({ target, authorId, suspended, t }: Props) {
  const c = t.adminCommunity;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [suspending, setSuspending] = useState(false);

  // Taking down can't be undone, so it asks first; keeping only closes the reports.
  async function decide(keep: boolean) {
    if (!keep && !window.confirm(c.confirmTakeDown)) return;
    const answer = await run(() =>
      api.POST("/admin/community/reports/decide", { body: { ...target, keep } }),
    );
    if (answer) router.refresh();
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" disabled={busy} onClick={() => decide(true)}>
          {c.keep}
        </Button>
        <Button
          variant="ghost"
          className="text-danger"
          disabled={busy}
          onClick={() => decide(false)}
        >
          {c.takeDown}
        </Button>
        {!suspended && (
          <Button
            variant="ghost"
            aria-expanded={suspending}
            onClick={() => setSuspending((open) => !open)}
          >
            {c.suspend}
          </Button>
        )}
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {suspending && !suspended && (
        <SuspendForm userId={authorId} t={t} onDone={() => setSuspending(false)} />
      )}
    </div>
  );
}

/** How long, and a note for the other admins. */
function SuspendForm({ userId, t, onDone }: { userId: string; t: Texts; onDone: () => void }) {
  const c = t.adminCommunity;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [length, setLength] = useState<keyof typeof c.days>("7");
  const [reason, setReason] = useState("");

  async function send(event: FormEvent) {
    event.preventDefault();
    const answer = await run(() =>
      api.PUT("/admin/community/members/{user_id}/suspension", {
        params: { path: { user_id: userId } },
        body: { days: length === "open" ? null : Number(length), reason },
      }),
    );
    if (!answer) return;
    onDone();
    router.refresh();
  }

  return (
    <form onSubmit={send} className="bg-surface-2 flex flex-col gap-4 rounded-xl p-4">
      <div>
        <h4 className="font-semibold">{c.suspendTitle}</h4>
        <p className="text-ink-muted text-sm">{c.suspendHint}</p>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Select
          label={c.length}
          value={length}
          onChange={(e) => setLength(e.target.value as keyof typeof c.days)}
        >
          {(["1", "7", "30", "open"] as const).map((key) => (
            <option key={key} value={key}>
              {c.days[key]}
            </option>
          ))}
        </Select>
        <Field
          label={c.note}
          dir="auto"
          maxLength={300}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Button type="submit" disabled={busy} className="self-start">
        {c.suspendSend}
      </Button>
    </form>
  );
}

/** Ends a suspension early. */
export function LiftSuspension({ userId, t }: { userId: string; t: Texts }) {
  const router = useRouter();
  const { busy, problem, run } = useAction();

  async function lift() {
    const answer = await run(() =>
      api.DELETE("/admin/community/members/{user_id}/suspension", {
        params: { path: { user_id: userId } },
      }),
    );
    if (answer) router.refresh();
  }

  return (
    <div className="flex flex-col gap-2">
      <Button variant="secondary" disabled={busy} onClick={lift}>
        {t.adminCommunity.lift}
      </Button>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
