"use client";
/** The agreements of one organisation (#381): write, change, activate, end. */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { AdminAgreement } from "@/lib/admin";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { cn } from "@/lib/cn";
import { formatDate, formatNumber, interpolate } from "@/lib/format";

import { AgreementForm, type CourseChoice } from "./agreement-form";

export function Agreements({
  organisationId,
  agreements,
  courses,
  locale,
  t,
}: {
  organisationId: string;
  agreements: AdminAgreement[];
  courses: CourseChoice[];
  locale: string;
  t: Pick<Dictionary, "adminOrganisations" | "errors">;
}) {
  const a = t.adminOrganisations;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  // The agreement whose form is open, "new" for the empty form.
  const [open, setOpen] = useState<string | null>(null);
  // The agreement the last button belonged to, to show its error there.
  const [last, setLast] = useState<string | null>(null);
  const titles = new Map(courses.map((c) => [c.id, c.title]));

  function done() {
    setOpen(null);
    router.refresh();
  }

  /** Activate or end, after asking: both change who can open the courses. */
  async function move(agreement: AdminAgreement, action: "activate" | "end") {
    const question = action === "activate" ? a.activateConfirm : a.endConfirm;
    if (!window.confirm(interpolate(question, { title: agreement.title }))) return;
    setLast(agreement.id);
    const params = { path: { agreement_id: agreement.id } };
    const answer = await run(() =>
      action === "activate"
        ? api.POST("/admin/agreements/{agreement_id}/activate", { params })
        : api.POST("/admin/agreements/{agreement_id}/end", { params }),
    );
    if (answer) router.refresh();
  }

  const form = (agreement?: AdminAgreement) => (
    <AgreementForm
      organisationId={organisationId}
      agreement={agreement}
      courses={courses}
      onDone={done}
      onCancel={() => setOpen(null)}
      t={t}
    />
  );

  return (
    <section className="mt-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="font-display text-2xl font-extrabold">{a.agreements}</h2>
          <p className="text-ink-muted mt-1 max-w-2xl text-sm">{a.agreementsBody}</p>
        </div>
        {open !== "new" && <Button onClick={() => setOpen("new")}>{a.newAgreement}</Button>}
      </div>
      {open === "new" && <div className="mt-5">{form()}</div>}
      {agreements.length === 0 && open !== "new" && (
        <p className="border-stroke text-ink-muted mt-5 rounded-2xl border-2 border-dashed p-8 text-center">
          {a.noAgreements}
        </p>
      )}
      <ul className="mt-5 flex flex-col gap-4">
        {agreements.map((g) => (
          <li key={g.id}>
            {open === g.id ? (
              form(g)
            ) : (
              <article className="border-stroke bg-surface rounded-2xl border-2 p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <h3 className="font-display text-lg font-bold">
                    <bdi>{g.title}</bdi>
                  </h3>
                  <span
                    className={cn(
                      "rounded-full border px-2.5 py-0.5 text-xs font-semibold",
                      g.state === "running"
                        ? "border-success/40 bg-success/10 text-success"
                        : "border-stroke bg-surface-2",
                    )}
                  >
                    {a.states[g.state]}
                  </span>
                </div>
                <p className="text-ink-muted mt-1 text-sm">
                  {/* A date without a time: read it as UTC, so it never moves a day. */}
                  {interpolate(a.dates, {
                    from: formatDate(g.starts_on, locale, "UTC"),
                    to: formatDate(g.ends_on, locale, "UTC"),
                  })}{" "}
                  · {interpolate(a.seatsCount, { n: formatNumber(g.seats, locale) })}
                </p>
                {g.course_ids.length > 0 && (
                  <ul className="mt-3 flex flex-wrap gap-2">
                    {g.course_ids.map((id) => (
                      <li key={id} className="bg-surface-2 rounded-full px-3 py-1 text-xs">
                        {titles.get(id) ?? id}
                      </li>
                    ))}
                  </ul>
                )}
                {g.notes && (
                  <p className="mt-3 text-sm break-words whitespace-pre-line" dir="auto">
                    {g.notes}
                  </p>
                )}
                {problem && last === g.id && (
                  <div className="mt-3">
                    <Alert tone="error">{errorMessage(t, problem)}</Alert>
                  </div>
                )}
                {/* An agreement that was ended early stays as it was. */}
                {g.state !== "ended" && (
                  <div className="mt-4 flex flex-wrap gap-3">
                    {g.state === "draft" && (
                      <Button disabled={busy} onClick={() => move(g, "activate")}>
                        {a.activate}
                      </Button>
                    )}
                    <Button variant="secondary" disabled={busy} onClick={() => setOpen(g.id)}>
                      {a.edit}
                    </Button>
                    {(g.state === "running" || g.state === "upcoming") && (
                      <Button variant="ghost" disabled={busy} onClick={() => move(g, "end")}>
                        {a.end}
                      </Button>
                    )}
                  </div>
                )}
              </article>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
