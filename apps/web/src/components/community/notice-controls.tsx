"use client";
/** Reading notices and the email switch (#359, #360). */
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useAction } from "@/components/community/use-action";
import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

/** Opening a post reads the notices about it. Nothing to show, and nothing breaks if it fails. */
export function ReadNotices({ postId }: { postId: string }) {
  useEffect(() => {
    withRefresh(() => api.POST("/community/notices/read", { body: { post_id: postId } })).catch(
      () => {},
    );
  }, [postId]);
  return null;
}

/** Marks every notice as read. */
export function MarkAllRead({ t }: { t: Pick<Dictionary, "community" | "errors"> }) {
  const router = useRouter();
  const { busy, problem, run } = useAction();
  return (
    <div className="flex flex-col items-start gap-2">
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Button
        type="button"
        variant="pill"
        disabled={busy}
        onClick={async () => {
          if (await run(() => api.POST("/community/notices/read", { body: {} }))) router.refresh();
        }}
      >
        {t.community.markAllRead}
      </Button>
    </div>
  );
}

/** The switch the emails link to. It saves at once. */
export function EmailSwitch({
  initial,
  t,
}: {
  initial: boolean;
  t: Pick<Dictionary, "community" | "errors">;
}) {
  const { busy, problem, run } = useAction();
  const [on, setOn] = useState(initial);
  const [saved, setSaved] = useState(false);

  async function change(next: boolean) {
    setSaved(false);
    if (await run(() => api.PUT("/community/me", { body: { email_notices: next } }))) {
      setOn(next);
      setSaved(true);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <label className="flex items-center gap-3 font-semibold">
        <input
          type="checkbox"
          checked={on}
          disabled={busy}
          onChange={(e) => change(e.target.checked)}
          className="accent-accent size-5"
        />
        {t.community.emailLabel}
      </label>
      <p className="text-ink-muted text-sm">{t.community.emailHint}</p>
      {saved && (
        <p role="status" className="text-teal-ink text-sm font-semibold">
          {t.community.emailSaved}
        </p>
      )}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
