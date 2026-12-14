/** Small badge showing whether a product is available or coming soon. */
import type { FeatureStatus } from "@/config/features";
import { cn } from "@/lib/cn";

export function StatusBadge({ status, label }: { status: FeatureStatus; label: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 self-start rounded-full border px-2.5 py-0.5 text-xs font-semibold",
        status === "available"
          ? "border-success/40 bg-success/10 text-success"
          : "border-sun bg-sun/25 text-ink",
      )}
    >
      {/* Green "healthy" dot when live, a construction-yellow dot when not yet. */}
      <span
        className={cn("size-1.5 rounded-full", status === "available" ? "bg-success" : "bg-sun")}
        aria-hidden="true"
      />
      {label}
    </span>
  );
}
