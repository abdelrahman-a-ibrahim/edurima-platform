"use client";
/** Login names and passwords, shown once: save them as a file or print them (#382). */
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { saveBlob } from "@/lib/save-blob";
import { toCsv } from "@/lib/people-list";

import type { Credentials } from "./types";

export function CredentialsTable({
  rows,
  t,
}: {
  rows: Credentials[];
  t: Dictionary["organisation"];
}) {
  const heads = [t.name, t.username, t.password];
  return (
    <div className="border-ink bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5">
      <p className="text-sm font-semibold" role="status">
        {t.passwordsOnce}
      </p>
      <div className="max-h-96 overflow-auto">
        <table className="w-full min-w-[26rem] text-sm">
          <thead>
            <tr>
              {heads.map((h) => (
                <th key={h} className="px-2 py-2 text-start font-semibold">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.member_id} className="border-stroke border-t">
                <td className="px-2 py-2">
                  <bdi>{r.full_name}</bdi>
                </td>
                <td className="px-2 py-2 font-mono">
                  <bdi dir="ltr">{r.username}</bdi>
                </td>
                <td className="px-2 py-2 font-mono">
                  <bdi dir="ltr">{r.password}</bdi>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Button
        type="button"
        variant="secondary"
        className="self-start"
        onClick={() =>
          saveBlob(
            new Blob([toCsv([heads, ...rows.map((r) => [r.full_name, r.username, r.password])])], {
              type: "text/csv;charset=utf-8",
            }),
            "edurima-accounts.csv",
          )
        }
      >
        {t.savePasswords}
      </Button>
    </div>
  );
}
