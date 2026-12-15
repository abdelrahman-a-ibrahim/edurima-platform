/** Status pill for a cohort (open / full / running), with the matching colour. */
import type { Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";

export function CohortStatus({ status, t }: { status: string; t: Pick<Dictionary, "cohort"> }) {
  const label =
    status === "full" ? t.cohort.full : status === "running" ? t.cohort.running : t.cohort.open;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 self-start rounded-full border px-2.5 py-0.5 text-xs font-semibold",
        status === "open" && "border-success/40 bg-success/10 text-success",
        status === "full" && "border-coral/40 bg-coral/10 text-coral",
        status === "running" && "border-accent/40 bg-accent/10 text-accent",
      )}
    >
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      {label}
    </span>
  );
}
