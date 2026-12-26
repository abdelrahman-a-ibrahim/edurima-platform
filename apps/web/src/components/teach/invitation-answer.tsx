"use client";
/** Accept or decline an invitation to teach (#476). */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button, buttonClass } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

import { Confirm } from "./confirm";
import type { TeachText } from "./types";

export function InvitationAnswer({ locale, t }: { locale: string; t: TeachText }) {
  const x = t.teach;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [accepted, setAccepted] = useState(false);

  async function accept() {
    if (!(await run<unknown>(() => api.POST("/me/instructor-invitation/accept")))) return;
    // The API ended every session; this removes the cookies that are left here.
    await api.POST("/auth/logout").catch(() => null);
    setAccepted(true);
  }

  async function decline() {
    if (await run<unknown>(() => api.DELETE("/me/instructor-invitation"))) router.refresh();
  }

  if (accepted) {
    return (
      <>
        <Alert tone="success">
          <p className="font-bold">{x.acceptedTitle}</p>
          <p>{x.acceptedBody}</p>
        </Alert>
        {/* A plain link: a full load forgets the pages of the old session. */}
        <a
          href={`/${locale}/login?next=/${locale}/teaching/profile`}
          className={buttonClass("primary")}
        >
          {x.acceptedNext}
        </a>
      </>
    );
  }
  return (
    <>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Button type="button" disabled={busy} onClick={accept}>
        {x.accept}
      </Button>
      <Confirm
        label={x.decline}
        question={x.declineConfirm}
        yes={x.declineYes}
        no={t.teach.keep}
        busy={busy}
        errors={t}
        onYes={decline}
      />
    </>
  );
}
