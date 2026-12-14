/**
 * Button and ButtonLink: the one place button styles are defined.
 *
 * Variants:
 * - primary: chunky blue button with an ink outline and offset shadow that
 *   "presses" on click (the signature Edurima button)
 * - secondary: same chunky shape on the surface colour
 * - pill: quiet bordered pill (header preferences, filters), as on edurima.com
 * - ghost: text-only, for toolbars
 */
import Link from "next/link";
import type { ComponentProps } from "react";

import { cn } from "@/lib/cn";

const base =
  "inline-flex items-center justify-center gap-2 font-semibold whitespace-nowrap " +
  "focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-accent " +
  "disabled:pointer-events-none disabled:opacity-50";

const variants = {
  primary:
    "press rounded-xl border-2 border-ink bg-accent px-5 py-2.5 text-accent-ink dark:text-accent-ink",
  secondary: "press rounded-xl border-2 border-ink bg-surface px-5 py-2.5 text-ink",
  pill:
    "rounded-xl border border-stroke bg-surface px-3.5 py-2 text-sm text-ink " +
    "shadow-sm transition hover:-translate-y-px hover:border-accent",
  ghost: "rounded-lg px-3 py-2 text-ink hover:bg-surface-2",
} as const;

export type ButtonVariant = keyof typeof variants;

/** Class names for a button of `variant` (for elements that aren't Button/ButtonLink). */
export function buttonClass(variant: ButtonVariant = "primary", className?: string): string {
  return cn(base, variants[variant], className);
}

/** A styled <button>. */
export function Button({
  variant = "primary",
  className,
  ...props
}: ComponentProps<"button"> & { variant?: ButtonVariant }) {
  return <button className={buttonClass(variant, className)} {...props} />;
}

/** A link that looks like a button. */
export function ButtonLink({
  variant = "primary",
  className,
  ...props
}: ComponentProps<typeof Link> & { variant?: ButtonVariant }) {
  return <Link className={buttonClass(variant, className)} {...props} />;
}
