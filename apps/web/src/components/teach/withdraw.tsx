"use client";
/** Take back an application nobody decided about yet (#476). */
import { useRouter } from "next/navigation";

import { useAction } from "@/components/forms/use-action";
import { api } from "@/lib/api/client";

import { Confirm } from "./confirm";
import type { TeachText } from "./types";

export function Withdraw({ t }: { t: TeachText }) {
  const x = t.teach;
  const router = useRouter();
  const { busy, problem, run } = useAction();

  async function withdraw() {
    if (await run<unknown>(() => api.DELETE("/me/instructor-application"))) router.refresh();
  }

  return (
    <Confirm
      label={x.withdraw}
      question={x.withdrawConfirm}
      yes={x.withdrawYes}
      no={x.keep}
      busy={busy}
      problem={problem}
      errors={t}
      onYes={withdraw}
    />
  );
}
