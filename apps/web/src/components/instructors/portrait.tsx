/** An instructor's photo, or the first letter of their name (#466). */
import { cn } from "@/lib/cn";

export function Portrait({
  url,
  name,
  className,
}: {
  url: string;
  name: string;
  className?: string;
}) {
  const shape = cn("border-ink shrink-0 rounded-2xl border-2", className);
  // The name always stands next to it, so the picture says nothing new.
  return url ? (
    // eslint-disable-next-line @next/next/no-img-element -- a signed address that expires
    <img src={url} alt="" className={cn(shape, "bg-surface-2 object-cover")} />
  ) : (
    <span
      aria-hidden
      className={cn(shape, "bg-accent font-display grid place-items-center font-bold text-white")}
    >
      {[...name.trim()][0]?.toUpperCase()}
    </span>
  );
}
