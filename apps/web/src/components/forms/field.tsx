"use client";
/**
 * Labelled text input with hint and error message, wired for accessibility:
 * the hint and error are linked with aria-describedby and errors are announced.
 * Styled like the rest of Edurima: thick outline that turns ink-coloured with a
 * small chunky shadow on focus.
 *
 * Password inputs can show a Show/Hide button (pass ``reveal``) so people can
 * check what they typed (OWASP ASVS 2.1.12, #251).
 */
import { type ComponentProps, useId, useState } from "react";

import { cn } from "@/lib/cn";

type FieldProps = ComponentProps<"input"> & {
  label: string;
  hint?: string;
  error?: string;
  /** Labels for the Show/Hide button; only used when ``type="password"``. */
  reveal?: { show: string; hide: string };
};

export function Field({ label, hint, error, className, reveal, type, ...input }: FieldProps) {
  const id = useId();
  const [shown, setShown] = useState(false);
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ");
  // The toggle exists only for password inputs that asked for it.
  const canReveal = type === "password" && reveal !== undefined;
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-semibold">
        {label}
      </label>
      {/* Same direction as the input: a password is left-to-right in Arabic too, and the
          button must sit at the end of the text, not on top of it. */}
      <div className="relative" dir={input.dir}>
        <input
          id={id}
          type={canReveal && shown ? "text" : type}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy || undefined}
          className={cn(
            "border-stroke bg-surface text-ink w-full rounded-xl border-2 px-3.5 py-2.5 transition",
            "focus:border-ink focus:shadow-[var(--shadow-chunky-sm)] focus:outline-none",
            error && "border-danger",
            // Room for the Show/Hide button on the input's end.
            canReveal && "pe-20",
            className,
          )}
          {...input}
        />
        {/* Show/Hide: a plain button, so it never submits the form. */}
        {canReveal && (
          <button
            type="button"
            onClick={() => setShown((s) => !s)}
            aria-controls={id}
            aria-pressed={shown}
            className="text-ink-muted hover:text-ink absolute inset-y-0 end-0 px-3.5 text-sm font-semibold"
          >
            {shown ? reveal.hide : reveal.show}
          </button>
        )}
      </div>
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
