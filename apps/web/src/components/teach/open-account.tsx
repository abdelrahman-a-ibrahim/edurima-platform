"use client";
/**
 * Behind the personal link of an invitation or an approval (#482). Somebody new
 * chooses a name and a password; somebody who has an account only confirms.
 */
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { AccountAgreement } from "@/components/auth/agree";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { agreedTerms } from "@/components/legal/agreement";
import { Button, buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "@/lib/password";

type Invitation = components["schemas"]["OpenInvitationOut"];

export function OpenAccount({
  locale,
  t,
}: {
  locale: Locale;
  t: Pick<Dictionary, "auth" | "errors" | "teach">;
}) {
  const x = t.teach;
  const token = useSearchParams().get("token") ?? "";
  const [invitation, setInvitation] = useState<Invitation | null>(null);
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState<Problem | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  // Whose link is it? Reading doesn't use it up.
  useEffect(() => {
    api
      .POST("/instructor-invitations/open", { body: { token } })
      .then(({ data, error }) => {
        if (data) {
          setInvitation(data);
          setName(data.full_name);
        } else setProblem((error as Problem) ?? {});
      })
      .catch(() => setProblem({}));
  }, [token]);

  async function open(event: FormEvent) {
    event.preventDefault();
    if (!invitation) return;
    setBusy(true);
    setProblem(null);
    const mine = invitation.has_account
      ? {}
      : { full_name: name, password, terms: agreedTerms(locale) };
    const { response, error } = await api
      .POST("/instructor-invitations/accept", { body: { token, ...mine } })
      .catch(() => ({ response: null, error: {} }));
    if (response?.ok) {
      // The API ended the sessions of a changed account; this removes its cookies.
      if (invitation.has_account) await api.POST("/auth/logout").catch(() => null);
      setDone(true);
    } else setProblem((error as Problem) ?? {});
    setBusy(false);
  }

  if (done) {
    return (
      <div className="flex flex-col gap-4">
        <Alert tone="success">
          <p className="font-bold">{x.openDoneTitle}</p>
          <p>{x.openDoneBody}</p>
        </Alert>
        {/* A plain link: a full load forgets the pages of an old session. */}
        <a
          href={`/${locale}/login?as=instructor&next=/${locale}/teaching/profile`}
          className={buttonClass("primary")}
        >
          {x.openDoneNext}
        </a>
      </div>
    );
  }
  // Used, replaced by a newer email, taken back, or too old.
  if (problem?.code === "not_found" || (problem?.code === "validation_error" && !invitation)) {
    return (
      <div className="flex flex-col gap-4">
        <Alert tone="error">
          <p className="font-bold">{x.openGoneTitle}</p>
          <p>{x.openGoneBody}</p>
        </Alert>
        <Link href={`/${locale}/login?as=instructor`} className={buttonClass("secondary")}>
          {t.auth.goToLogin}
        </Link>
      </div>
    );
  }
  if (!invitation) {
    return problem ? (
      <Alert tone="error">{errorMessage(t, problem)}</Alert>
    ) : (
      <div className="bg-surface-2 h-48 animate-pulse rounded-2xl" />
    );
  }
  return (
    <form method="post" onSubmit={open} className="flex flex-col gap-4">
      <p>{invitation.has_account ? x.openHasAccount : x.openNew}</p>
      <p className="text-sm">
        <span className="text-ink-muted">{t.auth.email}</span>
        <br />
        <bdi dir="ltr" className="font-semibold break-all">
          {invitation.email}
        </bdi>
      </p>
      {!invitation.has_account && (
        <>
          <Field
            label={t.auth.fullName}
            autoComplete="name"
            required
            minLength={2}
            maxLength={120}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          {/* For password managers: they save the password under this address. */}
          <input type="hidden" autoComplete="username" value={invitation.email} readOnly />
          <Field
            label={t.auth.password}
            type="password"
            reveal={{ show: t.auth.show, hide: t.auth.hide }}
            autoComplete="new-password"
            dir="ltr"
            hint={t.auth.passwordHint}
            required
            minLength={PASSWORD_MIN_LENGTH}
            maxLength={PASSWORD_MAX_LENGTH}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <label className="flex items-start gap-3 text-sm">
            <input type="checkbox" required className="accent-accent mt-0.5 size-4" />
            <span>
              <AccountAgreement locale={locale} t={t} />
            </span>
          </label>
        </>
      )}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Button type="submit" disabled={busy}>
        {invitation.has_account ? x.openConfirm : x.openSubmit}
      </Button>
    </form>
  );
}
