"use client";
/** The student's own choices: another nickname, and leaving the board (#377). */
import { useRouter } from "next/navigation";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";

type Choice = components["schemas"]["MyChoiceIn"];

export function BoardChoice({
  onBoard,
  t,
}: {
  onBoard: boolean;
  t: Pick<Dictionary, "points" | "errors">;
}) {
  const router = useRouter();
  const { busy, problem, run } = useAction();

  async function send(choice: Partial<Choice>) {
    const body = { new_nickname: false, ...choice };
    if (await run(() => api.PUT("/me/points", { body }))) router.refresh();
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-3">
        <Button
          type="button"
          variant="secondary"
          disabled={busy}
          onClick={() => send({ new_nickname: true })}
        >
          {t.points.newNickname}
        </Button>
        <Button
          type="button"
          variant="ghost"
          disabled={busy}
          onClick={() => send({ on_board: !onBoard })}
        >
          {onBoard ? t.points.leave : t.points.join}
        </Button>
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
