"use client";
/** Type a certificate's code to check it (#425). */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";

export function CheckForm({ locale, t }: { locale: Locale; t: Dictionary["certificate"] }) {
  const router = useRouter();
  const [code, setCode] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    if (code.trim()) router.push(`/${locale}/verify/${encodeURIComponent(code.trim())}`);
  }

  return (
    <form onSubmit={submit} className="flex max-w-md flex-col gap-4">
      <Field
        label={t.code}
        hint={t.codeHint}
        dir="ltr"
        autoComplete="off"
        spellCheck={false}
        maxLength={40}
        value={code}
        onChange={(e) => setCode(e.target.value)}
      />
      <Button type="submit" className="self-start" disabled={!code.trim()}>
        {t.check}
      </Button>
    </form>
  );
}
