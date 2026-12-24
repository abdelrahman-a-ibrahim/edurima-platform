/** Labelled <textarea> styled like <Field>, with an optional error message. */
import { type ComponentProps, useId } from "react";

import { cn } from "@/lib/cn";

export function TextArea({
  label,
  hint,
  error,
  className,
  ...props
}: ComponentProps<"textarea"> & { label: string; hint?: string; error?: string }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      <textarea
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={
          [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") || undefined
        }
        className={cn(
          "border-stroke bg-surface text-ink rounded-xl border-2 px-3.5 py-2.5",
          "focus:border-ink focus:outline-none",
          error && "border-danger",
          className,
        )}
        {...props}
      />
      {hint && (
        <p id={`${id}-hint`} className="text-ink-muted text-xs">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="text-danger text-sm">
          {error}
        </p>
      )}
    </div>
  );
}
