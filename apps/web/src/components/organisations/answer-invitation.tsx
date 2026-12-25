"use client";
/**
 * One invitation and its answer (#382). At a school it can be for the caller or
 * for one of their children, so the page asks who the student is.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button, ButtonLink } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { interpolate } from "@/lib/format";

const ME = "me";

export function AnswerInvitation({
  invitation: i,
  childAccounts,
  locale,
  today,
  t,
}: {
  invitation: components["schemas"]["MyInvitationOut"];
  childAccounts: { id: string; full_name: string }[];
  locale: string;
  today: string;
  t: Pick<Dictionary, "join" | "organisation" | "errors">;
}) {
  const j = t.join;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [who, setWho] = useState("");
  const [birthDate, setBirthDate] = useState("");
  const [joined, setJoined] = useState(false);
  const params = { path: { invitation_id: i.id } };
  const needsDate = who === ME && i.ask_birth_date;
  const ready = !i.ask_student || (who !== "" && (!needsDate || birthDate !== ""));

  async function accept(e: React.FormEvent) {
    e.preventDefault();
    const answer = await run<unknown>(() =>
      api.POST("/me/invitations/{invitation_id}/accept", {
        params,
        body: {
          student_id: who && who !== ME ? who : null,
          birth_date: needsDate ? birthDate : null,
        },
      }),
    );
    if (answer) setJoined(true);
  }

  async function decline() {
    if (!window.confirm(j.declineConfirm)) return;
    const answer = await run<unknown>(() =>
      api.DELETE("/me/invitations/{invitation_id}", { params }),
    );
    if (answer) router.refresh();
  }

  // The reasons here are about joining, not about buying a course.
  const reasons = j.problems as Record<string, string>;
  return (
    <li className="border-ink bg-surface flex flex-col gap-4 rounded-3xl border-2 p-6">
      <div>
        <h2 className="font-display text-xl font-bold">
          <bdi>{i.organisation_name}</bdi>
        </h2>
        <p className="text-ink-muted mt-1 text-sm">
          {t.organisation.roles[i.role]}
          {i.class_name && (
            <>
              {" · "}
              <bdi>{i.class_name}</bdi>
            </>
          )}
          {" · "}
          <bdi>{i.full_name}</bdi>
        </p>
      </div>
      {joined ? (
        <>
          <Alert tone="success">{interpolate(j.joined, { name: i.organisation_name })}</Alert>
          <ButtonLink
            href={`/${locale}/${i.role === "student" ? (who === ME || !who ? "dashboard" : "family") : "organisations"}`}
            className="self-start"
          >
            {j.next}
          </ButtonLink>
        </>
      ) : (
        <form onSubmit={accept} className="flex flex-col gap-4">
          {i.ask_student && (
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-2 text-sm font-semibold">{j.who}</legend>
              {[...childAccounts, { id: ME, full_name: j.me }].map((s) => (
                <label key={s.id} className="flex items-center gap-2.5 text-sm">
                  <input
                    type="radio"
                    name={`who-${i.id}`}
                    className="accent-accent size-4"
                    checked={who === s.id}
                    onChange={() => setWho(s.id)}
                  />
                  <bdi>{s.full_name}</bdi>
                </label>
              ))}
              <p className="text-ink-muted text-sm">
                {j.childHint}{" "}
                <a href={`/${locale}/family`} className="text-accent underline">
                  {j.childLink}
                </a>
              </p>
            </fieldset>
          )}
          {needsDate && (
            <Field
              label={j.birthDate}
              type="date"
              required
              max={today}
              value={birthDate}
              onChange={(e) => setBirthDate(e.target.value)}
            />
          )}
          {/* Before they say yes: who will see what (#384). */}
          {i.role === "student" && (
            <p className="text-ink-muted text-sm">
              {interpolate(j.sees, { name: i.organisation_name })}
            </p>
          )}
          {problem && (
            <Alert tone="error">{reasons[problem.reason ?? ""] ?? errorMessage(t, problem)}</Alert>
          )}
          <div className="flex flex-wrap gap-3">
            <Button type="submit" disabled={busy || !ready}>
              {j.accept}
            </Button>
            <Button type="button" variant="ghost" disabled={busy} onClick={decline}>
              {j.decline}
            </Button>
          </div>
        </form>
      )}
    </li>
  );
}
