"use client";
/**
 * Where the account is signed in (#468): each browser with its last use, and a
 * way to sign it out. This device is marked and has no button: that is "log out".
 */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { interpolate } from "@/lib/format";
import type { SignInRow } from "@/lib/sign-ins";

export function SignIns({
  rows,
  t,
}: {
  /** The sessions as texts; null: they couldn't be read. */
  rows: SignInRow[] | null;
  t: Pick<Dictionary, "signIns" | "errors">;
}) {
  const s = t.signIns;
  const { busy, problem, run } = useAction();
  const [left, setLeft] = useState(rows ?? []);
  const [ended, setEnded] = useState<string | null>(null);
  const others = left.filter((row) => !row.current);

  async function end(row: SignInRow) {
    setEnded(null);
    const done = await run(async () => {
      const answer = await api.DELETE("/me/sign-ins/{sign_in_id}", {
        params: { path: { sign_in_id: row.id } },
      });
      // Gone already, for example logged out there a moment ago: what was asked for.
      return answer.response.status === 404 ? { response: new Response(null) } : answer;
    });
    if (!done) return;
    setLeft((all) => all.filter((x) => x.id !== row.id));
    setEnded(interpolate(s.ended, { name: row.title }));
  }

  async function endOthers() {
    setEnded(null);
    if (!(await run(() => api.DELETE("/me/sign-ins")))) return;
    setLeft((all) => all.filter((x) => x.current));
    setEnded(s.endedOthers);
  }

  return (
    <div
      id="sign-ins"
      className="border-stroke bg-surface flex scroll-mt-24 flex-col items-start gap-4 rounded-3xl border-2 p-6"
    >
      <h2 className="font-display text-2xl font-extrabold">{s.title}</h2>
      <p className="text-ink-muted text-sm">{s.body}</p>
      {rows === null && <p className="text-ink-muted text-sm">{s.unavailable}</p>}

      {left.length > 0 && (
        <ul className="divide-stroke w-full divide-y-2">
          {left.map((row) => (
            <li key={row.id} className="flex flex-wrap items-center justify-between gap-3 py-4">
              <div className="min-w-0">
                <p className="flex flex-wrap items-center gap-2 font-bold">
                  <bdi>{row.title}</bdi>
                  {row.current && (
                    <span className="bg-surface-2 rounded-full px-3 py-0.5 text-xs">{s.here}</span>
                  )}
                </p>
                {row.details.map((line) => (
                  <p key={line} className="text-ink-muted text-sm">
                    {line}
                  </p>
                ))}
              </div>
              {!row.current && (
                <Button
                  type="button"
                  variant="pill"
                  disabled={busy}
                  // Several buttons read the same: the name says which one.
                  aria-label={`${s.end}: ${row.title}`}
                  onClick={() => end(row)}
                >
                  {s.end}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {others.length > 1 && (
        <Button type="button" variant="secondary" disabled={busy} onClick={endOthers}>
          {s.endOthers}
        </Button>
      )}
      {others.length > 0 && <p className="text-ink-muted text-sm">{s.hint}</p>}
      {ended && <Alert tone="success">{ended}</Alert>}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
