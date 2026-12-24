/** The stage and the dates of a project, on both pages that show one (#385). */
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { AdminProject } from "@/lib/admin";
import { cn } from "@/lib/cn";
import { formatDate, interpolate } from "@/lib/format";

const TONE: Record<AdminProject["stage"], string> = {
  planning: "border-stroke bg-surface-2",
  work: "border-accent/40 bg-accent/10 text-accent",
  review: "border-sun bg-sun/25 text-ink",
  delivered: "border-success/40 bg-success/10 text-success",
  stopped: "border-stroke bg-surface-2 text-ink-muted",
};

export function ProjectStatus({
  project,
  locale,
  t,
}: {
  project: AdminProject;
  locale: Locale;
  t: Dictionary["adminProjects"];
}) {
  const badge = "rounded-full border px-2.5 py-0.5 text-xs font-semibold";
  // Dates without a time: read them as UTC, so they never move a day.
  const day = (value: string) => formatDate(value, locale, "UTC");
  return (
    <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
      <span className={cn(badge, TONE[project.stage])}>{t.stages[project.stage]}</span>
      {project.late && (
        <span className={cn(badge, "border-danger/40 bg-danger/10 text-danger")}>{t.late}</span>
      )}
      <span className="text-ink-muted">
        {[
          project.starts_on && interpolate(t.from, { date: day(project.starts_on) }),
          project.due_on && interpolate(t.due, { date: day(project.due_on) }),
        ]
          .filter(Boolean)
          .join(" · ")}
      </span>
    </p>
  );
}
