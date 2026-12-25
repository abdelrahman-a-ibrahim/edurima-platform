"use client";
/** A student with their own account tells their age once, to book a young course (#374). */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

export function MyBirthDate({
  today,
  t,
}: {
  today: string;
  t: Pick<Dictionary, "checkout" | "errors">;
}) {
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [birthDate, setBirthDate] = useState("");
  const s = t.checkout.student;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (await run(() => api.PUT("/me/birth-date", { body: { birth_date: birthDate } }))) {
      router.refresh();
    }
  }

  return (
    <details className="border-stroke rounded-2xl border-2 p-4">
      <summary className="cursor-pointer font-semibold">{s.meTitle}</summary>
      <form method="post" onSubmit={save} className="mt-4 flex flex-col items-start gap-4">
        <Field
          label={s.birthDate}
          hint={s.birthDateHint}
          type="date"
          max={today}
          value={birthDate}
          onChange={(e) => setBirthDate(e.target.value)}
        />
        {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
        <Button type="submit" variant="secondary" disabled={busy || !birthDate}>
          {s.birthDateSave}
        </Button>
      </form>
    </details>
  );
}
