/** Labelled <textarea> styled like <Field> (admin forms). */
import { type ComponentProps, useId } from "react";

import { cn } from "@/lib/cn";

export function TextArea({
  label,
  hint,
  className,
  ...props
}: ComponentProps<"textarea"> & { label: string; hint?: string }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      <textarea
        id={id}
        aria-describedby={hint ? `${id}-hint` : undefined}
        className={cn(
          "border-stroke bg-surface text-ink rounded-xl border-2 px-3.5 py-2.5",
          "focus:border-ink focus:outline-none",
          className,
        )}
        {...props}
      />
      {hint && (
        <p id={`${id}-hint`} className="text-ink-muted text-xs">
          {hint}
        </p>
      )}
    </div>
  );
}
