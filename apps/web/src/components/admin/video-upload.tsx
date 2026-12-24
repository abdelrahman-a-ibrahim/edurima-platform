"use client";
/**
 * Form that adds a video to the library (#13). The file goes from the browser
 * straight to private storage in parts (see lib/video-upload.ts).
 */
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { formatNumber, interpolate } from "@/lib/format";
import { uploadParts, videoProblem } from "@/lib/video-upload";

/** PUT one part, reporting bytes sent (XHR: fetch can't report upload progress). */
function sendPart(
  url: string,
  body: Blob,
  onSent: (bytes: number) => void,
  signal: AbortSignal,
): Promise<boolean> {
  return new Promise((resolve) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    xhr.upload.onprogress = (e) => onSent(e.loaded);
    xhr.onload = () => resolve(xhr.status >= 200 && xhr.status < 300);
    // Also fires after abort(), so the promise always settles.
    xhr.onloadend = () => resolve(false);
    signal.addEventListener("abort", () => xhr.abort(), { once: true });
    xhr.send(body);
  });
}

export function VideoUpload({ locale, t }: { locale: Locale; t: Dictionary["adminVideos"] }) {
  const router = useRouter();
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const running = useRef<AbortController | null>(null);
  const uploading = progress !== null;

  // Closing the tab would lose the upload, so the browser asks first.
  useEffect(() => {
    if (!uploading) return;
    const ask = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [uploading]);

  // Leaving the page inside the site stops the upload.
  useEffect(() => () => running.current?.abort(), []);

  /** Start, send every part, finish; a stopped upload is deleted again. */
  async function upload(title: string, file: File): Promise<boolean> {
    const abort = new AbortController();
    running.current = abort;
    const started = await withRefresh(() =>
      api.POST("/admin/videos", { body: { title, size: file.size } }),
    );
    if (!started.data) return false;
    const { video, part_bytes, part_count } = started.data;
    const path = { params: { path: { video_id: video.id } } };
    const sent = await uploadParts({
      file,
      partBytes: part_bytes,
      partCount: part_count,
      partUrl: async (number) => {
        const { data } = await withRefresh(() =>
          api.POST("/admin/videos/{video_id}/parts", { ...path, body: { numbers: [number] } }),
        );
        return data?.[0]?.url ?? null;
      },
      send: (url, body, onSent) => sendPart(url, body, onSent, abort.signal),
      onProgress: setProgress,
      cancelled: () => abort.signal.aborted,
    });
    if (sent) {
      const done = await withRefresh(() => api.POST("/admin/videos/{video_id}/complete", path));
      if (done.data?.status === "uploaded") return true;
    }
    await withRefresh(() => api.DELETE("/admin/videos/{video_id}", path));
    // Cancelling is not an error.
    return abort.signal.aborted;
  }

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const title = String(data.get("title")).trim();
    const file = data.get("file") as File;
    const problem = videoProblem(file);
    if (!title) return setError(t.errTitle);
    if (problem) return setError(problem === "size" ? t.errSize : t.errType);
    setError(null);
    setProgress(0);
    const ok = await upload(title, file).catch(() => false);
    setProgress(null);
    if (ok) form.reset();
    else setError(t.errUpload);
    router.refresh();
  }

  const field = "border-stroke bg-surface w-full rounded-xl border-2 px-3 py-2";
  return (
    <form
      onSubmit={onSubmit}
      noValidate
      className="border-ink bg-surface mt-6 flex max-w-2xl flex-col gap-4 rounded-2xl border-2 p-5"
    >
      {error && <Alert tone="error">{error}</Alert>}
      <label className="flex flex-col gap-1 text-sm font-semibold">
        {t.name}
        <input name="title" maxLength={200} disabled={uploading} dir="auto" className={field} />
      </label>
      <label className="flex flex-col gap-1 text-sm font-semibold">
        {t.file}
        <input
          name="file"
          type="file"
          accept="video/mp4"
          disabled={uploading}
          aria-describedby="video-file-hint"
          className={field}
        />
        <span id="video-file-hint" className="text-ink-muted font-normal">
          {t.fileHint}
        </span>
      </label>
      {uploading ? (
        <div className="flex flex-col gap-2">
          <progress value={progress} max={100} className="accent-accent h-3 w-full" />
          <div className="flex items-center justify-between gap-3">
            <span role="status" className="text-sm">
              {interpolate(t.uploading, { n: formatNumber(progress, locale) })}
            </span>
            <Button type="button" variant="ghost" onClick={() => running.current?.abort()}>
              {t.cancel}
            </Button>
          </div>
        </div>
      ) : (
        <Button type="submit" className="self-start">
          {t.upload}
        </Button>
      )}
    </form>
  );
}
