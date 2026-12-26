"use client";
/**
 * Files of a lesson (#15), of a live lecture (#424) or of homework (#456). A download address works for minutes, so it is
 * asked for at the click, not when the page loads.
 */
import { useState } from "react";

import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { cn } from "@/lib/cn";
import { formatBytes, interpolate } from "@/lib/format";

/** Ask for the address of one file. */
function address(of: "lesson" | "lecture" | "homework", id: string) {
  const file = { params: { path: { file_id: id } } };
  if (of === "lecture") return api.GET("/session-files/{file_id}/download", file);
  if (of === "homework") return api.GET("/homework-files/{file_id}/download", file);
  return api.GET("/attachments/{attachment_id}/download", {
    params: { path: { attachment_id: id } },
  });
}

export function Downloads({
  files,
  of,
  compact = false,
  locale,
  t,
}: {
  files: components["schemas"]["AttachmentOut"][];
  of: "lesson" | "lecture" | "homework";
  /** Without the heading, inside a list of lectures. */
  compact?: boolean;
  locale: Locale;
  t: Dictionary["learn"];
}) {
  const [failed, setFailed] = useState(false);

  async function download(id: string) {
    setFailed(false);
    try {
      const { data } = await withRefresh(() => address(of, id));
      // Storage answers with "attachment", so the page stays where it is.
      if (data) window.location.assign(data.url);
      else setFailed(true);
    } catch {
      setFailed(true);
    }
  }

  return (
    <div>
      {!compact && <h2 className="font-display text-xl font-bold">{t.files}</h2>}
      <ul
        aria-label={compact ? t.files : undefined}
        className={cn("flex flex-wrap gap-2", !compact && "mt-2")}
      >
        {files.map((f) => (
          <li key={f.id}>
            <Button
              type="button"
              variant="pill"
              aria-label={interpolate(t.download, { name: f.name })}
              onClick={() => download(f.id)}
            >
              <bdi>{f.name}</bdi>
              <span className="text-ink-muted font-normal">{formatBytes(f.bytes, locale)}</span>
            </Button>
          </li>
        ))}
      </ul>
      {failed && (
        <p role="alert" className="text-danger mt-2 text-sm">
          {t.problem}
        </p>
      )}
    </div>
  );
}
