"use client";
/**
 * Files of one live lecture, for its staff (#424): a button that opens the
 * list, where files are added, downloaded and removed. The list loads when it
 * is opened, so a group with many lectures asks for nothing up front.
 */
import { useState } from "react";

import { type FileCalls, FileList, type StoredFile } from "@/components/admin/file-list";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

export function LectureFiles({
  sessionId,
  locale,
  t,
}: {
  sessionId: string;
  locale: Locale;
  t: Pick<Dictionary, "adminFiles" | "errors">;
}) {
  const a = t.adminFiles;
  // null: closed.
  const [files, setFiles] = useState<StoredFile[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const params = { path: { session_id: sessionId } };

  async function open() {
    setError(null);
    try {
      const { data, error: refused } = await withRefresh(() =>
        api.GET("/sessions/{session_id}/files", { params }),
      );
      if (data) setFiles(data);
      else setError(errorMessage(t, (refused as Problem | undefined) ?? {}));
    } catch {
      setError(errorMessage(t, {}));
    }
  }

  const calls: FileCalls = {
    sign: (body) => api.POST("/sessions/{session_id}/files/upload", { params, body }),
    attach: (body) => api.POST("/sessions/{session_id}/files", { params, body }),
    remove: (id) => api.DELETE("/session-files/{file_id}", { params: { path: { file_id: id } } }),
    address: (id) =>
      api.GET("/session-files/{file_id}/download", { params: { path: { file_id: id } } }),
  };

  return (
    <div className="mt-3">
      <Button
        type="button"
        variant="pill"
        aria-expanded={files !== null}
        onClick={() => (files === null ? open() : setFiles(null))}
      >
        {files === null ? a.show : a.hide}
      </Button>
      {files !== null && (
        <FileList
          title={a.title}
          files={files}
          onChange={setFiles}
          calls={calls}
          locale={locale}
          t={t}
        />
      )}
      {error && (
        <p role="alert" className="text-danger mt-2 text-sm">
          {error}
        </p>
      )}
    </div>
  );
}
