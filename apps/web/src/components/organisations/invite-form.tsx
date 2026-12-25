"use client";
/** Invite people by email (#382): managers and teachers, or a class's students. */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Select } from "@/components/admin/select";
import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { formatNumber, interpolate } from "@/lib/format";
import { readInvitees } from "@/lib/people-list";

import { ListInput } from "./list-input";
import { type OrganisationText, peopleProblem } from "./types";

type Role = "manager" | "teacher" | "student";
/** The most people the API takes in one request. */
const BATCH = 100;
/** From this many on, we say that some emails arrive later. */
const MANY = 50;

export function InviteForm({
  organisationId,
  classId,
  roles,
  school,
  locale,
  t,
}: {
  organisationId: string;
  classId?: string;
  roles: Role[];
  /** A school's students may be invited through their guardians. */
  school: boolean;
  locale: string;
  t: OrganisationText;
}) {
  const o = t.organisation;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [role, setRole] = useState(roles[0]!);
  const [text, setText] = useState("");
  const [sent, setSent] = useState(0);
  const { rows, wrong } = readInvitees(text);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setSent(0);
    let done = 0;
    while (done < rows.length) {
      const people = rows.slice(done, done + BATCH);
      const answer = await run<unknown>(() =>
        api.POST("/organisations/{organisation_id}/invitations", {
          params: { path: { organisation_id: organisationId } },
          body: { role, class_id: classId ?? null, people },
        }),
      );
      if (!answer) break;
      done += people.length;
    }
    // After an error only the people who weren't invited yet stay in the box.
    if (done)
      setText(
        rows
          .slice(done)
          .map((r) => `${r.full_name}, ${r.email}`)
          .join("\n"),
      );
    setSent(done);
    if (done) router.refresh();
  }

  return (
    <form
      onSubmit={submit}
      className="border-stroke bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5"
    >
      <h3 className="font-display text-lg font-bold">{o.inviteTitle}</h3>
      <Select label={o.role} value={role} onChange={(e) => setRole(e.target.value as Role)}>
        {roles.map((r) => (
          <option key={r} value={r}>
            {o.roles[r]}
          </option>
        ))}
      </Select>
      <ListInput
        label={o.inviteList}
        hint={role === "student" && school ? o.inviteHintGuardian : o.inviteHint}
        example={o.inviteExample}
        value={text}
        wrong={wrong}
        onChange={(value) => {
          setText(value);
          setSent(0);
        }}
        t={o}
      />
      {problem && <Alert tone="error">{peopleProblem(t, problem)}</Alert>}
      {sent > 0 && (
        <Alert tone="success">
          {interpolate(o.invited, { n: formatNumber(sent, locale) })}
          {/* Emails that can wait are spread over days (#414). */}
          {sent >= MANY && ` ${o.invitedMany}`}
        </Alert>
      )}
      <Button
        type="submit"
        disabled={busy || rows.length === 0 || wrong.length > 0}
        className="self-start"
      >
        {interpolate(o.inviteButton, { n: formatNumber(rows.length, locale) })}
      </Button>
    </form>
  );
}
