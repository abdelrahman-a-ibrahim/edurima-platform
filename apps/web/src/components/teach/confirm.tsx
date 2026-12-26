"use client";
/** A quiet button that asks once more before it acts. */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { errorMessage, type Problem } from "@/lib/api/errors";

export function Confirm({
  label,
  question,
  yes,
  no,
  busy,
  problem,
  errors,
  onYes,
}: {
  label: string;
  question: string;
  yes: string;
  no: string;
  busy: boolean;
  problem?: Problem | null;
  errors: Pick<Dictionary, "errors">;
  onYes: () => void;
}) {
  const [asking, setAsking] = useState(false);
  return (
    <>
      {asking ? (
        <div className="flex w-full flex-wrap items-center gap-2">
          <p className="w-full text-sm font-semibold">{question}</p>
          <Button type="button" variant="pill" disabled={busy} onClick={onYes}>
            {yes}
          </Button>
          <Button type="button" variant="pill" disabled={busy} onClick={() => setAsking(false)}>
            {no}
          </Button>
        </div>
      ) : (
        <Button type="button" variant="ghost" disabled={busy} onClick={() => setAsking(true)}>
          {label}
        </Button>
      )}
      {problem && <Alert tone="error">{errorMessage(errors, problem)}</Alert>}
    </>
  );
}
