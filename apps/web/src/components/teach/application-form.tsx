"use client";
/** Apply to teach (#476), without an account (#482). An admin reads it; the answer comes by email. */
import { type FormEvent, useCallback, useState } from "react";

import { TextArea } from "@/components/admin/textarea";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { interpolate } from "@/lib/format";

import type { TeachText } from "./types";

const EMPTY = { full_name: "", email: "", topic: "", about: "", link: "", website: "" };

export function ApplicationForm({ locale, t }: { locale: Locale; t: TeachText }) {
  const x = t.teach;
  const { busy, problem, run } = useAction();
  const [values, setValues] = useState(EMPTY);
  const [sentTo, setSentTo] = useState<string | null>(null);
  // The long form is gone, so the page is shorter: bring the answer into view.
  const show = useCallback((box: HTMLDivElement | null) => {
    box?.scrollIntoView?.({ block: "center" });
  }, []);
  /** Value and handler of one input. */
  const bind = (name: keyof typeof EMPTY) => ({
    name,
    value: values[name],
    onChange: (e: { target: { value: string } }) =>
      setValues((old) => ({ ...old, [name]: e.target.value })),
  });

  async function send(event: FormEvent) {
    event.preventDefault();
    const body = { ...values, locale, link: values.link.trim() || null };
    if (await run(() => api.POST("/instructor-applications", { body }))) setSentTo(values.email);
  }

  if (sentTo) {
    return (
      <div ref={show}>
        <Alert tone="success">
          <p className="font-bold">{x.sentTitle}</p>
          <p className="break-words">{interpolate(x.sentBody, { email: sentTo })}</p>
        </Alert>
      </div>
    );
  }
  return (
    <form method="post" onSubmit={send} className="flex w-full flex-col gap-5">
      <Field
        label={x.name}
        autoComplete="name"
        required
        minLength={2}
        maxLength={120}
        {...bind("full_name")}
      />
      <Field
        label={x.email}
        hint={x.emailHint}
        type="email"
        autoComplete="email"
        dir="ltr"
        required
        maxLength={254}
        {...bind("email")}
      />
      <Field
        label={x.topic}
        hint={x.topicHint}
        required
        minLength={3}
        maxLength={200}
        {...bind("topic")}
      />
      <TextArea
        label={x.about}
        hint={x.aboutHint}
        required
        minLength={20}
        maxLength={2000}
        rows={6}
        dir="auto"
        {...bind("about")}
      />
      <Field
        label={x.link}
        hint={x.linkHint}
        type="url"
        dir="ltr"
        maxLength={300}
        {...bind("link")}
      />
      {/* A trap for bots: people and screen readers never meet this field. */}
      <div className="sr-only" aria-hidden="true">
        <label>
          Website
          <input type="text" tabIndex={-1} autoComplete="off" {...bind("website")} />
        </label>
      </div>
      {problem && (
        <Alert tone="error">
          {problem.code === "validation_error" ? x.checkFields : errorMessage(t, problem)}
        </Alert>
      )}
      <Button type="submit" disabled={busy} className="self-start">
        {x.send}
      </Button>
    </form>
  );
}
