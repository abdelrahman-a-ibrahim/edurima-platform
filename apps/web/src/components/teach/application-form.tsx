"use client";
/** Apply to teach (#476). An admin reads it; the answer comes by email. */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { TextArea } from "@/components/admin/textarea";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

import type { TeachText } from "./types";

export function ApplicationForm({
  initial,
  t,
}: {
  /** What they wrote last time, after a refusal. */
  initial?: { topic: string; about: string; link: string | null };
  t: TeachText;
}) {
  const x = t.teach;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [topic, setTopic] = useState(initial?.topic ?? "");
  const [about, setAbout] = useState(initial?.about ?? "");
  const [link, setLink] = useState(initial?.link ?? "");

  async function send(event: FormEvent) {
    event.preventDefault();
    const body = { topic, about, link: link.trim() || null };
    // The page then shows that it waits.
    if (await run(() => api.POST("/me/instructor-application", { body }))) router.refresh();
  }

  return (
    <form onSubmit={send} className="flex w-full flex-col gap-5">
      <Field
        label={x.topic}
        hint={x.topicHint}
        required
        minLength={3}
        maxLength={200}
        value={topic}
        onChange={(e) => setTopic(e.target.value)}
      />
      <TextArea
        label={x.about}
        hint={x.aboutHint}
        required
        minLength={20}
        maxLength={2000}
        rows={6}
        dir="auto"
        value={about}
        onChange={(e) => setAbout(e.target.value)}
      />
      <Field
        label={x.link}
        hint={x.linkHint}
        type="url"
        dir="ltr"
        maxLength={300}
        value={link}
        onChange={(e) => setLink(e.target.value)}
      />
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
