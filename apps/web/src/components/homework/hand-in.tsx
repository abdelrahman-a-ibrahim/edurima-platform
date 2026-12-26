"use client";
/**
 * The student's own work (#456): a text, links and files. Files are saved as soon
 * as they are added; the text and links with the button. While a file is being
 * checked for viruses, the page asks again every few seconds.
 */
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { type FileCalls, FileList } from "@/components/admin/file-list";
import { TextArea } from "@/components/admin/textarea";
import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { MyHomeworkDetail } from "@/lib/homework";
import { readLinks } from "@/lib/homework-links";

/** How often to ask whether a file was checked, and how many times. */
const ASK_EVERY_MS = 4000;
const ASK_TIMES = 30;

export function HandIn({
  homework,
  locale,
  t,
}: {
  homework: MyHomeworkDetail;
  locale: Locale;
  t: Pick<Dictionary, "homework" | "adminFiles" | "errors">;
}) {
  const h = t.homework;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [mine, setMine] = useState(homework);
  const [badLinks, setBadLinks] = useState(false);
  const [saved, setSaved] = useState(false);
  const params = { path: { homework_id: homework.id } };
  const file = (id: string) => ({ params: { path: { file_id: id } } });

  // Ask until every file has its verdict.
  const [asked, setAsked] = useState(0);
  const checking = mine.files.some((f) => f.status === "scanning");
  useEffect(() => {
    if (!checking || asked >= ASK_TIMES) return;
    const timer = setTimeout(async () => {
      const { data } = await withRefresh(() =>
        api.GET("/homework/{homework_id}", { params: { path: { homework_id: homework.id } } }),
      ).catch(() => ({ data: undefined }));
      if (data) setMine(data);
      setAsked((n) => n + 1);
    }, ASK_EVERY_MS);
    return () => clearTimeout(timer);
  }, [checking, asked, homework.id]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const links = readLinks(String(form.get("links")));
    setSaved(false);
    setBadLinks(links === null);
    if (links === null) return;
    const answer = await run(() =>
      api.PUT("/homework/{homework_id}/work", {
        params,
        body: { text: String(form.get("text")), links },
      }),
    );
    if (!answer?.data) return;
    setMine(answer.data);
    setSaved(true);
    router.refresh();
  }

  /** The API answers with the whole homework; the list needs its files. */
  function keep<T extends { data?: MyHomeworkDetail }>(answer: T) {
    if (answer.data) {
      setMine(answer.data);
      setAsked(0);
    }
    return { ...answer, data: answer.data?.files };
  }
  const calls: FileCalls = {
    sign: (body) => api.POST("/homework/{homework_id}/files/upload", { params, body }),
    attach: async (body) => keep(await api.POST("/homework/{homework_id}/files", { params, body })),
    remove: async (id) => keep(await api.DELETE("/homework-files/{file_id}", file(id))),
    address: (id) => api.GET("/homework-files/{file_id}/download", file(id)),
  };
  // The same list as staff use, with this page's limits.
  const texts = {
    errors: t.errors,
    adminFiles: {
      ...t.adminFiles,
      hint: h.filesHint,
      problems: {
        ...t.adminFiles.problems,
        attachment_size: h.tooBig,
        too_many_attachments: h.tooMany,
      },
    },
  };

  return (
    <form
      onSubmit={submit}
      className="border-ink bg-surface flex flex-col gap-5 rounded-3xl border-2 p-6"
    >
      <TextArea
        label={h.text}
        name="text"
        rows={8}
        maxLength={5000}
        dir="auto"
        defaultValue={homework.text}
        onChange={() => setSaved(false)}
      />
      <TextArea
        label={h.links}
        hint={h.linksHint}
        name="links"
        rows={3}
        dir="ltr"
        defaultValue={homework.links.join("\n")}
        error={badLinks ? h.badLinks : undefined}
        onChange={() => {
          setSaved(false);
          setBadLinks(false);
        }}
      />
      <FileList
        title={h.files}
        files={mine.files}
        onChange={() => {}}
        calls={calls}
        note={({ id }) => {
          const status = mine.files.find((f) => f.id === id)?.status;
          return status === "scanning" ? h.scanning : status === "refused" ? h.refused : null;
        }}
        locale={locale}
        t={texts}
      />
      <Button type="submit" disabled={busy} className="self-start">
        {mine.status === "handed_in" ? h.handInAgain : h.handIn}
      </Button>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {saved && <Alert tone="success">{h.saved}</Alert>}
    </form>
  );
}
