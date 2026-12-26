"use client";
/**
 * Files with something staff manage: a lesson (#15), a project (#385) or a live
 * lecture (#424). Students use it for the files of their homework (#456).
 *
 * The file goes straight to private storage with a signed address; the API
 * checks the type and size before signing, and the size again after.
 */
import { useState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { formatBytes, formatNumber, interpolate } from "@/lib/format";
import { putFile } from "@/lib/put-file";

export type StoredFile = { id: string; name: string; bytes: number };
type Answer<T> = { data?: T; error?: unknown; response: Response };
type Ticket = { key: string; url: string; headers: Record<string, string> };

/** The calls that differ between a lesson, a project and a lecture. */
export type FileCalls = {
  sign: (body: { name: string; size: number }) => Promise<Answer<Ticket>>;
  attach: (body: { name: string; key: string }) => Promise<Answer<StoredFile[]>>;
  remove: (id: string) => Promise<Answer<StoredFile[]>>;
  /** Where to download the file from; without it the names are plain text. */
  address?: (id: string) => Promise<Answer<{ url: string }>>;
};

export function FileList({
  title,
  files,
  onChange,
  calls,
  note,
  locale,
  t,
}: {
  title: string;
  files: StoredFile[];
  onChange: (files: StoredFile[]) => void;
  calls: FileCalls;
  /** A word next to a file, for example that it is still being checked. */
  note?: (file: StoredFile) => string | null;
  locale: Locale;
  t: Pick<Dictionary, "adminFiles" | "errors">;
}) {
  const a = t.adminFiles;
  const [progress, setProgress] = useState<number | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  /** Show why the API refused. */
  function explain(problem: unknown) {
    const p = (problem as Problem | undefined) ?? {};
    setError(a.problems[p.reason as keyof typeof a.problems] ?? errorMessage(t, p));
  }

  // Sign, upload, attach.
  async function upload(file: File) {
    setError(null);
    setProgress(0);
    try {
      const ticket = await withRefresh(() => calls.sign({ name: file.name, size: file.size }));
      if (!ticket.data) return explain(ticket.error);
      const { url, headers, key } = ticket.data;
      if (!(await putFile(url, headers, file, setProgress))) return setError(a.failed);
      const { data, error: refused } = await withRefresh(() =>
        calls.attach({ name: file.name, key }),
      );
      if (data) onChange(data);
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
    const { data, error: refused } = await withRefresh(() => calls.remove(id));
    if (data) onChange(data);
    else explain(refused);
  }

  /** The address works for minutes, so it is asked for at the click. */
  async function download(id: string) {
    setError(null);
    const { data, error: refused } = await withRefresh(() => calls.address!(id));
    if (data) window.location.assign(data.url);
    else explain(refused);
  }

  return (
    <div className="mt-4 flex flex-col gap-2">
      <h4 className="text-sm font-semibold">{title}</h4>
      <ul className="flex flex-col gap-1">
        {files.map((f) => (
          <li key={f.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="min-w-0 break-words">
              {calls.address ? (
                <button
                  type="button"
                  className="text-accent font-semibold underline"
                  onClick={() => download(f.id)}
                >
                  <bdi>{f.name}</bdi>
                </button>
              ) : (
                <bdi>{f.name}</bdi>
              )}{" "}
              <span className="text-ink-muted">
                {[formatBytes(f.bytes, locale), note?.(f)].filter(Boolean).join(" · ")}
              </span>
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
        <label className="border-ink hover:bg-surface-2 focus-within:outline-accent relative w-fit cursor-pointer rounded-full border-2 px-3 py-1 text-sm font-semibold focus-within:outline-3">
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
