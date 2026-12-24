"use client";
/** Files students download with a lesson (#15): add and remove. */
import { useEffect, useState } from "react";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";

import { type FileCalls, FileList, type StoredFile } from "./file-list";

export function LessonFiles({
  lessonId,
  locale,
  t,
}: {
  lessonId: string;
  locale: Locale;
  t: Pick<Dictionary, "adminFiles" | "errors">;
}) {
  const [files, setFiles] = useState<StoredFile[]>([]);
  const params = { path: { lesson_id: lessonId } };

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

  const calls: FileCalls = {
    sign: (body) => api.POST("/admin/lessons/{lesson_id}/attachments/upload", { params, body }),
    attach: (body) => api.POST("/admin/lessons/{lesson_id}/attachments", { params, body }),
    remove: (id) =>
      api.DELETE("/admin/attachments/{attachment_id}", { params: { path: { attachment_id: id } } }),
  };
  return (
    <FileList
      title={t.adminFiles.title}
      files={files}
      onChange={setFiles}
      calls={calls}
      locale={locale}
      t={t}
    />
  );
}
