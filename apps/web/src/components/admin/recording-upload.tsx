"use client";
/**
 * Upload, replace or remove one lecture's recording (#163).
 *
 * The file never passes through our servers:
 * 1. POST /admin/sessions/{id}/recording/upload returns a presigned PUT URL.
 * 2. The browser uploads the MP4 straight to private storage (XHR, so the
 *    admin sees progress; fetch can't report upload progress).
 * 3. PUT /admin/sessions/{id}/recording attaches it. The API checks the type
 *    and size again, and deletes any old recording.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { formatNumber, interpolate } from "@/lib/format";

/** Same limit as the API's RECORDING_MAX_BYTES default (checked there too). */
const MAX_BYTES = 10 * 1024 ** 3;

/** PUT the file to the presigned URL, reporting progress from 0 to 100. */
function putFile(
  url: string,
  headers: Record<string, string>,
  file: File,
  onProgress: (percent: number) => void,
): Promise<boolean> {
  return new Promise((resolve) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    for (const [name, value] of Object.entries(headers)) xhr.setRequestHeader(name, value);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.floor((e.loaded / e.total) * 100));
    };
    xhr.onload = () => resolve(xhr.status >= 200 && xhr.status < 300);
    xhr.onerror = () => resolve(false);
    xhr.send(file);
  });
}

export function RecordingUpload({
  sessionId,
  hasRecording,
  locale,
  t,
}: {
  sessionId: string;
  hasRecording: boolean;
  locale: Locale;
  t: Pick<Dictionary, "adminCohorts">;
}) {
  const router = useRouter();
  const a = t.adminCohorts;
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const path = { params: { path: { session_id: sessionId } } };

  // Presign, upload, attach; any failure leaves the current recording untouched.
  async function upload(file: File) {
    setError(null);
    if (file.type !== "video/mp4" || file.size > MAX_BYTES) {
      setError(a.errRecordingType);
      return;
    }
    setProgress(0);
    const ticket = await withRefresh(() =>
      api.POST("/admin/sessions/{session_id}/recording/upload", path),
    );
    const ok =
      ticket.response.ok &&
      ticket.data &&
      (await putFile(ticket.data.url, ticket.data.headers, file, setProgress));
    const attached =
      ok &&
      ticket.data &&
      (
        await withRefresh(() =>
          api.PUT("/admin/sessions/{session_id}/recording", {
            ...path,
            body: { key: ticket.data.key },
          }),
        )
      ).response.ok;
    setProgress(null);
    if (attached) router.refresh();
    else setError(a.errUploadFailed);
  }

  // Delete the recording after the admin confirms.
  async function remove() {
    setConfirmRemove(false);
    const { response } = await withRefresh(() =>
      api.DELETE("/admin/sessions/{session_id}/recording", path),
    );
    if (response.ok) router.refresh();
    else setError(a.errUploadFailed);
  }

  return (
    <div className="border-stroke mt-3 flex flex-col gap-2 border-t pt-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold">
          {hasRecording ? `✓ ${a.recordingAttached}` : a.recording}
        </span>
        {progress !== null ? (
          <span role="status" className="text-ink-muted text-sm">
            {interpolate(a.uploading, { n: formatNumber(progress, locale) })}
          </span>
        ) : confirmRemove ? (
          <>
            <span className="text-sm">{a.removeRecordingConfirm}</span>
            <Button type="button" onClick={remove}>
              {a.yes}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setConfirmRemove(false)}>
              {a.no}
            </Button>
          </>
        ) : (
          <>
            {/* A styled label opens the native file picker. */}
            <label className="border-ink hover:bg-surface-2 cursor-pointer rounded-full border-2 px-3 py-1 text-sm font-semibold">
              {hasRecording ? a.replaceRecording : a.uploadRecording}
              <input
                type="file"
                accept="video/mp4"
                className="sr-only"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file) void upload(file);
                }}
              />
            </label>
            {hasRecording && (
              <Button
                type="button"
                variant="ghost"
                className="text-danger"
                onClick={() => setConfirmRemove(true)}
              >
                {a.removeRecording}
              </Button>
            )}
          </>
        )}
      </div>
      <p className="text-ink-muted text-xs">{a.recordingHint}</p>
      {error && (
        <p role="alert" className="text-danger text-sm">
          {error}
        </p>
      )}
    </div>
  );
}
