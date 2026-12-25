"use client";
/** The quiet text buttons under posts and comments (#360). */
import type { ComponentProps } from "react";

import { cn } from "@/lib/cn";

export function ActionButton({
  danger = false,
  className,
  ...props
}: ComponentProps<"button"> & { danger?: boolean }) {
  return (
    <button
      type="button"
      className={cn(
        "min-h-9 rounded-lg px-2.5 text-sm font-semibold disabled:opacity-50",
        "focus-visible:outline-accent focus-visible:outline-2",
        danger
          ? "text-danger hover:bg-danger/5"
          : "text-ink-muted hover:text-ink hover:bg-surface-2",
        className,
      )}
      {...props}
    />
  );
}
