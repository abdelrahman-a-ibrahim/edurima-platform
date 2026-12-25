/** Coloured badge for a cohort's status in the admin pages (#113). */
import type { Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";

const STYLE: Record<string, { label: keyof Dictionary["adminCohorts"]; tone: string }> = {
  draft: { label: "statusDraft", tone: "border-stroke bg-surface-2 text-ink" },
  open: { label: "statusOpen", tone: "border-success/40 bg-success/10 text-success" },
  full: { label: "statusFull", tone: "border-sun bg-sun/25 text-ink" },
  running: { label: "statusRunning", tone: "border-accent/40 bg-accent/10 text-accent" },
  private: { label: "statusPrivate", tone: "border-teal/40 bg-teal/10 text-teal-ink" },
  completed: { label: "statusCompleted", tone: "border-stroke bg-surface-2 text-ink-muted" },
  cancelled: { label: "statusCancelled", tone: "border-danger/40 bg-danger/10 text-danger" },
};

export function CohortStatusBadge({
  status,
  t,
}: {
  status: string;
  t: Pick<Dictionary, "adminCohorts">;
}) {
  const s = STYLE[status] ?? STYLE.draft!;
  return (
    <span className={cn("rounded-full border px-2.5 py-0.5 text-xs font-semibold", s.tone)}>
      {t.adminCohorts[s.label]}
    </span>
  );
}
