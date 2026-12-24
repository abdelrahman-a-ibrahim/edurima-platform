"use client";
/** A text box that knows about code blocks (#360): used by posts, comments and replies. */
import { type ComponentProps, useId, useRef } from "react";
import { flushSync } from "react-dom";

import { ActionButton } from "@/components/community/action-button";
import { cn } from "@/lib/cn";

type Props = Omit<ComponentProps<"textarea">, "value" | "onChange"> & {
  label: string;
  hint?: string;
  error?: string;
  insertCode: string;
  value: string;
  onText: (text: string) => void;
};

export function CodeTextArea({
  label,
  hint,
  error,
  insertCode,
  value,
  onText,
  className,
  ...props
}: Props) {
  const id = useId();
  const box = useRef<HTMLTextAreaElement>(null);

  /** Put the selection (or the cursor) between two fences, each on its own line. */
  function wrap() {
    const el = box.current;
    if (!el) return;
    const { selectionStart: from, selectionEnd: to } = el;
    const before = value.slice(0, from);
    const open = `${before && !before.endsWith("\n") ? "\n" : ""}\`\`\`\n`;
    const selected = value.slice(from, to);
    // Write the text now, not on the next frame: a member who types at once would otherwise
    // lose the first letters, and a space would press this button again.
    flushSync(() => onText(`${before}${open}${selected}\n\`\`\`\n${value.slice(to)}`));
    const at = from + open.length + selected.length;
    el.focus();
    el.setSelectionRange(at, at);
  }

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <label htmlFor={id} className="text-sm font-semibold">
          {label}
        </label>
        <ActionButton onClick={wrap}>
          <span aria-hidden dir="ltr">
            {"</>"}
          </span>{" "}
          {insertCode}
        </ActionButton>
      </div>
      <textarea
        ref={box}
        id={id}
        dir="auto"
        value={value}
        onChange={(e) => onText(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={
          [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") || undefined
        }
        className={cn(
          "border-stroke bg-surface text-ink w-full rounded-xl border-2 px-3.5 py-2.5",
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
        <p id={`${id}-error`} role="alert" className="text-danger text-xs font-medium">
          {error}
        </p>
      )}
    </div>
  );
}
