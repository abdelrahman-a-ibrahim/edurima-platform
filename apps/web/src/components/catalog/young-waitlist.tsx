"use client";
/**
 * The waitlist of a full group for ages 9 to 17 (#374): first who it is for, then
 * the usual panel. Loaded in the browser, like the panel itself.
 */
import Link from "next/link";
import { type ComponentProps, useEffect, useState } from "react";

import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { type CheckoutStudent, waitlistStudents } from "@/lib/checkout-students";

import { WaitlistPanel } from "./waitlist-panel";

type Props = ComponentProps<typeof WaitlistPanel> & {
  studentText: Dictionary["checkout"]["student"];
};

export function YoungWaitlist({ studentText: s, ...panel }: Props) {
  // Undefined while loading; null when logged out (the panel offers the login).
  const [people, setPeople] = useState<CheckoutStudent[] | null>();
  const [student, setStudent] = useState("");
  const { cohortId } = panel;

  useEffect(() => {
    let active = true;
    withRefresh(() =>
      api.GET("/checkout/students", { params: { query: { cohort_id: cohortId } } }),
    ).then(
      ({ data }) => {
        if (!active) return;
        const found = data ? waitlistStudents(data) : null;
        setPeople(found);
        setStudent(found?.[0]?.id ?? "");
      },
      () => active && setPeople(null),
    );
    return () => {
      active = false;
    };
  }, [cohortId]);

  if (people === undefined) {
    return <div className="bg-surface-2 h-24 animate-pulse rounded-xl" aria-hidden />;
  }
  if (people === null) return <WaitlistPanel {...panel} />;
  if (people.length === 0) {
    return (
      <div className="border-stroke bg-surface-2 rounded-xl border-2 px-4 py-3 text-sm">
        <p>{s.nobody}</p>
        <Link href={`/${panel.locale}/family`} className="text-accent mt-2 block font-semibold">
          {s.addChild}
        </Link>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <label className="flex flex-col gap-1.5 text-sm font-semibold">
        {s.title}
        <select
          value={student}
          onChange={(e) => setStudent(e.target.value)}
          className="border-stroke bg-surface rounded-xl border-2 px-3 py-2.5"
        >
          {people.map((p) => (
            <option key={p.id} value={p.id}>
              {p.full_name}
            </option>
          ))}
        </select>
      </label>
      {/* A new panel for each student, so nothing of the last one stays. */}
      <WaitlistPanel key={student} {...panel} studentId={student} />
    </div>
  );
}
