/**
 * Seats meter: small blocks filling up, echoing the hero illustration.
 * Shows up to 10 blocks (scaled for larger groups); filled = taken.
 */
import { cn } from "@/lib/cn";

export function SeatsMeter({ total, left, label }: { total: number; left: number; label: string }) {
  const blocks = Math.min(total, 10);
  // Scale taken seats to the number of blocks shown.
  const filled = total > 0 ? Math.round(((total - left) / total) * blocks) : blocks;
  return (
    <div className="flex items-center gap-2 text-sm">
      <span className="flex gap-0.5" aria-hidden="true">
        {Array.from({ length: blocks }, (_, n) => (
          <span
            key={n}
            className={cn(
              "border-ink size-3 rounded-[3px] border",
              n < filled ? "bg-teal" : "bg-surface",
            )}
          />
        ))}
      </span>
      <span className="font-semibold">{label}</span>
    </div>
  );
}
