"use client";
/**
 * Write to the students of a group (#433): a form that asks once more before it
 * sends, and the messages sent so far. Used by the group's instructor and by admins.
 */
import { useState } from "react";

import { TextArea } from "@/components/admin/textarea";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { type GroupMessage, MessageItem } from "@/components/learning/group-messages";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

export function WriteToGroup({
  cohortId,
  initial,
  locale,
  timeZone,
  t,
}: {
  cohortId: string;
  initial: GroupMessage[];
  locale: Locale;
  timeZone: string;
  t: Pick<Dictionary, "groupMessages" | "errors">;
}) {
  const g = t.groupMessages;
  const { busy, problem, run } = useAction();
  const [messages, setMessages] = useState(initial);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  // "send", or the id of the message to delete.
  const [asking, setAsking] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  // One id per text: sending it twice is one message.
  const [key, setKey] = useState(() => crypto.randomUUID());
  const ready = title.trim().length >= 3 && body.trim().length > 0;

  async function send() {
    const answer = await run(() =>
      api.PUT("/cohorts/{cohort_id}/messages/{message_id}", {
        params: { path: { cohort_id: cohortId, message_id: key } },
        body: { title, body },
      }),
    );
    setAsking(null);
    if (!answer?.data) return;
    setMessages(answer.data);
    setTitle("");
    setBody("");
    setKey(crypto.randomUUID());
    setSent(true);
  }

  async function remove(id: string) {
    const answer = await run(() =>
      api.DELETE("/cohorts/{cohort_id}/messages/{message_id}", {
        params: { path: { cohort_id: cohortId, message_id: id } },
      }),
    );
    setAsking(null);
    if (answer?.data) setMessages(answer.data);
  }

  return (
    <div className="flex flex-col gap-4">
      <form
        className="border-stroke bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5"
        onSubmit={(e) => {
          e.preventDefault();
          if (ready) setAsking("send");
        }}
      >
        <p className="text-ink-muted text-sm">{g.hint}</p>
        <Field
          label={g.subject}
          maxLength={120}
          dir="auto"
          value={title}
          onChange={(e) => {
            setTitle(e.target.value);
            setAsking(null);
            setSent(false);
          }}
        />
        <TextArea
          label={g.text}
          rows={5}
          maxLength={3000}
          dir="auto"
          value={body}
          onChange={(e) => {
            setBody(e.target.value);
            setAsking(null);
            setSent(false);
          }}
        />
        {asking === "send" ? (
          <div className="flex flex-wrap items-center gap-3">
            <p className="w-full font-semibold">{g.sendConfirm}</p>
            <Button type="button" disabled={busy} onClick={send}>
              {g.sendYes}
            </Button>
            <Button type="button" variant="secondary" onClick={() => setAsking(null)}>
              {g.cancel}
            </Button>
          </div>
        ) : (
          <Button type="submit" disabled={busy || !ready} className="self-start">
            {g.send}
          </Button>
        )}
        {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
        {sent && <Alert tone="success">{g.sent}</Alert>}
      </form>

      {messages.length > 0 && (
        <ul className="flex flex-col gap-2">
          {messages.map((m) => (
            <MessageItem
              key={m.id}
              message={m}
              locale={locale}
              timeZone={timeZone}
              action={
                asking === m.id ? (
                  <div className="mt-3 flex flex-wrap items-center gap-3">
                    <p className="w-full text-sm font-semibold">{g.deleteConfirm}</p>
                    <Button
                      type="button"
                      variant="pill"
                      disabled={busy}
                      onClick={() => remove(m.id)}
                    >
                      {g.deleteYes}
                    </Button>
                    <Button type="button" variant="pill" onClick={() => setAsking(null)}>
                      {g.cancel}
                    </Button>
                  </div>
                ) : (
                  <Button
                    type="button"
                    variant="pill"
                    className="mt-3"
                    onClick={() => setAsking(m.id)}
                  >
                    {g.delete}
                  </Button>
                )
              }
            />
          ))}
        </ul>
      )}
    </div>
  );
}
