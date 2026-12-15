/** Status pill for a cohort (open / closed / full / running), with the matching colour. */
import type { Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";

export function CohortStatus({ status, t }: { status: string; t: Pick<Dictionary, "cohort"> }) {
  const labels: Record<string, string> = {
    full: t.cohort.full,
    running: t.cohort.running,
    closed: t.cohort.closed,
  };
  const label = labels[status] ?? t.cohort.open;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 self-start rounded-full border px-2.5 py-0.5 text-xs font-semibold",
        status === "open" && "border-success/40 bg-success/10 text-success",
        status === "closed" && "border-stroke bg-surface-2 text-ink-muted",
        status === "full" && "border-coral/40 bg-coral/10 text-coral",
        status === "running" && "border-accent/40 bg-accent/10 text-accent",
      )}
    >
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      {label}
    </span>
  );
}
