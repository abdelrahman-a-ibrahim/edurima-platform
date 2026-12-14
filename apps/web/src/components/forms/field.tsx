/**
 * Labelled text input with hint and error message, wired for accessibility:
 * the hint and error are linked with aria-describedby and errors are announced.
 * Styled like the rest of Edurima: thick outline that turns ink-coloured with a
 * small chunky shadow on focus.
 */
import { type ComponentProps, useId } from "react";

import { cn } from "@/lib/cn";

type FieldProps = ComponentProps<"input"> & {
  label: string;
  hint?: string;
  error?: string;
};

export function Field({ label, hint, error, className, ...input }: FieldProps) {
  const id = useId();
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ");
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      <input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className={cn(
          "border-stroke bg-surface text-ink rounded-xl border-2 px-3.5 py-2.5 transition",
          "focus:border-ink focus:shadow-[var(--shadow-chunky-sm)] focus:outline-none",
          error && "border-danger",
          className,
        )}
        {...input}
      />
      {hint && !error && (
        <p id={`${id}-hint`} className="text-ink-muted text-xs">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="text-danger text-xs font-medium">
          {error}
        </p>
      )}
    </div>
  );
}
