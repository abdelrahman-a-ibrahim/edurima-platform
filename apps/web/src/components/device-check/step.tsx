/** One check: its title, what it does, its controls and how it went (#467). */
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

export type Outcome = { tone: "good" | "bad" | "info"; text: string } | null;

const TONES = {
  good: "border-teal bg-teal/10",
  bad: "border-danger bg-danger/5",
  info: "border-stroke bg-surface-2",
} as const;

export function Step({
  title,
  body,
  outcome,
  children,
}: {
  title: string;
  body: string;
  outcome: Outcome;
  children: ReactNode;
}) {
  return (
    <li className="border-stroke bg-surface flex min-w-0 flex-col gap-4 rounded-2xl border-2 p-5">
      <div>
        <h2 className="font-display text-xl font-bold">{title}</h2>
        <p className="text-ink-muted mt-1 text-sm">{body}</p>
      </div>
      {children}
      {/* Always in the page, so screen readers announce each result. */}
      <p
        role="status"
        className={cn(
          outcome && "rounded-xl border-2 p-3 font-semibold",
          outcome && TONES[outcome.tone],
        )}
      >
        {outcome?.text}
      </p>
    </li>
  );
}
