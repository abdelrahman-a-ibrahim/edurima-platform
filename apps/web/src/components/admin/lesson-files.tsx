"use client";
/**
 * Files students download with a lesson (#15): add and remove.
 *
 * The file goes straight to private storage with a signed address; the API
 * checks the type and size before signing, and the size again after.
 */
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatBytes, formatNumber, interpolate } from "@/lib/format";
import { putFile } from "@/lib/put-file";

type File_ = components["schemas"]["AttachmentOut"];

export function LessonFiles({
  lessonId,
  locale,
  t,
}: {
  lessonId: string;
  locale: Locale;
  t: Pick<Dictionary, "adminFiles" | "errors">;
}) {
  const a = t.adminFiles;
  const [files, setFiles] = useState<File_[]>([]);
  const [progress, setProgress] = useState<number | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let gone = false;
    withRefresh(() =>
      api.GET("/lessons/{lesson_id}/attachments", { params: { path: { lesson_id: lessonId } } }),
    )
      .then(({ data }) => {
        if (!gone && data) setFiles(data);
      })
      .catch(() => undefined);
    return () => {
      gone = true;
    };
  }, [lessonId]);

  /** Show why the API refused. */
  function explain(problem: unknown) {
    const p = (problem as Problem | undefined) ?? {};
    setError(a.problems[p.reason as keyof typeof a.problems] ?? errorMessage(t, p));
  }

  // Sign, upload, attach.
  async function upload(file: File) {
    setError(null);
    setProgress(0);
    const path = { params: { path: { lesson_id: lessonId } } };
    try {
      const ticket = await withRefresh(() =>
        api.POST("/admin/lessons/{lesson_id}/attachments/upload", {
          ...path,
          body: { name: file.name, size: file.size },
        }),
      );
      if (!ticket.data) return explain(ticket.error);
      const { url, headers, key } = ticket.data;
      if (!(await putFile(url, headers, file, setProgress))) return setError(a.failed);
      const { data, error: refused } = await withRefresh(() =>
        api.POST("/admin/lessons/{lesson_id}/attachments", {
          ...path,
          body: { name: file.name, key },
        }),
      );
      if (data) setFiles(data);
      else explain(refused);
    } catch {
      setError(a.failed);
    } finally {
      setProgress(null);
    }
  }

  async function remove(id: string) {
    setError(null);
    setRemoving(null);
    const { data, error: refused } = await withRefresh(() =>
      api.DELETE("/admin/attachments/{attachment_id}", { params: { path: { attachment_id: id } } }),
    );
    if (data) setFiles(data);
    else explain(refused);
  }

  return (
    <div className="mt-4 flex flex-col gap-2">
      <h4 className="text-sm font-semibold">{a.title}</h4>
      <ul className="flex flex-col gap-1">
        {files.map((f) => (
          <li key={f.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span>
              <bdi>{f.name}</bdi>{" "}
              <span className="text-ink-muted">{formatBytes(f.bytes, locale)}</span>
            </span>
            {removing === f.id ? (
              <span className="flex items-center gap-2">
                {a.removeConfirm}
                <Button type="button" onClick={() => remove(f.id)}>
                  {a.yes}
                </Button>
                <Button type="button" variant="ghost" onClick={() => setRemoving(null)}>
                  {a.no}
                </Button>
              </span>
            ) : (
              <Button
                type="button"
                variant="ghost"
                className="text-danger"
                aria-label={interpolate(a.remove, { name: f.name })}
                onClick={() => setRemoving(f.id)}
              >
                ✕
              </Button>
            )}
          </li>
        ))}
      </ul>
      {progress !== null ? (
        <p role="status" className="text-ink-muted text-sm">
          {interpolate(a.uploading, { n: formatNumber(progress, locale) })}
        </p>
      ) : (
        // A styled label opens the native file picker.
        <label className="border-ink hover:bg-surface-2 focus-within:outline-accent w-fit cursor-pointer rounded-full border-2 px-3 py-1 text-sm font-semibold focus-within:outline-3">
          {a.add}
          <input
            type="file"
            className="sr-only"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file) void upload(file);
            }}
          />
        </label>
      )}
      <p className="text-ink-muted text-xs">{a.hint}</p>
      {error && (
        <p role="alert" className="text-danger text-sm">
          {error}
        </p>
      )}
    </div>
  );
}
