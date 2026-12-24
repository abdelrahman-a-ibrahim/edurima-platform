"use client";
/** Put people who already belong to the organisation in this class (#382). */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { formatNumber, interpolate } from "@/lib/format";

import { type OrganisationText, peopleProblem, type Person } from "./types";

export function AddMembers({
  classId,
  people,
  locale,
  t,
}: {
  classId: string;
  people: Person[];
  locale: string;
  t: OrganisationText;
}) {
  const o = t.organisation;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [chosen, setChosen] = useState<string[]>([]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const answer = await run<unknown>(() =>
      api.POST("/classes/{class_id}/members", {
        params: { path: { class_id: classId } },
        body: { member_ids: chosen },
      }),
    );
    if (!answer) return;
    setChosen([]);
    router.refresh();
  }

  return (
    <form
      onSubmit={submit}
      className="border-stroke bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5"
    >
      <div>
        <h3 className="font-display text-lg font-bold">{o.addExisting}</h3>
        <p className="text-ink-muted mt-1 text-sm">{o.addExistingBody}</p>
      </div>
      <div className="flex max-h-64 flex-col gap-2 overflow-auto">
        {people.map((p) => (
          <label key={p.member_id} className="flex items-center gap-2.5 text-sm">
            <input
              type="checkbox"
              className="accent-accent size-4 shrink-0"
              checked={chosen.includes(p.member_id)}
              onChange={(e) =>
                setChosen((old) =>
                  e.target.checked ? [...old, p.member_id] : old.filter((id) => id !== p.member_id),
                )
              }
            />
            <span>
              <bdi>{p.full_name}</bdi> · {o.roles[p.role]}
            </span>
          </label>
        ))}
      </div>
      {problem && <Alert tone="error">{peopleProblem(t, problem)}</Alert>}
      <Button type="submit" disabled={busy || chosen.length === 0} className="self-start">
        {interpolate(o.addChosen, { n: formatNumber(chosen.length, locale) })}
      </Button>
    </form>
  );
}
