"use client";
/** Invite somebody to teach by email, and see who answered (#476). */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { formatDate, interpolate } from "@/lib/format";
import type { Invitation } from "@/lib/instructors";

type Language = "ar" | "en";

export function InstructorInvitations({
  invitations,
  locale,
  t,
}: {
  invitations: Invitation[];
  locale: string;
  t: Pick<Dictionary, "adminInstructors" | "errors">;
}) {
  const a = t.adminInstructors;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [email, setEmail] = useState("");
  const [language, setLanguage] = useState<Language>(locale === "en" ? "en" : "ar");
  const [done, setDone] = useState<string | null>(null);
  // The language is always one of two, so a refused form means the address.
  const wrong = problem?.code === "validation_error";
  const day = (value: string) => formatDate(value, locale, "Africa/Cairo");
  const open = invitations.filter((i) => !i.accepted_at);
  const accepted = invitations.filter((i) => i.accepted_at);

  /** Send one, or the same one again. */
  async function send(to: string, language: Language) {
    setDone(null);
    const body = { email: to, locale: language };
    const answer = await run(() => api.POST("/admin/instructor-invitations", { body }));
    if (!answer?.data) return false;
    const { email: address, expires_at } = answer.data;
    setDone(interpolate(a.invited, { email: address, date: day(expires_at) }));
    router.refresh();
    return true;
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (await send(email.trim(), language)) setEmail("");
  }

  async function takeBack(id: string) {
    setDone(null);
    const params = { path: { invitation_id: id } };
    const answer = await run<unknown>(() =>
      api.DELETE("/admin/instructor-invitations/{invitation_id}", { params }),
    );
    if (answer) router.refresh();
  }

  return (
    <div className="mt-4 flex flex-col gap-5">
      <form
        onSubmit={submit}
        className="border-stroke bg-surface flex flex-col gap-5 rounded-2xl border-2 p-5"
      >
        <Field
          label={a.email}
          type="email"
          dir="ltr"
          required
          maxLength={254}
          value={email}
          error={wrong ? a.emailWrong : undefined}
          onChange={(e) => setEmail(e.target.value)}
        />
        <fieldset>
          <legend className="text-sm font-semibold">{a.language}</legend>
          <div className="mt-2 flex flex-wrap gap-6">
            {(["ar", "en"] as const).map((code) => (
              <label key={code} className="flex items-center gap-2">
                <input
                  type="radio"
                  name="invitation-language"
                  value={code}
                  checked={language === code}
                  onChange={() => setLanguage(code)}
                  className="accent-accent size-4"
                />
                <span lang={code}>{a.languages[code]}</span>
              </label>
            ))}
          </div>
        </fieldset>
        {problem && !wrong && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
        {done && <Alert tone="success">{done}</Alert>}
        <Button type="submit" disabled={busy} className="self-start">
          {a.invite}
        </Button>
      </form>

      {open.length > 0 && (
        <div>
          <h3 className="font-semibold">{a.openInvitations}</h3>
          <ul className="border-stroke bg-surface divide-stroke mt-2 divide-y rounded-2xl border-2">
            {open.map((i) => (
              <li
                key={i.id}
                className="flex flex-wrap items-center justify-between gap-2 px-4 py-3"
              >
                <div className="min-w-0 text-sm">
                  <p className="font-semibold break-all">
                    <bdi dir="ltr">{i.email}</bdi>
                  </p>
                  <p className="text-ink-muted">
                    {interpolate(i.expired ? a.expired : a.until, { date: day(i.expires_at) })}
                  </p>
                </div>
                <div className="flex flex-wrap gap-4 text-sm font-semibold">
                  <button
                    type="button"
                    disabled={busy}
                    aria-label={`${a.sendAgain}: ${i.email}`}
                    onClick={() => send(i.email, i.locale === "en" ? "en" : "ar")}
                    className="underline disabled:opacity-50"
                  >
                    {a.sendAgain}
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    aria-label={`${a.takeBack}: ${i.email}`}
                    onClick={() => takeBack(i.id)}
                    className="text-danger underline disabled:opacity-50"
                  >
                    {a.takeBack}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
      {accepted.length > 0 && (
        <details>
          <summary className="w-fit cursor-pointer font-semibold">{a.acceptedInvitations}</summary>
          <ul className="mt-2 flex flex-col gap-2 text-sm">
            {accepted.map((i) => (
              <li key={i.id} className="flex flex-wrap gap-x-3">
                <Link
                  href={`/${locale}/admin/people/${i.user_id}`}
                  className="break-all underline"
                  dir="ltr"
                >
                  {i.email}
                </Link>
                <span className="text-ink-muted">
                  {interpolate(a.accepted, { date: day(i.accepted_at!) })}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
