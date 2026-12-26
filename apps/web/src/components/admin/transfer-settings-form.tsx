"use client";
/**
 * Where students send InstaPay transfers, and how long a place waits for the
 * money (#484). It counts at once, also for orders that wait to be paid now.
 */
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { TransferSettings } from "@/lib/admin";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { interpolate } from "@/lib/format";

export function TransferSettingsForm({
  initial,
  t,
}: {
  /** What counts now; a null address: nobody set one yet. */
  initial: TransferSettings;
  t: Pick<Dictionary, "adminTransfers" | "errors">;
}) {
  const s = t.adminTransfers;
  const { busy, problem, run } = useAction();
  // The address that counts now, apart from what is being typed.
  const [current, setCurrent] = useState(initial.address);
  const [address, setAddress] = useState(initial.address ?? "");
  const [holder, setHolder] = useState(initial.holder ?? "");
  // Kept as typed, so a field can be empty while somebody changes it.
  const [hold, setHold] = useState(String(initial.hold_hours));
  const [reminder, setReminder] = useState(String(initial.reminder_hours));
  const [done, setDone] = useState<string | null>(null);
  // The API's rule: a reminder in the first half would follow the first email at once.
  const early = 2 * Number(reminder) > Number(hold);
  const refused = problem?.code === "validation_error";

  async function save(event: FormEvent) {
    event.preventDefault();
    setDone(null);
    if (early) return;
    const body = {
      address: address.trim(),
      holder: holder.trim(),
      hold_hours: Number(hold),
      reminder_hours: Number(reminder),
    };
    const answer = await run(() => api.PUT("/admin/transfer-settings", { body }));
    if (!answer?.data?.address) return;
    setCurrent(answer.data.address);
    setAddress(answer.data.address);
    setHolder(answer.data.holder ?? "");
    setDone(interpolate(s.saved, { address: answer.data.address }));
  }

  return (
    <form
      onSubmit={save}
      className="border-stroke bg-surface mt-8 flex flex-col gap-6 rounded-3xl border-2 p-6"
    >
      <div>
        <h2 className="font-display text-2xl font-extrabold">{s.title}</h2>
        <p className="text-ink-muted mt-1 text-sm">{s.body}</p>
      </div>
      {!current && (
        <p className="border-sun rounded-xl border-2 p-4 text-sm">
          {initial.open ? s.noneExample : s.none}
        </p>
      )}
      <Field
        label={s.address}
        hint={s.addressHint}
        dir="ltr"
        required
        maxLength={100}
        pattern="\s*[A-Za-z0-9][A-Za-z0-9._\-]*@[A-Za-z0-9]{2,30}\s*"
        title={s.addressShape}
        autoCapitalize="none"
        spellCheck={false}
        placeholder="name@instapay"
        value={address}
        onChange={(e) => setAddress(e.target.value)}
      />
      <Field
        label={s.holder}
        hint={s.holderHint}
        dir="auto"
        required
        minLength={2}
        maxLength={120}
        value={holder}
        onChange={(e) => setHolder(e.target.value)}
      />
      <div className="grid gap-6 sm:grid-cols-2">
        <Field
          label={s.hold}
          hint={s.holdHint}
          type="number"
          dir="ltr"
          required
          min={2}
          max={168}
          value={hold}
          onChange={(e) => setHold(e.target.value)}
        />
        <Field
          label={s.reminder}
          hint={s.reminderHint}
          type="number"
          dir="ltr"
          required
          min={0}
          max={84}
          value={reminder}
          error={early ? s.reminderEarly : undefined}
          onChange={(e) => setReminder(e.target.value)}
        />
      </div>

      {problem && <Alert tone="error">{refused ? s.refused : errorMessage(t, problem)}</Alert>}
      {done && <Alert tone="success">{done}</Alert>}
      <div>
        <Button type="submit" disabled={busy}>
          {s.save}
        </Button>
      </div>
    </form>
  );
}
