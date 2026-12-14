"use client";
/**
 * Email confirmation page body (#90): posts the token from the link once on
 * load, then shows success (with a login button) or the failure reason.
 */
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { api } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";

import type { AuthText } from "./types";

export function VerifyEmail({ locale, t }: { locale: Locale; t: AuthText }) {
  const token = useSearchParams().get("token") ?? "";
  const [state, setState] = useState<"working" | "done" | Problem>("working");
  // React may run effects twice in development; the token must be posted once.
  const posted = useRef(false);

  useEffect(() => {
    if (posted.current) return;
    posted.current = true;
    api.POST("/auth/verify", { body: { token } }).then(({ response, error }) => {
      setState(response.ok ? "done" : ((error as Problem) ?? { code: "invalid_token" }));
    });
  }, [token]);

  if (state === "working") return <p className="text-ink-muted">{t.auth.verifyTitle}</p>;
  if (state === "done") {
    return (
      <div className="flex flex-col gap-4">
        <Alert tone="success">
          <p className="font-semibold">{t.auth.verifyDoneTitle}</p>
          <p>{t.auth.verifyDoneBody}</p>
        </Alert>
        <ButtonLink href={`/${locale}/login`}>{t.auth.goToLogin}</ButtonLink>
      </div>
    );
  }
  return (
    <Alert tone="error">
      <p className="font-semibold">{t.auth.verifyFailTitle}</p>
      <p>{errorMessage(t, state)}</p>
    </Alert>
  );
}
