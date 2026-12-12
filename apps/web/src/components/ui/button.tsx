/**
 * Button and ButtonLink: the one place button styles are defined.
 * Variants: primary (main action), secondary (outlined), ghost (toolbar icons).
 */
import Link from "next/link";
import type { ComponentProps } from "react";

import { cn } from "@/lib/cn";

const base =
  "inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold " +
  "transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 " +
  "focus-visible:outline-accent disabled:pointer-events-none disabled:opacity-50";

const variants = {
  primary: "bg-accent text-accent-ink hover:opacity-90",
  secondary: "border border-stroke bg-surface text-ink hover:border-accent",
  ghost: "text-ink hover:bg-surface",
} as const;

type Variant = keyof typeof variants;

/** A styled <button>. */
export function Button({
  variant = "primary",
  className,
  ...props
}: ComponentProps<"button"> & { variant?: Variant }) {
  return <button className={cn(base, variants[variant], className)} {...props} />;
}

/** A link that looks like a button. */
export function ButtonLink({
  variant = "primary",
  className,
  ...props
}: ComponentProps<typeof Link> & { variant?: Variant }) {
  return <Link className={cn(base, variants[variant], className)} {...props} />;
}
