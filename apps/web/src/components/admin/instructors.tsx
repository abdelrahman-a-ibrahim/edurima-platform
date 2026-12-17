"use client";
/**
 * Instructors of a cohort (#255): who teaches it, add by email, remove.
 * Instructors reach only the cohorts listed here (join as moderator, start and
 * end lectures); admins reach every cohort. Every change is in the audit log.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import type { Problem } from "@/lib/api/errors";

import { adminProblem } from "./problem";

type Instructor = { user_id: string; email: string; full_name: string };

export function Instructors({
  cohortId,
  instructors,
  t,
}: {
  cohortId: string;
  instructors: Instructor[];
  t: Pick<Dictionary, "adminCohorts" | "errors">;
}) {
  const router = useRouter();
  const a = t.adminCohorts;
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  // Run one change, then reload the page data (or show why it was refused).
  async function run(call: () => Promise<{ response: Response; error?: unknown }>) {
    setBusy(true);
    setProblem(null);
    const { response, error } = await withRefresh(call);
    setBusy(false);
    if (response.ok) {
      setEmail("");
      router.refresh();
    } else {
      setProblem((error as Problem) ?? {});
    }
  }

  function add(e: React.FormEvent) {
    e.preventDefault();
    void run(() =>
      api.POST("/admin/cohorts/{cohort_id}/instructors", {
        params: { path: { cohort_id: cohortId } },
        body: { email: email.trim() },
      }),
    );
  }

  function remove(userId: string) {
    void run(() =>
      api.DELETE("/admin/cohorts/{cohort_id}/instructors/{user_id}", {
        params: { path: { cohort_id: cohortId, user_id: userId } },
      }),
    );
  }

  return (
    <div className="border-stroke bg-surface flex flex-col gap-5 rounded-2xl border-2 p-5">
      <p className="text-ink-muted text-sm">{a.instructorsHint}</p>

      {/* Current instructors, each with a remove button. */}
      {instructors.length === 0 ? (
        <p className="font-semibold">{a.noInstructors}</p>
      ) : (
        <ul className="divide-stroke flex flex-col divide-y">
          {instructors.map((i) => (
            <li key={i.user_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div>
                <p className="font-semibold">{i.full_name}</p>
                <p className="text-ink-muted text-sm" dir="ltr">
                  {i.email}
                </p>
              </div>
              <Button
                type="button"
                variant="secondary"
                disabled={busy}
                onClick={() => remove(i.user_id)}
              >
                {a.removeInstructor}
              </Button>
            </li>
          ))}
        </ul>
      )}

      {/* Add by the email of an instructor account. */}
      <form onSubmit={add} className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="flex-1">
          <Field
            label={a.instructorEmail}
            type="email"
            dir="ltr"
            autoComplete="off"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <Button type="submit" disabled={busy || !email.trim()}>
          {a.addInstructor}
        </Button>
      </form>
      {problem && <Alert tone="error">{adminProblem(t, problem)}</Alert>}
    </div>
  );
}
