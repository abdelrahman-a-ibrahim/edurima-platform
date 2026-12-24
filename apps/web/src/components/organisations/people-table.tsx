"use client";
/** People of an organisation or a class, with what the viewer may do about each (#382). */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { api } from "@/lib/api/client";
import { interpolate } from "@/lib/format";

import { CredentialsTable } from "./credentials-table";
import { type Credentials, type OrganisationText, peopleProblem, type Person } from "./types";

export function PeopleTable({
  people,
  organisationId,
  classId,
  manager,
  t,
}: {
  people: Person[];
  organisationId: string;
  /** The class whose page this is; "remove" then takes people out of it. */
  classId?: string;
  manager: boolean;
  t: OrganisationText;
}) {
  const o = t.organisation;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [made, setMade] = useState<Credentials | null>(null);

  async function reset(p: Person) {
    if (!window.confirm(interpolate(o.resetConfirm, { name: p.full_name }))) return;
    const answer = await run(() =>
      api.POST("/organisations/{organisation_id}/members/{member_id}/password", {
        params: { path: { organisation_id: organisationId, member_id: p.member_id } },
      }),
    );
    if (answer?.data) setMade(answer.data);
  }

  async function leaveClass(p: Person) {
    const answer = await run<unknown>(() =>
      api.DELETE("/classes/{class_id}/members/{member_id}", {
        params: { path: { class_id: classId!, member_id: p.member_id } },
      }),
    );
    if (answer) router.refresh();
  }

  /** Out of the organisation; an account the school made is erased, so the question says so. */
  async function remove(p: Person) {
    const question = p.school_account ? o.eraseConfirm : o.removeConfirm;
    if (!window.confirm(interpolate(question, { name: p.full_name }))) return;
    const answer = await run<unknown>(() =>
      api.DELETE("/organisations/{organisation_id}/members/{member_id}", {
        params: { path: { organisation_id: organisationId, member_id: p.member_id } },
      }),
    );
    if (answer) router.refresh();
  }

  const action = "text-sm font-semibold underline disabled:opacity-50";
  return (
    <div className="flex flex-col gap-4">
      {problem && <Alert tone="error">{peopleProblem(t, problem)}</Alert>}
      {made && <CredentialsTable rows={[made]} t={o} />}
      {/* relative: the hidden heading is absolute, and would widen the page on a phone. */}
      <div className="border-stroke bg-surface relative overflow-x-auto rounded-2xl border-2">
        <table className="w-full min-w-[34rem] text-sm">
          <thead className="bg-surface-2">
            <tr>
              {[o.name, o.login, o.role, ""].map((h, i) => (
                <th key={i} className="px-4 py-3 text-start font-semibold">
                  {h || <span className="sr-only">{o.actions}</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {people.map((p) => (
              <tr key={p.member_id} className="border-stroke border-t">
                <td className="px-4 py-3 font-semibold">
                  <bdi>{p.full_name}</bdi>
                </td>
                <td className="px-4 py-3">
                  <bdi dir="ltr">{p.email || p.username}</bdi>
                </td>
                <td className="px-4 py-3">{o.roles[p.role]}</td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap justify-end gap-x-4 gap-y-1">
                    {p.school_account && (
                      <button
                        type="button"
                        className={action}
                        disabled={busy}
                        aria-label={`${o.reset}: ${p.full_name}`}
                        onClick={() => reset(p)}
                      >
                        {o.reset}
                      </button>
                    )}
                    {manager && classId && (
                      <button
                        type="button"
                        className={action}
                        disabled={busy}
                        aria-label={`${o.leaveClass}: ${p.full_name}`}
                        onClick={() => leaveClass(p)}
                      >
                        {o.leaveClass}
                      </button>
                    )}
                    {manager && !classId && (
                      <button
                        type="button"
                        className={`${action} text-danger`}
                        disabled={busy}
                        aria-label={`${o.remove}: ${p.full_name}`}
                        onClick={() => remove(p)}
                      >
                        {p.school_account ? o.erase : o.remove}
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
