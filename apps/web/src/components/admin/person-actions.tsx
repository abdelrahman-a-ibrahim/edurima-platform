"use client";
/**
 * What an admin can do to an account (#422): suspend or restore it, sign it out,
 * give or take the instructor role. Each one says what happens and asks again.
 */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { Person } from "@/lib/admin";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

type Action = "suspend" | "restore" | "signOut" | "makeInstructor" | "makeStudent";

export function PersonActions({
  person,
  t,
}: {
  person: Pick<Person, "id" | "role" | "state" | "username">;
  t: Pick<Dictionary, "adminPeople" | "errors">;
}) {
  const a = t.adminPeople;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [asking, setAsking] = useState<Action | null>(null);
  const [reason, setReason] = useState("");
  const params = { path: { user_id: person.id } };

  // One call per action; the page then reloads with the account's new state.
  const calls: Record<Action, () => Promise<{ response: Response; error?: unknown }>> = {
    suspend: () => api.POST("/admin/people/{user_id}/suspend", { params, body: { reason } }),
    restore: () => api.POST("/admin/people/{user_id}/restore", { params }),
    signOut: () => api.POST("/admin/people/{user_id}/sign-out", { params }),
    makeInstructor: () =>
      api.PUT("/admin/people/{user_id}/role", { params, body: { role: "instructor" } }),
    makeStudent: () =>
      api.PUT("/admin/people/{user_id}/role", { params, body: { role: "student" } }),
  };

  async function act(action: Action) {
    if (!(await run(calls[action]))) return;
    setAsking(null);
    setReason("");
    router.refresh();
  }

  if (person.role === "admin") return <p className="text-ink-muted text-sm">{a.adminNote}</p>;

  const suspended = person.state === "suspended";
  const actions: Action[] = suspended
    ? ["restore"]
    : [
        "signOut",
        // A child's or school's account can't teach.
        ...(person.role === "instructor"
          ? (["makeStudent"] as const)
          : person.username
            ? []
            : (["makeInstructor"] as const)),
        "suspend",
      ];
  const body: Partial<Record<Action, string>> = {
    suspend: a.suspendBody,
    signOut: a.signOutBody,
    makeInstructor: a.makeInstructorBody,
    makeStudent: a.makeStudentBody,
  };
  const yes: Partial<Record<Action, string>> = {
    suspend: a.suspendYes,
    signOut: a.signOutYes,
    makeInstructor: a.makeInstructorYes,
    makeStudent: a.makeStudentYes,
  };

  function confirm(event: FormEvent) {
    event.preventDefault();
    if (asking) void act(asking);
  }

  return (
    <div className="flex flex-col gap-4">
      {!asking && (
        <div className="flex flex-wrap gap-2">
          {actions.map((action) => (
            <Button
              key={action}
              type="button"
              variant="secondary"
              disabled={busy}
              // Restoring takes nothing away, so it needs no second step.
              onClick={() => (action === "restore" ? void act(action) : setAsking(action))}
            >
              {a[action]}
            </Button>
          ))}
        </div>
      )}
      {asking && (
        <form
          onSubmit={confirm}
          className="border-ink bg-sun/15 flex flex-col gap-3 rounded-2xl border-2 p-4"
        >
          <h3 className="font-semibold">{a[asking]}</h3>
          <p className="text-sm">{body[asking]}</p>
          {asking === "suspend" && (
            <Field
              label={a.reason}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              minLength={3}
              maxLength={300}
              required
            />
          )}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={busy}>
              {yes[asking]}
            </Button>
            <Button type="button" variant="ghost" disabled={busy} onClick={() => setAsking(null)}>
              {a.cancel}
            </Button>
          </div>
        </form>
      )}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
