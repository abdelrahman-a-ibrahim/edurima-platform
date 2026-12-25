"use client";
/**
 * "Ask us" on the help page (#446), with or without an account. The hidden
 * `website` field is a trap for bots, as in the form for organisations: the API
 * drops whatever fills it and gives the same answer.
 */
import { type FormEvent, useState } from "react";

import { TextArea } from "@/components/admin/textarea";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

export function AskForm({
  name,
  email,
  locale,
  t,
}: {
  /** From the account of a signed-in person; they can change both. */
  name: string;
  email: string;
  locale: Locale;
  t: Pick<Dictionary, "help" | "errors">;
}) {
  const h = t.help;
  const { busy, problem, run } = useAction();
  const [sent, setSent] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (key: string) => String(form.get(key) ?? "").trim();
    const result = await run(() =>
      api.POST("/leads", {
        body: {
          kind: "question",
          name: text("name"),
          email: text("email"),
          message: text("message"),
          website: text("website"),
          locale,
        },
      }),
    );
    if (result?.data) setSent(true);
  }

  if (sent) {
    return (
      <Alert tone="success">
        <p className="font-semibold">{h.sentTitle}</p>
        <p>{h.sentBody}</p>
      </Alert>
    );
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={h.name}
          name="name"
          defaultValue={name}
          autoComplete="name"
          required
          maxLength={120}
        />
        <Field
          label={h.email}
          name="email"
          type="email"
          defaultValue={email}
          autoComplete="email"
          dir="ltr"
          required
        />
      </div>
      <TextArea
        label={h.message}
        hint={h.messageHint}
        name="message"
        rows={6}
        required
        minLength={10}
        maxLength={4000}
        dir="auto"
      />
      {/* The trap: out of sight, out of the tab order, ignored by screen readers. */}
      <div aria-hidden="true" className="sr-only">
        <label>
          Website
          <input name="website" tabIndex={-1} autoComplete="off" />
        </label>
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Button type="submit" disabled={busy} className="self-start">
        {h.send}
      </Button>
    </form>
  );
}
