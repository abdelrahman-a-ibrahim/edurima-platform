"use client";
/** What each thing is worth, and the switch for points and the board (#377). */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";

type Values = components["schemas"]["PointValues"];

export function PointSettings({
  initial,
  t,
}: {
  initial: Values;
  t: Pick<Dictionary, "adminPoints" | "errors">;
}) {
  const a = t.adminPoints;
  const { busy, problem, run } = useAction();
  const [v, setV] = useState(initial);
  const [saved, setSaved] = useState(false);

  function change(next: Partial<Values>) {
    setV((old) => ({ ...old, ...next }));
    setSaved(false);
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (await run(() => api.PUT("/admin/points/settings", { body: v }))) setSaved(true);
  }

  return (
    <form onSubmit={save} className="mt-6 flex max-w-3xl flex-col gap-4">
      <label className="flex items-start gap-3 text-sm">
        <input
          type="checkbox"
          className="accent-accent mt-0.5 size-4"
          checked={v.enabled}
          onChange={(e) => change({ enabled: e.target.checked })}
        />
        <span>
          <span className="font-semibold">{a.enabled}</span>
          <span className="text-ink-muted block">{a.enabledHint}</span>
        </span>
      </label>
      <div className="grid gap-4 sm:grid-cols-3">
        {(["lecture", "exercise", "lesson"] as const).map((key) => (
          <Field
            key={key}
            label={a[key]}
            hint={a[`${key}Hint`]}
            type="number"
            min={0}
            max={100}
            step={1}
            required
            value={v[key]}
            onChange={(e) => change({ [key]: Math.trunc(Number(e.target.value)) || 0 })}
          />
        ))}
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {saved && <Alert tone="success">{a.saved}</Alert>}
      <Button type="submit" disabled={busy} className="self-start">
        {a.save}
      </Button>
    </form>
  );
}
