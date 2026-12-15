/**
 * Labelled <select> styled like <Field> (admin forms).
 */
import { type ComponentProps, useId } from "react";

import { cn } from "@/lib/cn";

export function Select({
  label,
  children,
  className,
  ...props
}: ComponentProps<"select"> & { label: string }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      <select
        id={id}
        className={cn(
          "border-stroke bg-surface text-ink rounded-xl border-2 px-3 py-2.5",
          "focus:border-ink focus:outline-none",
          className,
        )}
        {...props}
      >
        {children}
      </select>
    </div>
  );
}
