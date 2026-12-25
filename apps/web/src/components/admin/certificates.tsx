"use client";
/**
 * Certificates of a group or a recorded course (#425): what each student did,
 * who has a certificate, issuing to the chosen ones, and withdrawing one.
 */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatDay, formatNumber, interpolate } from "@/lib/format";

type Student = components["schemas"]["CandidateOut"];

export function Certificates({
  item,
  students,
  locale,
  t,
}: {
  item: { cohort_id: string } | { course_id: string };
  students: Student[];
  locale: Locale;
  t: Pick<Dictionary, "adminCertificates" | "errors">;
}) {
  const a = t.adminCertificates;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set());
  // "issue", or the id of the certificate to withdraw.
  const [asking, setAsking] = useState<string | null>(null);

  const waiting = students.filter((s) => s.member && !s.certificate).map((s) => s.user_id);
  // Who got one meanwhile (another admin) is no longer part of the choice.
  const picked = waiting.filter((id) => chosen.has(id));
  const n = (value: number) => formatNumber(value, locale);
  const count = { n: n(picked.length) };

  function toggle(id: string) {
    const next = new Set(chosen);
    if (!next.delete(id)) next.add(id);
    setChosen(next);
    setAsking(null);
  }

  /** Make the call, then show the page with its result. */
  async function act(call: Parameters<typeof run>[0]) {
    if (!(await run(call))) return;
    setAsking(null);
    setChosen(new Set());
    router.refresh();
  }

  if (students.length === 0) return <p className="text-ink-muted">{a.none}</p>;

  // A column only when there is something to count.
  const columns = (
    [
      ["lectures", (s: Student) => [s.attended, s.held]],
      ["lessons", (s: Student) => [s.lessons_done, s.lessons]],
      ["exercises", (s: Student) => [s.exercises_solved, s.exercises]],
    ] as const
  ).filter(([, value]) => students.some((s) => value(s)[1]! > 0));

  return (
    <div className="flex flex-col gap-4">
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-stroke border-b-2">
              <th className="px-3 py-2 text-start">
                <input
                  type="checkbox"
                  aria-label={a.selectAll}
                  title={a.selectAll}
                  disabled={waiting.length === 0}
                  checked={waiting.length > 0 && picked.length === waiting.length}
                  onChange={(e) => {
                    setChosen(new Set(e.target.checked ? waiting : []));
                    setAsking(null);
                  }}
                  className="accent-accent size-5"
                />
              </th>
              {[a.student, ...columns.map(([key]) => a[key]), a.certificate].map((label) => (
                <th key={label} scope="col" className="px-3 py-2 text-start font-semibold">
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {students.map((s) => (
              <tr key={s.user_id} className="border-stroke border-b align-top">
                <td className="px-3 py-3">
                  {s.member && !s.certificate && (
                    <input
                      type="checkbox"
                      aria-label={interpolate(a.select, { name: s.name })}
                      checked={chosen.has(s.user_id)}
                      onChange={() => toggle(s.user_id)}
                      className="accent-accent size-5"
                    />
                  )}
                </td>
                <td className="px-3 py-3">
                  <Link
                    href={`/${locale}/admin/people/${s.user_id}`}
                    className="text-accent font-semibold"
                  >
                    <bdi>{s.name}</bdi>
                  </Link>
                  <span className="text-ink-muted block text-xs">
                    <bdi>{s.login}</bdi>
                  </span>
                  {!s.member && <span className="text-ink-muted text-xs">{a.left}</span>}
                </td>
                {columns.map(([key, value]) => (
                  <td key={key} className="px-3 py-3 whitespace-nowrap">
                    {interpolate(a.outOf, { n: n(value(s)[0]), total: n(value(s)[1]) })}
                  </td>
                ))}
                <td className="px-3 py-3">
                  {s.certificate && (
                    <div className="flex flex-col items-start gap-1">
                      <Link
                        href={`/${locale}/certificates/${s.certificate.id}`}
                        className="text-accent font-semibold whitespace-nowrap"
                      >
                        <bdi>{s.certificate.code}</bdi>
                      </Link>
                      {/* The name on it can differ from the account's name today. */}
                      <span className="text-ink-muted text-xs">
                        {s.certificate.name !== s.name && (
                          <>
                            <bdi>{s.certificate.name}</bdi> ·{" "}
                          </>
                        )}
                        {formatDay(s.certificate.issued_at, locale)}
                      </span>
                      {asking === s.certificate.id ? (
                        <div className="flex max-w-64 flex-col gap-2">
                          <span className="font-semibold">{a.withdrawConfirm}</span>
                          <span className="flex gap-2">
                            <Button
                              type="button"
                              variant="pill"
                              className="text-danger"
                              disabled={busy}
                              onClick={() =>
                                act(() =>
                                  api.POST("/admin/certificates/{certificate_id}/withdraw", {
                                    params: { path: { certificate_id: s.certificate!.id } },
                                  }),
                                )
                              }
                            >
                              {a.withdrawYes}
                            </Button>
                            <Button type="button" variant="ghost" onClick={() => setAsking(null)}>
                              {a.cancel}
                            </Button>
                          </span>
                        </div>
                      ) : (
                        <button
                          type="button"
                          className="text-danger text-xs font-semibold"
                          onClick={() => setAsking(s.certificate!.id)}
                        >
                          {a.withdraw}
                        </button>
                      )}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Issue to the chosen students, after a second look at the names. */}
      {waiting.length > 0 &&
        (asking === "issue" ? (
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-semibold">{interpolate(a.issueConfirm, count)}</span>
            <Button
              type="button"
              disabled={busy}
              onClick={() =>
                act(() => api.POST("/admin/certificates", { body: { ...item, user_ids: picked } }))
              }
            >
              {a.issueYes}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setAsking(null)}>
              {a.cancel}
            </Button>
          </div>
        ) : (
          <Button
            type="button"
            className="self-start"
            disabled={picked.length === 0}
            onClick={() => setAsking("issue")}
          >
            {interpolate(a.issue, count)}
          </Button>
        ))}
    </div>
  );
}
