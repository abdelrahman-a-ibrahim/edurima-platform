"use client";
/**
 * The link from the email to a new address lands here (#435). A button, not on
 * load: programs that open links to check them must not change the account.
 */
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button, ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { api } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

import type { AuthText } from "./types";

export function ConfirmNewEmail({ locale, t }: { locale: Locale; t: AuthText }) {
  const token = useSearchParams().get("token") ?? "";
  const [state, setState] = useState<"ready" | "busy" | "done" | Problem>("ready");

  async function confirm() {
    setState("busy");
    const { response, error } = await api.POST("/auth/email/confirm", { body: { token } });
    setState(response.ok ? "done" : ((error as Problem) ?? {}));
  }

  if (state === "done") {
    return (
      <div className="flex flex-col gap-4">
        <Alert tone="success">{t.auth.newEmailDone}</Alert>
        {/* Asks for a login where nobody is signed in. */}
        <ButtonLink href={`/${locale}/dashboard`}>{t.auth.newEmailOpen}</ButtonLink>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      {typeof state === "object" && <Alert tone="error">{errorMessage(t, state)}</Alert>}
      <Button type="button" onClick={confirm} disabled={state === "busy"}>
        {t.auth.newEmailSubmit}
      </Button>
    </div>
  );
}
