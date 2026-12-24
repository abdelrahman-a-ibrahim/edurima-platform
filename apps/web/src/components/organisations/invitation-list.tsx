"use client";
/** Invitations nobody answered yet (#382); taking one back frees its seat. */
import { useRouter } from "next/navigation";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { api } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { formatDate, interpolate } from "@/lib/format";

import { type OrganisationText, peopleProblem } from "./types";

export function InvitationList({
  invitations,
  organisationId,
  locale,
  t,
}: {
  invitations: components["schemas"]["InvitationOut"][];
  organisationId: string;
  locale: string;
  t: OrganisationText;
}) {
  const o = t.organisation;
  const router = useRouter();
  const { busy, problem, run } = useAction();

  async function cancel(id: string) {
    const answer = await run<unknown>(() =>
      api.DELETE("/organisations/{organisation_id}/invitations/{invitation_id}", {
        params: { path: { organisation_id: organisationId, invitation_id: id } },
      }),
    );
    if (answer) router.refresh();
  }

  return (
    <div className="flex flex-col gap-3">
      {problem && <Alert tone="error">{peopleProblem(t, problem)}</Alert>}
      <ul className="border-stroke bg-surface divide-stroke divide-y rounded-2xl border-2">
        {invitations.map((i) => (
          <li key={i.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
            <div className="min-w-0 text-sm">
              <p className="font-semibold">
                <bdi>{i.full_name}</bdi> · {o.roles[i.role]}
              </p>
              <p className="text-ink-muted break-words">
                <bdi dir="ltr">{i.email}</bdi> ·{" "}
                {interpolate(o.expires, {
                  date: formatDate(i.expires_at, locale, "Africa/Cairo"),
                })}
              </p>
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={() => cancel(i.id)}
              aria-label={`${o.cancelInvitation}: ${i.full_name}`}
              className="text-sm font-semibold underline disabled:opacity-50"
            >
              {o.cancelInvitation}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
