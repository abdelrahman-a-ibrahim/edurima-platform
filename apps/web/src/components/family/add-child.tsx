"use client";
/**
 * Adds a child's account (#373). Under the consent age the guardian's
 * agreement appears and the button waits for it; the API checks both again.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { ageOn, type FamilyRules } from "@/lib/family";
import { formatNumber, interpolate } from "@/lib/format";
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "@/lib/password";

import { Consent } from "./consent";
import type { FamilyText } from "./types";

const EMPTY = { full_name: "", birth_date: "", username: "", password: "" };

export function AddChild({
  locale,
  rules,
  today,
  t,
}: {
  locale: Locale;
  rules: FamilyRules;
  /** Cairo's date when the page was made, so server and browser agree. */
  today: string;
  t: FamilyText;
}) {
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [form, setForm] = useState(EMPTY);
  const [agreed, setAgreed] = useState(false);
  const [added, setAdded] = useState<{ name: string; username: string } | null>(null);
  const f = t.family;

  const age = ageOn(form.birth_date, today);
  const fits = age !== null && age >= rules.youngest && age <= rules.oldest;
  const needsConsent = fits && age < rules.consent_age;
  const ready =
    fits &&
    form.full_name.trim() !== "" &&
    form.username.trim() !== "" &&
    form.password.length >= PASSWORD_MIN_LENGTH &&
    (!needsConsent || agreed);

  /** Props of the input for one field of the form. */
  const field = (name: keyof typeof EMPTY) => ({
    value: form[name],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) =>
      setForm((old) => ({ ...old, [name]: e.target.value })),
  });

  // Create the account, then show how the child logs in.
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setAdded(null);
    const answer = await run(() =>
      api.POST("/family/children", {
        body: {
          ...form,
          consent: needsConsent ? { version: rules.consent_version, locale } : null,
        },
      }),
    );
    if (!answer?.data) return;
    setAdded({ name: answer.data.full_name, username: answer.data.username });
    setForm(EMPTY);
    setAgreed(false);
    router.refresh();
  }

  const ages = {
    min: formatNumber(rules.youngest, locale),
    max: formatNumber(rules.oldest, locale),
  };
  return (
    <form
      method="post"
      onSubmit={submit}
      className="border-stroke bg-surface flex flex-col gap-5 rounded-3xl border-2 p-6"
    >
      <div>
        <h2 className="font-display text-2xl font-extrabold">{f.addTitle}</h2>
        <p className="text-ink-muted mt-1 text-sm">{interpolate(f.addBody, ages)}</p>
      </div>
      {added && (
        <Alert tone="success">
          <p>
            {interpolate(f.added, { name: added.name })}{" "}
            <bdi dir="ltr" className="font-mono font-semibold">
              {added.username}
            </bdi>
          </p>
        </Alert>
      )}
      <Field label={f.name} autoComplete="off" maxLength={120} required {...field("full_name")} />
      <Field
        label={f.birthDate}
        type="date"
        autoComplete="off"
        max={today}
        required
        error={age !== null && !fits ? interpolate(f.wrongAge, ages) : undefined}
        {...field("birth_date")}
      />
      <Field
        label={f.username}
        hint={f.usernameHint}
        dir="ltr"
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        maxLength={30}
        required
        {...field("username")}
      />
      <Field
        label={f.password}
        hint={f.passwordHint}
        type="password"
        reveal={{ show: f.show, hide: f.hide }}
        dir="ltr"
        autoComplete="new-password"
        maxLength={PASSWORD_MAX_LENGTH}
        required
        {...field("password")}
      />
      {needsConsent && <Consent locale={locale} checked={agreed} onChange={setAgreed} t={t} />}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Button type="submit" disabled={busy || !ready} className="self-start">
        {f.addButton}
      </Button>
    </form>
  );
}
