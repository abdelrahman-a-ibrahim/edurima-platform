"use client";
/**
 * New coupon form (#115): code, percent or fixed amount (with currency),
 * optional start/end dates (Cairo time), total and per-student limits, and
 * an optional target group. The server validates the same rules.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import type { Problem } from "@/lib/api/errors";
import { zonedToUtcIso } from "@/lib/format";

import { couponProblem } from "./coupon-problem";
import { Select } from "./select";

type CohortOption = { id: string; name: string };

/** Dates are picked as days in Cairo: starts at 00:00, ends at 23:59. */
const ZONE = "Africa/Cairo";

const EMPTY = {
  code: "",
  kind: "percent",
  value: "",
  currency: "EGP",
  starts: "",
  expires: "",
  maxUses: "",
  perUser: "1",
  cohort: "",
};

export function CouponForm({
  cohorts,
  t,
}: {
  cohorts: CohortOption[];
  t: Pick<Dictionary, "adminCoupons" | "errors">;
}) {
  const c = t.adminCoupons;
  const router = useRouter();
  const [v, setV] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [created, setCreated] = useState(false);
  const set =
    (key: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setV((old) => ({ ...old, [key]: e.target.value }));
  const fixed = v.kind === "fixed";
  const missing = v.code.trim().length < 3 || !v.value;

  // Build the API body: fixed amounts go in minor units; dates as UTC.
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (missing) return;
    setBusy(true);
    setProblem(null);
    setCreated(false);
    const amount = Number(v.value);
    const { response, error } = await withRefresh(() =>
      api.POST("/admin/coupons", {
        body: {
          code: v.code.trim(),
          kind: v.kind as "percent" | "fixed",
          value: fixed ? Math.round(amount * 100) : Math.round(amount),
          currency: fixed ? (v.currency as "EGP" | "USD") : null,
          starts_at: v.starts ? zonedToUtcIso(v.starts, "00:00", ZONE) : null,
          expires_at: v.expires ? zonedToUtcIso(v.expires, "23:59", ZONE) : null,
          max_uses: v.maxUses ? Number(v.maxUses) : null,
          per_user_limit: Number(v.perUser) || 1,
          applies_to_item_id: v.cohort || null,
          is_active: true,
        },
      }),
    );
    setBusy(false);
    if (response.ok) {
      setV(EMPTY);
      setCreated(true);
      router.refresh();
    } else {
      setProblem((error as Problem) ?? {});
    }
  }

  return (
    <form
      onSubmit={submit}
      className="border-ink bg-surface flex flex-col gap-4 rounded-3xl border-2 p-6"
    >
      <h2 className="font-display text-xl font-bold">{c.new}</h2>
      {problem && <Alert tone="error">{couponProblem(t, problem)}</Alert>}
      {created && <Alert tone="success">{c.created}</Alert>}

      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={c.code}
          hint={c.codeHint}
          dir="ltr"
          autoCapitalize="characters"
          className="font-mono uppercase"
          value={v.code}
          onChange={set("code")}
        />
        <Select label={c.kind} value={v.kind} onChange={set("kind")}>
          <option value="percent">{c.kindPercent}</option>
          <option value="fixed">{c.kindFixed}</option>
        </Select>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={fixed ? c.valueFixed : c.valuePercent}
          type="number"
          min={fixed ? 0.01 : 1}
          max={fixed ? undefined : 100}
          step={fixed ? "0.01" : "1"}
          inputMode="decimal"
          value={v.value}
          onChange={set("value")}
        />
        {fixed && (
          <Select label={c.currency} value={v.currency} onChange={set("currency")}>
            <option value="EGP">EGP</option>
            <option value="USD">USD</option>
          </Select>
        )}
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={c.startsAt} type="date" value={v.starts} onChange={set("starts")} />
        <Field label={c.expiresAt} type="date" value={v.expires} onChange={set("expires")} />
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field
          label={c.maxUses}
          type="number"
          min={1}
          inputMode="numeric"
          value={v.maxUses}
          onChange={set("maxUses")}
        />
        <Field
          label={c.perUser}
          type="number"
          min={1}
          max={100}
          inputMode="numeric"
          value={v.perUser}
          onChange={set("perUser")}
        />
        <Select label={c.cohort} value={v.cohort} onChange={set("cohort")}>
          <option value="">{c.anyCohort}</option>
          {cohorts.map((o) => (
            <option key={o.id} value={o.id}>
              {o.name}
            </option>
          ))}
        </Select>
      </div>
      <Button type="submit" disabled={busy || missing} className="self-start">
        {c.create}
      </Button>
    </form>
  );
}
