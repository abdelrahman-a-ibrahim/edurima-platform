"use client";
/**
 * Account settings form (#226): full name and the language of emails and
 * notifications. The email language is separate from the site language: many
 * students browse in one and prefer messages in the other.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { cn } from "@/lib/cn";
import type { CurrentUser } from "@/lib/session";

type Language = "ar" | "en";

export function SettingsForm({
  user,
  t,
}: {
  user: Pick<CurrentUser, "full_name" | "email" | "username" | "managed" | "locale">;
  t: Pick<Dictionary, "settings" | "errors">;
}) {
  const router = useRouter();
  const [name, setName] = useState(user.full_name);
  const [language, setLanguage] = useState<Language>(user.locale === "en" ? "en" : "ar");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  // Save, then refresh so the header shows the new name.
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setSaved(false);
    setProblem(null);
    const { response, error } = await withRefresh(() =>
      api.PATCH("/me", {
        body: { full_name: name.trim(), locale: language },
      }),
    );
    setBusy(false);
    if (response.ok) {
      setSaved(true);
      router.refresh();
    } else {
      setProblem((error as Problem) ?? {});
    }
  }

  return (
    <form
      onSubmit={submit}
      className="border-stroke bg-surface flex flex-col gap-6 rounded-3xl border-2 p-6"
    >
      <Field
        label={t.settings.name}
        autoComplete="name"
        maxLength={120}
        value={name}
        // A child's name is the guardian's to change (#373).
        disabled={user.managed}
        hint={user.managed ? t.settings.managedName : undefined}
        onChange={(e) => setName(e.target.value)}
      />
      <Field
        label={user.managed ? t.settings.username : t.settings.email}
        hint={user.managed ? undefined : t.settings.emailHint}
        dir="ltr"
        value={user.email ?? user.username ?? ""}
        disabled
      />

      {/* Email language, as two large choices. */}
      <fieldset>
        <legend className="text-sm font-semibold">{t.settings.language}</legend>
        <p className="text-ink-muted mt-1 text-xs">{t.settings.languageHint}</p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {(["ar", "en"] as const).map((code) => (
            <label
              key={code}
              className={cn(
                "flex cursor-pointer items-center gap-3 rounded-2xl border-2 p-4 font-semibold transition",
                language === code
                  ? "border-ink shadow-[var(--shadow-chunky-sm)]"
                  : "border-stroke hover:border-ink",
              )}
            >
              <input
                type="radio"
                name="locale"
                value={code}
                checked={language === code}
                onChange={() => setLanguage(code)}
                className="accent-accent size-4"
              />
              <span lang={code}>{t.settings[code]}</span>
            </label>
          ))}
        </div>
      </fieldset>

      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {saved && <Alert tone="success">{t.settings.saved}</Alert>}
      <Button type="submit" disabled={busy || !name.trim()} className="self-start">
        {t.settings.save}
      </Button>
    </form>
  );
}
