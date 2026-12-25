/** Whether an account works, as a coloured label (#422). */
import type { Person } from "@/lib/admin";
import { cn } from "@/lib/cn";

const TONE: Record<Person["state"], string> = {
  active: "bg-teal text-white",
  suspended: "bg-coral text-white",
  unconfirmed: "bg-sun text-ink",
  waiting_consent: "bg-sun text-ink",
};

export function PersonStateBadge({ state, label }: { state: Person["state"]; label: string }) {
  return (
    <span className={cn("rounded-full px-3 py-1 text-xs font-semibold", TONE[state])}>{label}</span>
  );
}
