"use client";
/** Takes the instructor's own profile off the site at once (#466). */
import { useRouter } from "next/navigation";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

export function HideProfile({ t }: { t: Pick<Dictionary, "instructors" | "errors"> }) {
  const router = useRouter();
  const { busy, problem, run } = useAction();

  // What they wrote stays, so this needs no "are you sure?".
  async function hide() {
    if (await run(() => api.DELETE("/instructor/profile/published"))) router.refresh();
  }

  return (
    <>
      <Button type="button" variant="ghost" className="text-danger" disabled={busy} onClick={hide}>
        {t.instructors.hide}
      </Button>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </>
  );
}
